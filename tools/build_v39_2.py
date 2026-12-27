#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unified clean-room & local-full builder for Z50II C1.03 v3.9.2 `.zplugin`.

Two build modes:
1. `--mode cleanroom` (default, 100% redistributable):
   Packages Pre-Capture V1.1 + Battery HUD v19 (or v18) + v1.4 7-word PDAF
   full-width optimization + 5 Bird-AF Step1 hooks (#4/#5/#7/#8/#16 S1-W/S1+G)
   + Rebootless Bird Hot-Swap engine + E7AT v5 EXIF blackbox telemetry.
   Contains ZERO unmodified stock firmware bytes (`coalesce_gap=0`), ZERO
   third-party `.BIN` model weights, and ZERO third-party ELF#2 binaries.
   Compiled with `-DHS_CLEANROOM_NO_ELF2=1` so Core 2 Slot 36/37 stays idle
   when ELF#2 is stock.

2. `--mode full` (local self-build only, do NOT redistribute output `.zplugin`):
   Adds user-supplied local `YCX81/z8-extended` ELF#2 Slot 36/37 patch (enabling
   Boot Auto-B6 + Core 2 576x384 + Slot 37 BIRDNP_V2) and optional local
   `YCX81/expeed7-models` embedded ROM weights (`--bird-v2` / `--e7-models`)
   and optional Single-Point/Dynamic-Area AF arena (`--z8-arena`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "tools"))
import build_af_combo as bac
import build_battery_v18 as v18
import build_battery_v19 as v19
import zc_sappatch_guard as guard

BASE_VA = 0x40160000
STOCK_SIZE = 80_017_781
STOCK_SHA256 = "824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8"
CAVE_START = 0x401B0000
CAVE_END = 0x401C0000
UNIT_SIZE = 0x10000

GCC_FLAGS = [
    "-Os", "-std=c11", "-Wall", "-Wextra",
    "-ffixed-x18", "-fno-pic", "-fno-pie", "-fno-stack-protector",
    "-ffreestanding", "-fno-builtin", "-mgeneral-regs-only",
    "-fno-asynchronous-unwind-tables", "-fno-unwind-tables",
    "-fno-jump-tables", "-fno-optimize-sibling-calls",
    "-mbranch-protection=none",
]

# 11 Hot-Swap + EXIF Blackbox hook sites on Z50II C1.03
HOTSWAP_HOOKS = [
    ("P1_KEY_TAIL_TICK",   0x40D29C2C, "b",  "hs_key_hook",       0x320003E8, 0x320003E8),
    ("P2_SUBMIT_GATE",     0x40C90E40, "b",  "hs_gate_hook",      0xA9BF7BF3, 0xA9BF7BF3),
    ("P3_HUD_WRAP_0",      0x404241B0, "bl", "hs_hud_wrap",       0x97FFED45, 0x97F5EFD4),
    ("P4_HUD_WRAP_1",      0x404243A8, "bl", "hs_hud_wrap",       0x97FFECC7, 0x97F5EF56),
    ("P5_HUD_WRAP_2",      0x40424594, "bl", "hs_hud_wrap",       0x97FFEC4C, 0x97F5EEDB),
    ("P6_HUD_WRAP_3",      0x40424740, "bl", "hs_hud_wrap",       0x97FFEBE1, 0x97F5EE70),
    ("P7_DRAW_TEXT_POST",  0x4042B620, "b",  "hs_draw_text_hook", 0xF81B0FFA, 0xF81B0FFA),
    ("P8_LIVE_TAP",        0x40E65DE8, "bl", "hs_live_tap_hook",  0x97F9CF9F, 0x97F9CF9F),
    ("P9_HOOK_B1",         0x410C0848, "bl", "hs_b1_hook",        0x94006ACA, 0x94006ACA),
    ("P10_EXIF_SITEA",     0x40E98E74, "bl", "hs_exif_sitea_hook", 0xB9004E68, 0xB9004E68),
    ("P11_EXIF_SITEC",     0x406F5948, "bl", "hs_exif_sitec_hook", 0x39012AA9, 0x39012AA9),
]

# 5 Bird-AF Step1 hooks (Hook #9 intentionally skipped: inlined on C1.03)
AF_STEP1_HOOKS = [
    ("AF4_STATIC_SERVO",   0x40E10BFC, "b",  "af4_hook",  0x710B513F),
    ("AF5_MODE_TAP",       0x40E00724, "b",  "af5_hook",  0xB9400288),
    ("AF7_R19_VOTE",       0x40E21E2C, "bl", "af7_hook",  0x97FFB877),
    ("AF8_R19_COAST",      0x40E00D50, "b",  "af8_hook",  0xB9001340),
    ("AF16_S1W_EYE",       0x40E18684, "b",  "af16_hook", 0x320003E0),
]

