#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reproducible local builder for full COMBO-v3.8.2-PDAF `.zplugin`.

Zero upstream binaries or model weights are stored in this repository.
Users supply their own legally obtained stock Z50II C1.03 `eg2295_0103d0.bi`
and external upstream repositories locally:
  - Required:
      --eg /path/to/eg2295_0103d0.bi
      --z8-extended /path/to/YCX81/z8-extended  (for Core 2 ELF#2 Slot 36/37 patch)
  - Optional (for full COMBO-v3.8.2 feature parity):
      --z8-arena /path/to/arena_v35.bin         (Single-Point AF + Dynamic-Area AF S/M/L)
      --e7-models /path/to/YCX81/expeed7-models (optional embedded IPU models + SD BIRD_V4L_576_V1.BIN)

Builds:
  PreCapV11 + BattV19 + [optional SinglePointAF + DynAF + IPU models]
  + Core 2 Slot 36/37 ELF#2 patch (Slot 35 kept stock for Z50II)
  + src/hotswap_live_bb/ (v3.8.2: 576x384 live 96 rows/tick, B6:ON release-clear,
    continuous half-press, 250ms B1 freshness gate, b6_seq 255->0 fix,
    SiteA+SiteC 64-slot burst-safe EXIF black-box)
  + EXPEED 7 Full-Width PDAF Optimization (7 ARM64 words)
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shlex
import shutil
import struct
import sys
import zlib
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "tools"))
import build_a2 as base
import build_af_combo as bac
import build_battery_v18 as v18
import build_pdaf_opt as pdaf
import zc_sappatch_guard as guard

BASE_VA = 0x40160000
CAVE_START = 0x401B0000
CAVE_LIMIT = 0x401C0000
CAVE_OFF = CAVE_START - BASE_VA
CAVE_LEN = CAVE_LIMIT - CAVE_START
ELF2_OFFSET = 0x1636DC0
ELF2_SIZE = 0x57BD08
ELF2_STOCK_SHA = "c7787ceda602a291dea500b778aefa682a20a7c6345363d33a3b24fa3bfd041f"
ELF2_PATCHED_SHA = "d93ddd5152ae26edb9a140a403f0b9f0eef98ae471dfcf7a84d3892522b84d15"

MD = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
MD.detail = True
LLSC = {"ldxr", "ldaxr", "ldxp", "ldaxp", "stxr", "stlxr", "stxp", "stlxp"}


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def branch_word(site: int, target: int, kind: str) -> int:
    delta = target - site
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27), (hex(site), hex(target))
    return (0x94000000 if kind == "bl" else 0x14000000) | ((delta >> 2) & 0x03FFFFFF)