AF_STEP1_DEFSYMS = {
    "fw4_next": 0x40E10C00, "fw4_hold": 0x40E10C0C,
    "fw4_pass": 0x40E10E4C, "fw4_damped": 0x40E10E68,
    "fw5_next": 0x40E00728, "fw7_sort": 0x40E10008,
    "fw8_next": 0x40E00D54, "fw16_next": 0x40E18688,
    "fw_time": 0x40DB7F8C, "fw_conv": 0x40DBB8EC,
}

# 7 EXPEED 7 Full-Width PDAF optimization words (v1.4)
PDAF_PATCHES = [
    ("PDAF1_COLSPAN_MIN_A",  0x40E0C59C, 0x7100117F, 0x7100097F),
    ("PDAF2_COLSPAN_MIN_B",  0x40E0C760, 0x7100117F, 0x7100097F),
    ("PDAF3_FULLWIDTH_PAIR", 0x40E0C778, 0x540005C1, 0xD503201F),
    ("PDAF4_EYE1_HEIGHT_60", 0x40E0B178, 0x7103011F, 0x7101811F),
    ("PDAF5_EYE2_HEIGHT_60", 0x40E0B1EC, 0x7103011F, 0x7101811F),
    ("PDAF6_EYEHEAD_LO_2X",  0x40E0B524, 0x528BC00B, 0x5297800B),
    ("PDAF7_EYEHEAD_HI_2X",  0x40E0B52C, 0x72A0002B, 0x72A0004B),
]

SIMD_RE = re.compile(r"(?<![\w.])(?:[vqdsbhz][0-9]+(?:\.[a-z0-9]+)?|p[0-9]+/[mz])\b")
LLSC_RE = re.compile(r"^(?:ld(?:a?xr|a?xp)|st(?:l?xr|l?xp))")

ELF2_OFFSET = 0x1636DC0
ELF2_SIZE = 0x57BD08
ELF2_STOCK_SHA = "c7787ceda602a291dea500b778aefa682a20a7c6345363d33a3b24fa3bfd041f"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def to_tool_path(p: Path) -> str:
    if os.name != "nt":
        return str(p)
    s = p.resolve().as_posix()
    return f"/mnt/{s[0].lower()}/{s[3:]}"


def run_tool(distro: str, tool: str, args: list[str]) -> str:
    cmd = [tool, *args]
    if os.name == "nt":
        cmd = ["wsl.exe", "-d", distro, "--exec", *cmd]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode != 0:
        err = res.stderr.decode("utf-8", errors="replace")
        out = res.stdout.decode("utf-8", errors="replace")
        raise RuntimeError(f"{tool} failed (rc={res.returncode}):\n{out}\n{err}")
    return res.stdout.decode("utf-8", errors="replace")


def encode_branch(pc: int, target: int, kind: str) -> int:
    delta = target - pc
    if delta % 4 != 0 or not (-(1 << 27) <= delta < (1 << 27)):
        raise ValueError(f"Branch out of range: {hex(pc)} -> {hex(target)}")
    op = 0x94000000 if kind == "bl" else 0x14000000
    return op | ((delta >> 2) & 0x03FFFFFF)


def parse_elf_audit(distro: str, elf_path: Path, bin_path: Path, base_va: int) -> dict:
    sec_out = run_tool(distro, "aarch64-linux-gnu-readelf", ["-SW", to_tool_path(elf_path)])
    sections: dict[str, int] = {}
    for line in sec_out.splitlines():
        m = re.match(r"\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-f]+\s+[0-9a-f]+\s+([0-9a-f]+)", line)
        if m:
            sections[m.group(1)] = int(m.group(2), 16)
    for forbidden in (".data", ".bss", ".got", ".got.plt"):
        if sections.get(forbidden, 0) != 0:
            raise RuntimeError(f"{elf_path.name}: non-zero {forbidden} = {sections[forbidden]} B")

    rel_out = run_tool(distro, "aarch64-linux-gnu-readelf", ["-rW", to_tool_path(elf_path)])
    if "no relocations" not in rel_out.lower():
        raise RuntimeError(f"{elf_path.name}: unexpected relocations:\n{rel_out}")

    nm_out = run_tool(distro, "aarch64-linux-gnu-nm", ["-n", to_tool_path(elf_path)])
    syms: dict[str, int] = {}
    for line in nm_out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and re.fullmatch(r"[0-9a-fA-F]+", parts[0]):
            syms[parts[2]] = int(parts[0], 16)

    text_len = sections.get(".text", 0)
    raw = bin_path.read_bytes()
    cs = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    fp_cnt = 0
    llsc_cnt = 0
    for insn in cs.disasm(raw[:text_len], base_va):
        if SIMD_RE.search(insn.op_str):
            fp_cnt += 1
        if LLSC_RE.match(insn.mnemonic):
            llsc_cnt += 1
    if fp_cnt != 0 or llsc_cnt != 0:
        raise RuntimeError(f"{elf_path.name}: Capstone audit failed (fp_simd={fp_cnt}, llsc={llsc_cnt})")

    return {
        "bytes": len(raw),
        "text_bytes": text_len,
        "rodata_bytes": sections.get(".rodata", 0),
        "sha256": sha256_bytes(raw),
        "fp_simd": fp_cnt,
        "ll_sc": llsc_cnt,
        "relocations": 0,
        "symbols": syms,
    }


def compile_hotswap(outdir: Path, distro: str, cleanroom_no_elf2: bool) -> tuple[bytes, dict]:
    src = PROJECT / "src/hotswap"
    work = outdir / "obj_hotswap"
    work.mkdir(parents=True, exist_ok=True)
    extra = ["-DHS_CLEANROOM_NO_ELF2=1"] if cleanroom_no_elf2 else []
    c_obj = work / "hotswap_core.o"
    s_obj = work / "hotswap_hooks.o"
    elf = work / "hotswap.elf"
    raw = work / "hotswap.bin"

    run_tool(distro, "aarch64-linux-gnu-gcc-14", [
        *GCC_FLAGS, *extra, "-c", to_tool_path(src / "hotswap_core.c"), "-o", to_tool_path(c_obj),
    ])
    run_tool(distro, "aarch64-linux-gnu-gcc-14", [
        *GCC_FLAGS, *extra, "-c", to_tool_path(src / "hotswap_hooks.S"), "-o", to_tool_path(s_obj),
    ])
    run_tool(distro, "aarch64-linux-gnu-ld", [
        "-nostdlib", "--gc-sections",
        f"--defsym=HOTSWAP_BASE={hex(CAVE_START)}",
        "-T", to_tool_path(src / "hotswap.ld"),
        to_tool_path(c_obj), to_tool_path(s_obj), "-o", to_tool_path(elf),
    ])
    run_tool(distro, "aarch64-linux-gnu-objcopy", ["-O", "binary", to_tool_path(elf), to_tool_path(raw)])
    audit = parse_elf_audit(distro, elf, raw, CAVE_START)
    return raw.read_bytes(), audit


def compile_af_step1(outdir: Path, distro: str, code_va: int) -> tuple[bytes, dict]:
    src = PROJECT / "src/af_step1"
    work = outdir / "obj_af_step1"
    work.mkdir(parents=True, exist_ok=True)
    c_obj = work / "af_step1_core.o"
    s_obj = work / "af_step1_hooks.o"
    ld_script = work / "af_step1.ld"
    elf = work / "af_step1.elf"
    raw = work / "af_step1.bin"

    ld_script.write_text(
        f"SECTIONS {{\n"
        f"  . = {hex(code_va)};\n"
        f"  .text : {{ *(.text .text.*) }}\n"
        f"  .rodata : ALIGN(8) {{ *(.rodata .rodata.*) }}\n"
        f"  /DISCARD/ : {{ *(.comment) *(.note*) *(.eh_frame*) }}\n"
        f"}}\n",
        encoding="utf-8",
    )
    run_tool(distro, "aarch64-linux-gnu-gcc-14", [
        *GCC_FLAGS, "-Werror", "-c", to_tool_path(src / "af_step1_core.c"), "-o", to_tool_path(c_obj),
    ])
    run_tool(distro, "aarch64-linux-gnu-gcc-14", [
        *GCC_FLAGS, "-c", to_tool_path(src / "af_step1_hooks.S"), "-o", to_tool_path(s_obj),
    ])
    run_tool(distro, "aarch64-linux-gnu-ld", [
        "-nostdlib",
        *(f"--defsym={k}={hex(v)}" for k, v in AF_STEP1_DEFSYMS.items()),
        "-T", to_tool_path(ld_script),
        to_tool_path(c_obj), to_tool_path(s_obj), "-o", to_tool_path(elf),
    ])
    run_tool(distro, "aarch64-linux-gnu-objcopy", ["-O", "binary", to_tool_path(elf), to_tool_path(raw)])
    audit = parse_elf_audit(distro, elf, raw, code_va)
    return raw.read_bytes(), audit