def compile_hotswap_live_bb(outdir: Path, wsl_distro: str) -> tuple[bytes, dict[str, int], int]:
    """Compile src/hotswap_live_bb/ via WSL aarch64-linux-gnu-gcc-14 and run Capstone audit."""
    outdir.mkdir(parents=True, exist_ok=True)
    src = base.to_wsl(PROJECT / "src" / "hotswap_live_bb")
    w = base.to_wsl(outdir)
    flags = "-ffixed-x18 -fno-pic -fno-pie -fno-stack-protector -ffreestanding -fno-builtin -O2"
    cmds = [
        f"aarch64-linux-gnu-gcc-14 {flags} -c {shlex.quote(src + '/hotswap_core.c')} -o {shlex.quote(w + '/hotswap_core.o')}",
        f"aarch64-linux-gnu-gcc-14 {flags} -c {shlex.quote(src + '/hotswap_hooks.S')} -o {shlex.quote(w + '/hotswap_hooks.o')}",
        f"aarch64-linux-gnu-gcc-14 -nostdlib -no-pie -Wl,-T,{shlex.quote(src + '/hotswap.ld')} -Wl,--defsym,HOTSWAP_BASE=0x401b0000 -Wl,--build-id=none {shlex.quote(w + '/hotswap_core.o')} {shlex.quote(w + '/hotswap_hooks.o')} -o {shlex.quote(w + '/hotswap_live.elf')}",
        f"aarch64-linux-gnu-objcopy -O binary {shlex.quote(w + '/hotswap_live.elf')} {shlex.quote(w + '/hotswap_live.bin')}",
        f"aarch64-linux-gnu-nm -n {shlex.quote(w + '/hotswap_live.elf')} > {shlex.quote(w + '/symbols.txt')}",
        f"aarch64-linux-gnu-readelf -W -S -r {shlex.quote(w + '/hotswap_live.elf')} > {shlex.quote(w + '/elf-sections.txt')}",
        f"aarch64-linux-gnu-size -A {shlex.quote(w + '/hotswap_live.elf')} > {shlex.quote(w + '/size.txt')}",
    ]
    base.run_wsl(" && ".join(cmds), PROJECT / "src" / "hotswap_live_bb", wsl_distro, outdir / "build_hotswap_live.log")

    payload = (outdir / "hotswap_live.bin").read_bytes()
    assert 0 < len(payload) < CAVE_LEN, f"Payload exceeds 64 KiB cave: {len(payload)}"

    syms: dict[str, int] = {}
    for ln in (outdir / "symbols.txt").read_text(encoding="utf-8", errors="ignore").splitlines():
        q = ln.split()
        if len(q) >= 3:
            try:
                syms[q[2]] = int(q[0], 16)
            except ValueError:
                pass

    secd: dict[str, int] = {}
    for ln in (outdir / "size.txt").read_text(encoding="utf-8", errors="ignore").splitlines():
        q = ln.split()
        if len(q) >= 2 and q[0].startswith("."):
            try:
                secd[q[0]] = int(q[1])
            except ValueError:
                pass
    for k in (".data", ".bss", ".got", ".got.plt"):
        assert secd.get(k, 0) == 0, f"Non-zero section {k}={secd.get(k)}"
    text_len = secd.get(".text", 0)
    assert 0 < text_len <= len(payload)
    rel = (outdir / "elf-sections.txt").read_text(encoding="utf-8", errors="ignore")
    assert rel.count("R_AARCH64_") + rel.count("R_ARM") == 0, "Relocations found in freestanding ELF!"

    for ins in MD.disasm(payload[:text_len], CAVE_START):
        mn = ins.mnemonic.lower()
        assert mn not in LLSC and not mn.startswith(("cas", "swp")), f"LL/SC found: {hex(ins.address)} {mn}"
        for op in ins.operands:
            if op.type == 1:
                rn = MD.reg_name(op.reg).lower()
                assert not (rn.startswith(("v", "q", "d", "s", "h", "b")) and rn[1:].isdigit()), (
                    f"FP/SIMD register {rn} at {hex(ins.address)}: {mn} {ins.op_str}"
                )
    return payload, syms, text_len