def apply_elf2_slot36_37(eg: bytearray, z8_extended_dir: Path) -> None:
    """Apply user-supplied YCX81/z8-extended ELF#2 patch with Z50II Slot 36/37 routing."""
    text_bin = z8_extended_dir / "modules/face-priority/xm6_neupro/text_z8c2reid_0x42124500.bin"
    if not text_bin.is_file():
        raise FileNotFoundError(f"Missing ELF#2 text payload in --z8-extended: {text_bin}")
    text = text_bin.read_bytes()
    if len(text) != 26272:
        raise ValueError(f"Unexpected ELF#2 text size: {len(text)}")

    elf = bytearray(eg[ELF2_OFFSET : ELF2_OFFSET + ELF2_SIZE])
    if sha256_bytes(bytes(elf)) != ELF2_STOCK_SHA:
        raise RuntimeError("Stock Z50II C1.03 ELF#2 SHA-256 mismatch")

    phoff = 0x48BFE0
    code_off = phoff + 12 * 32
    elf[phoff : code_off - 32] = elf[52:404]
    elf[52:404] = bytes(352)
    struct.pack_into("<8I", elf, code_off - 32, 1, code_off, 0x42124500, 0x42124500, 0x66A0, 0x66A0, 5, 32)
    struct.pack_into("<I", elf, 28, phoff)
    struct.pack_into("<HHH", elf, 44, 12, 0, 0)
    # Z50II: preserve stock Slot 35 (0x41D19080), map Slot 36 -> 0x42126000 (BC2U), Slot 37 -> 0x42124500 (NeuPro-S)
    struct.pack_into("<III", elf, 0x468EB4, 0x41D19080, 0x42126000, 0x42124500)
    elf[code_off : code_off + len(text)] = text
    eg[ELF2_OFFSET : ELF2_OFFSET + ELF2_SIZE] = elf


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--eg", type=Path, required=True, help="Path to your local stock Z50II C1.03 eg2295_0103d0.bi")
    ap.add_argument("--mode", choices=["cleanroom", "full"], default="cleanroom",
                    help="cleanroom (default, 0 third-party weights/ELF#2) or full (local self-build with ELF#2 & optional models)")
    ap.add_argument("--batt", choices=["v19", "v18"], default="v19", help="Battery HUD version (default: v19)")
    ap.add_argument("--out", type=Path, default=PROJECT / "build/v39_2", help="Output directory")
    ap.add_argument("--wsl-distro", default="Ubuntu", help="WSL distro with aarch64-linux-gnu-gcc-14 (Windows only)")
    ap.add_argument("--z8-extended", type=Path, default=None, help="[full mode] Local clone of YCX81/z8-extended (for ELF#2 Slot 36/37)")
    ap.add_argument("--bird-v2", type=Path, default=None, help="[full mode, optional] Local PCNNP744_V2.BIN (High-Recall V2) to embed as ROM default")
    ap.add_argument("--emit-zplugin", type=str, default=None, help="Override output .zplugin filename")
    args = ap.parse_args()

    stock_eg = args.eg.resolve().read_bytes()
    if len(stock_eg) != STOCK_SIZE or sha256_bytes(stock_eg) != STOCK_SHA256:
        raise RuntimeError(f"Stock C1.03 EG mismatch (len={len(stock_eg)}, sha={sha256_bytes(stock_eg)})")

    outdir = args.out.resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    is_cleanroom = (args.mode == "cleanroom")

    # 1. Base clean-room stack: Pre-Capture V1.1 + Battery HUD (v19/v18)
    eg = bytearray(bac.build_v11_v18_base(stock_eg, outdir / "v11_batt_base", args.wsl_distro, batt_version=args.batt))

    # 2. Optional full-mode ELF#2 + ROM default High-Recall Bird V2
    embedded_models = False
    elf2_patched = False
    if not is_cleanroom:
        if args.z8_extended is None:
            raise ValueError("--mode full requires --z8-extended /path/to/z8-extended for ELF#2 Slot 36/37")
        apply_elf2_slot36_37(eg, args.z8_extended.resolve())
        elf2_patched = True
        if args.bird_v2 is not None:
            v2_raw = args.bird_v2.resolve().read_bytes()
            # Accept either Z8M1-wrapped (64 B header) or raw PCNNP_744 body
            v2_body = v2_raw[64:] if v2_raw[:4] == b"Z8M1" else v2_raw
            if len(v2_body) != 1_543_726:
                raise ValueError(f"Unexpected PCNNP744_V2 body size: {len(v2_body)} (expected 1543726)")
            eg[0x21E00B0 : 0x21E00B0 + len(v2_body)] = v2_body
            embedded_models = True

    # 3. Compile both freestanding modules into the single 64 KiB NOR cave 0x401B0000..0x401C0000
    hs_bytes, hs_audit = compile_hotswap(outdir, args.wsl_distro, cleanroom_no_elf2=is_cleanroom)
    af_va = (CAVE_START + len(hs_bytes) + 63) & ~63
    af_bytes, af_audit = compile_af_step1(outdir, args.wsl_distro, af_va)
    end_va = af_va + len(af_bytes)
    if end_va > CAVE_END:
        raise RuntimeError(f"Combined cave overflow: {hex(end_va)} > {hex(CAVE_END)}")

    cave_off = CAVE_START - BASE_VA
    cave_end = CAVE_END - BASE_VA
    if any(stock_eg[cave_off:cave_end]) or any(eg[cave_off:cave_end]):
        raise RuntimeError("Shared 64 KiB NOR cave 0x401B0000..0x401C0000 is not empty")
    padding = af_va - CAVE_START - len(hs_bytes)
    eg[cave_off : cave_off + len(hs_bytes) + padding + len(af_bytes)] = hs_bytes + bytes(padding) + af_bytes

    # 4. Install 11 Hot-Swap/EXIF hooks + 5 AF Step1 hooks + 7 PDAF full-width words
    used_sites: set[int] = set()
    hook_audit = []
    for name, va, kind, sym, stock_w, v19_w in HOTSWAP_HOOKS:
        if va in used_sites:
            raise RuntimeError(f"Duplicate hook site: {hex(va)}")
        used_sites.add(va)
        cur = struct.unpack_from("<I", eg, va - BASE_VA)[0]
        allowed_pre = {stock_w, v19_w}
        if name.startswith("P3_HUD_WRAP") or name.startswith("P4_HUD_WRAP") or name.startswith("P5_HUD_WRAP") or name.startswith("P6_HUD_WRAP"):
            allowed_pre.add(encode_branch(va, 0x401A0000, "bl"))
        if cur not in allowed_pre:
            raise RuntimeError(f"{name} preimage mismatch at {hex(va)}: got {hex(cur)}")
        target = hs_audit["symbols"][sym]
        new_w = encode_branch(va, target, kind)
        struct.pack_into("<I", eg, va - BASE_VA, new_w)
        hook_audit.append({"id": name, "va": hex(va), "kind": kind, "target": hex(target), "new_word": hex(new_w)})

    for name, va, kind, sym, stock_w in AF_STEP1_HOOKS:
        if va in used_sites:
            raise RuntimeError(f"Hook site collision: {hex(va)}")
        used_sites.add(va)
        cur = struct.unpack_from("<I", eg, va - BASE_VA)[0]
        if cur != stock_w:
            raise RuntimeError(f"{name} preimage mismatch at {hex(va)}: got {hex(cur)} != {hex(stock_w)}")
        target = af_audit["symbols"][sym]
        new_w = encode_branch(va, target, kind)
        struct.pack_into("<I", eg, va - BASE_VA, new_w)
        hook_audit.append({"id": name, "va": hex(va), "kind": kind, "target": hex(target), "new_word": hex(new_w)})

    for name, va, old_w, new_w in PDAF_PATCHES:
        if va in used_sites:
            raise RuntimeError(f"PDAF site collision: {hex(va)}")
        used_sites.add(va)
        cur = struct.unpack_from("<I", eg, va - BASE_VA)[0]
        if cur != old_w:
            raise RuntimeError(f"{name} preimage mismatch at {hex(va)}: got {hex(cur)} != {hex(old_w)}")
        struct.pack_into("<I", eg, va - BASE_VA, new_w)

    # 5. Clean-room invariants
    if eg[:0x40000] != stock_eg[:0x40000]:
        raise RuntimeError("Boot prefix modified!")
    if is_cleanroom:
        if eg[ELF2_OFFSET : ELF2_OFFSET + ELF2_SIZE] != stock_eg[ELF2_OFFSET : ELF2_OFFSET + ELF2_SIZE]:
            raise RuntimeError("Clean-room invariant violated: ELF#2 modified!")
        for off, length in ((0x20C0000, 0x11C9D4), (0x21E0000, 0x178EDE), (0x2480000, 0x178276)):
            if eg[off : off + length] != stock_eg[off : off + length]:
                raise RuntimeError("Clean-room invariant violated: stock model modified!")

    # 6. Emit SAPLUGIN v6 .zplugin and run full apply-sim / revert-sim / CRC32 verification
    coalesce_gap = 0 if is_cleanroom else 64
    zp_bytes, zp_info = bac.build_zplugin_v6(stock_eg, bytes(eg), coalesce_gap=coalesce_gap)
    if is_cleanroom and zp_info["literal_bytes"] != zp_info["changed_bytes"]:
        raise RuntimeError("Clean-room invariant violated: unmodified stock bytes present in literals!")

    batt_tag = args.batt.upper()
    if args.emit_zplugin:
        zp_name = args.emit_zplugin
    elif is_cleanroom:
        zp_name = f"Z50II-C103-CleanRoom-v3.9.2-PreCapV11-Batt{batt_tag}-PdafFullWidth-BirdAFStep1-HotSwap-E7ATv5.zplugin"
    else:
        zp_name = f"Z50II-C103-LocalFull-v3.9.2-PreCapV11-Batt{batt_tag}-PdafFullWidth-BirdAFStep1-Core2Live-E7ATv5.zplugin"

    zp_path = outdir / zp_name
    zp_path.write_bytes(zp_bytes)

    import tempfile
    with tempfile.TemporaryDirectory() as tmpd:
        tmp = Path(tmpd)
        applied_p = tmp / "applied.bi"
        reverted_p = tmp / "reverted.bi"
        for subcmd in (
            [sys.executable, str(PROJECT / "tools/zc_sappatch_guard.py"), "apply-sim",
             "--pkg", str(zp_path), "--eg", str(args.eg.resolve()), "--out", str(applied_p)],
            [sys.executable, str(PROJECT / "tools/zc_sappatch_guard.py"), "revert-sim",
             "--pkg", str(zp_path), "--eg", str(applied_p), "--orig", str(args.eg.resolve()), "--out", str(reverted_p)],
        ):
            r = subprocess.run(subcmd, capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError(f"zc_sappatch_guard failed:\n{r.stdout}\n{r.stderr}")
        if applied_p.read_bytes() != bytes(eg):
            raise RuntimeError("SAPLUGIN v6 apply-sim output mismatch!")
        if sha256_bytes(reverted_p.read_bytes()) != STOCK_SHA256:
            raise RuntimeError("SAPLUGIN v6 revert-sim failed to restore stock SHA-256!")

    manifest = {
        "schema": "z502-c103-package-manifest/2",
        "generated_by": "tools/build_v39_2.py",
        "version": "v3.9.2",
        "mode": args.mode,
        "clean_room": is_cleanroom,
        "includes_precap_v11": True,
        "battery_hud_version": args.batt,
        "includes_pdaf_fullwidth": True,
        "includes_bird_af_step1_hooks": [4, 5, 7, 8, 16],
        "includes_e7at_v5_exif": True,
        "includes_elf2_core2": elf2_patched,
        "includes_embedded_models": embedded_models,
        "unmodified_stock_literal_bytes": zp_info["literal_bytes"] - zp_info["changed_bytes"],
        "package": zp_path.name,
        "package_sha256": zp_info["sha256"],
        "file_bytes": zp_info["file_bytes"],
        "records": zp_info["records"],
        "affected_units": zp_info["affected_units"],
        "touched_64k_units": zp_info["touched_64k_units"],
        "expected_region_sha256": zp_info["expected_region_sha256"],
        "apply_sim": "PASS",
        "revert_sim": "PASS",
        "revert_sha256": STOCK_SHA256,
        "cave": {
            "start": hex(CAVE_START),
            "end_exclusive": hex(CAVE_END),
            "hotswap_bytes": len(hs_bytes),
            "af_step1_va": hex(af_va),
            "af_step1_bytes": len(af_bytes),
            "headroom_bytes": CAVE_END - end_va,
        },
        "static_audit": {
            "hotswap": {k: v for k, v in hs_audit.items() if k != "symbols"},
            "af_step1": {k: v for k, v in af_audit.items() if k != "symbols"},
        },
        "hooks_installed": len(hook_audit),
        "pdaf_words_installed": len(PDAF_PATCHES),
    }
    Path(str(zp_path) + ".json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