def apply_elf2_slot36_37(img: bytearray, z8_extended_dir: Path) -> None:
    patch_py = z8_extended_dir / "modules" / "face-priority" / "xm6_neupro" / "patch_elf2.py"
    if not patch_py.is_file():
        raise SystemExit(
            f"patch_elf2.py not found at {patch_py}. Clone https://github.com/YCX81/z8-extended "
            "and pass --z8-extended /path/to/z8-extended."
        )
    spec = importlib.util.spec_from_file_location("patch_elf2", str(patch_py))
    pe_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pe_mod)
    assert pe_mod.SIZE == ELF2_SIZE
    pe_mod.OFFSET = ELF2_OFFSET
    v0 = pe_mod.verify(img, False)
    assert v0["sha256"] == ELF2_STOCK_SHA, f"Stock ELF#2 SHA mismatch: {v0}"
    pe_mod.apply(img)
    v1 = pe_mod.verify(img, True)
    assert v1["sha256"] == ELF2_PATCHED_SHA
    # Z50II C1.03 iron law: 0x40C91764(35)==1 (NOT raw pass-through), while 36/37 are raw pass-through.
    # Restore Slot 35 to stock 0x41D19080, keep Slot 36 = 0x42126000 (BC2U), bind Slot 37 = 0x42124500.
    struct.pack_into("<I", img, ELF2_OFFSET + 0x468EB4 + 0, 0x41D19080)
    struct.pack_into("<I", img, ELF2_OFFSET + 0x468EB4 + 8, 0x42124500)
    assert list(struct.unpack_from("<III", img, ELF2_OFFSET + 0x468EB4)) == [0x41D19080, 0x42126000, 0x42124500]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--eg", type=Path, required=True, help="Path to stock Z50II C1.03 eg2295_0103d0.bi")
    ap.add_argument("--z8-extended", type=Path, required=True, help="Path to local YCX81/z8-extended clone")
    ap.add_argument("--z8-arena", type=Path, default=None, help="Optional: arena_v35.bin for Single-Point + DynAF")
    ap.add_argument("--e7-models", type=Path, default=None, help="Optional: local YCX81/expeed7-models clone")
    ap.add_argument("--ipu-keys", default="740,744,754", help="IPU models to embed when --e7-models is set (default: 740,744,754; or 'none')")
    ap.add_argument("--bird", choices=["v4", "v3", "v2"], default="v4", help="Bird model variant when 744 is embedded")
    ap.add_argument("--batt", choices=["v18", "v19"], default="v19", help="Battery HUD version (default: v19)")
    ap.add_argument("--out", type=Path, default=PROJECT / "build" / "combo_v38_2")
    ap.add_argument("--wsl-distro", default="Ubuntu")
    ap.add_argument("--emit-zplugin", type=str, default=None)
    args = ap.parse_args()

    pdaf_cfg = json.loads(pdaf.DEFAULT_PDAF_MAP.read_text(encoding="utf-8"))
    hs_cfg = json.loads(bac.DEFAULT_HOTSWAP_MAP.read_text(encoding="utf-8"))
    stock_eg = v18.resolve_eg(args.eg).read_bytes()
    assert len(stock_eg) == pdaf_cfg["firmware"]["size"]
    stock_sha = sha(stock_eg)
    assert stock_sha == pdaf_cfg["firmware"]["sha256"]

    outdir = args.out.resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    # 1. Base: PreCapV11 + BattV19 (+ optional SinglePointAF + DynAF + embedded IPU/NeuPro models)
    img = bac.build_v11_v18_base(stock_eg, outdir / "v11_batt_base", args.wsl_distro, batt_version=args.batt)
    included_af = False
    included_models: list[str] = []
    if args.z8_arena is not None:
        af_map = json.loads(bac.DEFAULT_AF_MAP.read_text(encoding="utf-8"))
        arena_bytes, _ = bac.build_relocated_arena(af_map, args.z8_arena)
        arena_off = int(af_map["memory_layout"]["single_point_arena"]["start"], 16) - BASE_VA
        assert img[arena_off : arena_off + len(arena_bytes)] == b"\x00" * len(arena_bytes), "SinglePoint cave overlap!"
        img[arena_off : arena_off + len(arena_bytes)] = arena_bytes
        for p in af_map["single_point_patches"]:
            va, old_w, new_w = int(p["va"], 16), int(p["old"], 16), int(p["new"], 16)
            assert struct.unpack_from("<I", img, va - BASE_VA)[0] == old_w, hex(va)
            struct.pack_into("<I", img, va - BASE_VA, new_w)
        dyn_dir = outdir / "dynappend"
        dyn_dir.mkdir(parents=True, exist_ok=True)
        dyn_bytes = bac.compile_dynappend(dyn_dir, af_map, args.wsl_distro)
        dyn_off = int(af_map["dynamic_af"]["stub_va"], 16) - BASE_VA
        assert img[dyn_off : dyn_off + len(dyn_bytes)] == b"\x00" * len(dyn_bytes), "DynAF cave overlap!"
        img[dyn_off : dyn_off + len(dyn_bytes)] = dyn_bytes
        for p in af_map["dynamic_af"]["patches"]:
            va, old_w, new_w = int(p["va"], 16), int(p["old"], 16), int(p["new"], 16)
            assert struct.unpack_from("<I", img, va - BASE_VA)[0] == old_w, hex(va)
            struct.pack_into("<I", img, va - BASE_VA, new_w)
        included_af = True
    if args.e7_models is not None and args.ipu_keys.lower() != "none":
        af_map = json.loads(bac.DEFAULT_AF_MAP.read_text(encoding="utf-8"))
        e7_dir = bac.resolve_e7_models(args.e7_models)
        keys = set(k.strip() for k in args.ipu_keys.split(",") if k.strip())
        bac.apply_ipu_models(img, stock_eg, af_map, e7_dir, args.bird, "v1", keys)
        included_models = sorted(keys)

    # 2. Core 2 ELF#2 Slot 36/37 patch (Slot 35 preserved stock for Z50II)
    apply_elf2_slot36_37(img, args.z8_extended.resolve())

    # 3. Compile & install v3.8.2 Core 2 576px live + EXIF black-box payload into 0x401B0000 cave
    payload, syms, text_len = compile_hotswap_live_bb(outdir / "hotswap_live_bb", args.wsl_distro)
    assert img[CAVE_OFF : CAVE_OFF + CAVE_LEN] == b"\x00" * CAVE_LEN, "HotSwap cave not empty!"
    img[CAVE_OFF : CAVE_OFF + len(payload)] = payload

    # 4. Patch all 11 hook sites (7 legacy + P8_LIVE_TAP + P9_HOOK_B1 + P10_EXIF_SITEA + P11_EXIF_SITEC)
    hooks = [
        ("P1_KEY_TAIL_TICK",  0x40D29C2C, "b",  "hs_key_hook",        0x320003E8, 0x320003E8),
        ("P2_SUBMIT_GATE",    0x40C90E40, "b",  "hs_gate_hook",       0xA9BF7BF3, 0xA9BF7BF3),
        ("P3_HUD_WRAP_0",     0x404241B0, "bl", "hs_hud_wrap",        0x97F5EF94, 0x97FFED45),
        ("P4_HUD_WRAP_1",     0x404243A8, "bl", "hs_hud_wrap",        0x97F5EF16, 0x97FFECC7),
        ("P5_HUD_WRAP_2",     0x40424594, "bl", "hs_hud_wrap",        0x97F5EE9B, 0x97FFEC4C),
        ("P6_HUD_WRAP_3",     0x40424740, "bl", "hs_hud_wrap",        0x97F5EE30, 0x97FFEBE1),
        ("P7_DRAW_TEXT_POST", 0x4042B620, "b",  "hs_draw_text_hook",  0xF81B0FFA, 0xF81B0FFA),
        ("P8_LIVE_TAP",       0x40E65DE8, "bl", "hs_live_tap_hook",   0x97F9CF9F, 0x97F9CF9F),
        ("P9_HOOK_B1",        0x410C0848, "bl", "hs_b1_hook",         0x94006ACA, 0x94006ACA),
        ("P10_EXIF_SITEA",    0x40E98E74, "bl", "hs_exif_sitea_hook", 0xB9004E68, 0xB9004E68),
        ("P11_EXIF_SITEC",    0x406F5948, "bl", "hs_exif_sitec_hook", 0x39012AA9, 0x39012AA9),
    ]
    for hid, site, kind, tname, exp_pre, exp_stk in hooks:
        cur = struct.unpack_from("<I", img, site - BASE_VA)[0]
        stk = struct.unpack_from("<I", stock_eg, site - BASE_VA)[0]
        assert cur == exp_pre and stk == exp_stk, (hid, hex(site), hex(cur), hex(exp_pre), hex(stk))
        struct.pack_into("<I", img, site - BASE_VA, branch_word(site, syms[tname], kind))

    # 5. Apply 7 EXPEED 7 PDAF Full-Width optimization words
    applied_pdaf = pdaf.apply_pdaf_patches(img, stock_eg, pdaf_cfg)

    cand = bytes(img)
    cand_sha = sha(cand)

    # 6. Emit SAPLUGIN v6 .zplugin + full apply/revert CRC-32 verification
    zp_name = args.emit_zplugin or "Z50II-C103-COMBO-v3.8.2-PDAF-LocalBuild.zplugin"
    zp_bytes, zp_info = bac.build_zplugin_v6(stock_eg, cand, coalesce_gap=64)
    zp_path = outdir / zp_name
    zp_path.write_bytes(zp_bytes)

    blob, recs, hdr = guard._read_records(zp_path)
    assert hdr["expected_sha256"].hex() == cand_sha and hdr["old_sha256"].hex() == stock_sha
    sim = bytearray(stock_eg)
    guard._apply(sim, blob, recs, "apply")
    assert sha(sim) == cand_sha
    for r0 in reversed(recs):
        s2, e2 = r0["start"], r0["start"] + r0["size"]
        assert (zlib.crc32(sim[s2:e2]) & 0xFFFFFFFF) == r0["post"]
        sim[s2:e2] = stock_eg[s2:e2]
        assert (zlib.crc32(sim[s2:e2]) & 0xFFFFFFFF) == r0["pre"]
    assert sha(sim) == stock_sha

    # 7. Stage BIRD_V4L_576_V1.BIN for SD root if --e7-models provided
    sd_staged = []
    if args.e7_models is not None:
        bird_src = args.e7_models.resolve() / "optimized_models" / "core2_hd" / "BIRD_V4L_576_V1.BIN"
        if bird_src.is_file():
            sd_dir = outdir / "SD_CARD_HOTSWAP"
            sd_dir.mkdir(exist_ok=True)
            shutil.copy2(bird_src, sd_dir / bird_src.name)
            sd_staged.append(bird_src.name)

    summary = {
        "schema": "z502-c103-combo-v382-local/1",
        "package": zp_path.name,
        "package_bytes": len(zp_bytes),
        "package_sha256": sha(zp_bytes),
        "candidate_sha256": cand_sha,
        "records": len(recs),
        "apply_revert_crc32": "PASS",
        "payload_bytes": len(payload),
        "text_len": text_len,
        "hooks": len(hooks),
        "pdaf_patches": len(applied_pdaf),
        "includes_singlepoint_dynaf": included_af,
        "embedded_ipu_models": included_models,
        "sd_card_staged": sd_staged,
    }
    (outdir / (zp_name + ".json")).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
