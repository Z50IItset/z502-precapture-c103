#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reproducible builder for Z50II C1.03 AF + Pre-Capture (V1.1) + Battery HUD (v18).

Combines clean-room V1.1 C15/C30 14-bit RAW pre-capture (`0x401AC000`),
experimental four-profile battery HUD v18 (`0x401A0000`), relocated Single-Point AF
subject detection (`0x401E4000`, from third_party/z8-single-point-subject-detection),
Dynamic-Area AF S/M/L subject detection (`src/af/dynappend.S` at `0x401E5DC0` +
D1..D6 + S1 mode-2 allowlist), and optional EXPEED 7 IPU/NeuPro-S upgraded models
(`YCX81/expeed7-models`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import struct
import sys
import zlib
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "tools"))
import build_a2 as base
import build_battery_v18 as v18
import build_battery_v19 as v19
import build_combo as combo_v11

DEFAULT_AF_MAP = PROJECT / "config/c103-af-singlepoint-dyn-map.json"
DEFAULT_HOTSWAP_MAP = PROJECT / "config/c103-hotswap-hooks.json"
DEFAULT_DYN_BASE = 0x401E5DC0
DEFAULT_ARENA_VA = 0x401E4000
NOR_UNIT_SIZE = 0x10000
Z50II_FW_C103 = 0x00010003


def encode_movz_x(rd: int, imm16: int, shift: int = 0) -> int:
    hw = shift // 16
    return 0xD2800000 | (hw << 21) | ((imm16 & 0xFFFF) << 5) | (rd & 0x1F)


def encode_movk_x(rd: int, imm16: int, shift: int) -> int:
    hw = shift // 16
    return 0xF2800000 | (hw << 21) | ((imm16 & 0xFFFF) << 5) | (rd & 0x1F)


def resolve_e7_models(explicit: Path | None) -> Path:
    candidates = []
    if explicit is not None:
        candidates.append(explicit)
    env_p = os.environ.get("EXPEED7_MODELS_DIR")
    if env_p:
        candidates.append(Path(env_p))
    # Search common sibling paths for external YCX81/expeed7-models clone
    for p in PROJECT.parents:
        candidates.append(p / "research_af/repos/expeed7-models")
        candidates.append(p / "expeed7-models")
    for c in candidates:
        if c and (c / "optimized_models/ipu").is_dir():
            return c.resolve()
    raise SystemExit(
        "EXPEED 7 models directory not found; clone https://github.com/YCX81/expeed7-models "
        "and pass --e7-models /path/to/expeed7-models (or set EXPEED7_MODELS_DIR)."
    )


def resolve_z8_arena(explicit: Path | None, af_map: dict) -> Path:
    candidates = []
    if explicit is not None:
        candidates.append(explicit)
    env_p = os.environ.get("Z8_ARENA_BIN")
    if env_p:
        candidates.append(Path(env_p))
    for p in PROJECT.parents:
        candidates.append(p / "research_af/repos/z8-single-point-subject-detection/data/arena_v35.bin")
        candidates.append(p / "z8-single-point-subject-detection/data/arena_v35.bin")
    for c in candidates:
        if c and c.is_file():
            return c.resolve()
    raise SystemExit(
        f"External {af_map['z8_arena']['expected_path']} not found; clone "
        f"{af_map['z8_arena']['upstream']} locally and pass --z8-arena /path/to/arena_v35.bin "
        "(or set Z8_ARENA_BIN)."
    )


def compile_dynappend(outdir: Path, af_map: dict, wsl_distro: str) -> bytes:
    """Compile src/af/dynappend.S via WSL aarch64-linux-gnu-gcc-14 and verify sections."""
    dyn_cfg = af_map["dynamic_af"]
    dyn_va = int(dyn_cfg["stub_va"], 16)
    builder_va = int(dyn_cfg["builder_va"], 16)
    common_va = int(dyn_cfg["common_tail_va"], 16)
    orig_va = int(dyn_cfg["orig_cont_va"], 16)

    inc = outdir / "dynappend_generated.inc"
    inc.write_text(
        "\n".join(
            [
                f".equ DYN_BL_BUILDER, {base.encode_branch(dyn_va + 0x30, builder_va, True):#x}",
                f".equ DYN_B_COMMON_TAIL, {base.encode_branch(dyn_va + 0x84, common_va, False):#x}",
                f".equ DYN_B_ORIG_CONT, {base.encode_branch(dyn_va + 0x8C, orig_va, False):#x}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    wdir = base.to_wsl(outdir)
    src = base.to_wsl(PROJECT / "src/af")
    commands = [
        f"aarch64-linux-gnu-gcc-14 -ffixed-x18 -fno-pic -fno-pie -fno-stack-protector -ffreestanding -fno-builtin -c -x assembler-with-cpp -I{shlex.quote(wdir)} {shlex.quote(src + '/dynappend.S')} -o {shlex.quote(wdir + '/dynappend.o')}",
        f"aarch64-linux-gnu-gcc-14 -nostdlib -no-pie -Wl,-T,{shlex.quote(src + '/dynappend.ld')} -Wl,--defsym,DYN_BASE={dyn_va:#x} -Wl,--build-id=none {shlex.quote(wdir + '/dynappend.o')} -o {shlex.quote(wdir + '/dynappend.elf')}",
        f"aarch64-linux-gnu-objcopy -O binary {shlex.quote(wdir + '/dynappend.elf')} {shlex.quote(wdir + '/dynappend.bin')}",
        f"aarch64-linux-gnu-readelf -W -S -r {shlex.quote(wdir + '/dynappend.elf')} > {shlex.quote(wdir + '/dynappend-sections.txt')}",
        f"aarch64-linux-gnu-objdump -d {shlex.quote(wdir + '/dynappend.elf')} > {shlex.quote(wdir + '/dynappend.disasm')}",
    ]
    base.run_wsl(" && ".join(commands), PROJECT, wsl_distro, outdir / "dynappend-build.log")

    elf = (outdir / "dynappend-sections.txt").read_text(encoding="utf-8")
    sections = base.parse_sections(elf)
    for sec in (".data", ".bss", ".got"):
        assert sections.get(sec, 0) == 0, f"nonzero {sec} in dynappend.elf"
    assert "There are no relocations in this file" in elf

    stub_bytes = (outdir / "dynappend.bin").read_bytes()
    exp_len = af_map["memory_layout"]["dynamic_af_stub"]["bytes"]
    exp_sha = af_map["memory_layout"]["dynamic_af_stub"]["sha256"]
    assert len(stub_bytes) == exp_len, f"dynappend size {len(stub_bytes)} != {exp_len}"
    assert hashlib.sha256(stub_bytes).hexdigest() == exp_sha, "dynappend sha256 mismatch"
    return stub_bytes


def build_relocated_arena(af_map: dict, arena_path: Path | None = None) -> tuple[bytes, dict]:
    """Relocate external Z8 arena_v35.bin to Z50II C1.03 and assert zero unmapped branches/consts."""
    zcfg = af_map["z8_arena"]
    src_path = resolve_z8_arena(arena_path, af_map)
    raw = bytearray(src_path.read_bytes())
    assert len(raw) == zcfg["bytes"], f"Unexpected arena size: {len(raw)}"
    assert hashlib.sha256(raw).hexdigest() == zcfg["sha256"], "arena_v35.bin sha256 mismatch"

    zr0, zr1 = zcfg["zero_range"]
    raw[zr0:zr1] = b"\x00" * (zr1 - zr0)

    arena_va = int(af_map["memory_layout"]["single_point_arena"]["start"], 16)
    arena_end = arena_va + len(raw)
    branch_map = {int(k, 16): int(v, 16) for k, v in zcfg["branch_map"].items()}
    const_map = {int(k, 16): int(v, 16) for k, v in zcfg["const64_map"].items()}
    unchanged_consts = {int(v, 16) for v in zcfg["unchanged_const64"]}

    branch_count = 0
    for off in range(0, len(raw), 4):
        if zr0 <= off < zr1:
            continue
        w = struct.unpack_from("<I", raw, off)[0]
        if (w & 0x7C000000) == 0x14000000:
            link = bool(w & 0x80000000)
            imm = w & 0x03FFFFFF
            if imm & 0x02000000:
                imm -= 0x04000000
            va = arena_va + off
            tgt = va + imm * 4
            if not (arena_va <= tgt < arena_end):
                assert tgt in branch_map, f"Unmapped branch {hex(va)} -> {hex(tgt)}"
                struct.pack_into("<I", raw, off, base.encode_branch(va, branch_map[tgt], link))
                branch_count += 1

    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    insns = list(md.disasm(bytes(raw), arena_va))
    const_count = 0
    for idx, insn in enumerate(insns):
        if arena_va + zr0 <= insn.address < arena_va + zr1:
            continue
        if insn.mnemonic == "mov" and insn.op_str.startswith("x") and "#" in insn.op_str:
            reg_s = insn.op_str.split(",")[0]
            try:
                rd = int(reg_s[1:])
                val = int(insn.op_str.split("#")[1], 16)
            except ValueError:
                continue
            chain = [(insn.address, 0)]
            for k in range(1, 7):
                if idx + k >= len(insns):
                    break
                ni = insns[idx + k]
                if ni.mnemonic == "movk" and ni.op_str.startswith(reg_s + ","):
                    parts = ni.op_str.split(",")
                    sh = int(parts[2].strip().split("#")[1])
                    val |= int(parts[1].strip().lstrip("#"), 16) << sh
                    chain.append((ni.address, sh))
            if len(chain) >= 2 and val >= 0x40000000:
                if val in unchanged_consts:
                    continue
                assert val in const_map, f"Unmapped const {hex(val)} at {hex(insn.address)}"
                new_val = const_map[val]
                for addr, sh in chain:
                    imm16 = (new_val >> sh) & 0xFFFF
                    new_w = encode_movz_x(rd, imm16, 0) if sh == 0 else encode_movk_x(rd, imm16, sh)
                    struct.pack_into("<I", raw, addr - arena_va, new_w)
                const_count += 1

    for sp in zcfg["struct_patches"]:
        va = int(sp["va"], 16)
        old_w = int(sp["old"], 16)
        new_w = int(sp["new"], 16)
        off = va - arena_va
        cur = struct.unpack_from("<I", raw, off)[0]
        assert cur == old_w, f"Struct patch mismatch at {hex(va)} ({sp['note']})"
        struct.pack_into("<I", raw, off, new_w)

    # Zero-leftover check
    valid_branches = set(branch_map.values())
    valid_consts = set(const_map.values()) | unchanged_consts
    for idx, insn in enumerate(md.disasm(bytes(raw), arena_va)):
        if arena_va + zr0 <= insn.address < arena_va + zr1:
            continue
        if insn.mnemonic in ("b", "bl"):
            tgt = int(insn.op_str.lstrip("#"), 16)
            if not (arena_va <= tgt < arena_end):
                assert tgt in valid_branches, f"Leftover branch {hex(insn.address)} -> {hex(tgt)}"

    return bytes(raw), {
        "arena_va": hex(arena_va),
        "arena_bytes": len(raw),
        "relocated_branches": branch_count,
        "relocated_const64": const_count,
        "struct_offset_patches": len(zcfg["struct_patches"]),
    }


def apply_ipu_models(
    eg: bytearray,
    stock_eg: bytes,
    af_map: dict,
    e7_dir: Path,
    bird_variant: str,
    vehicle_variant: str,
    ipu_keys: set[str] | None,
) -> list[dict]:
    results = []
    selection = {"700": "opt", "740": "opt", "744": bird_variant, "750": vehicle_variant, "754": "opt"}
    for key, var_key in selection.items():
        if ipu_keys is not None and key not in ipu_keys:
            continue
        if var_key == "stock":
            continue
        spec = af_map["ipu_models"][key]
        var = spec["variants"][var_key]
        fname, exp_sha = var["file"], var["sha256"]
        raw = (e7_dir / "optimized_models/ipu" / fname).read_bytes()
        assert len(raw) == spec["body"] + 0x40, f"{fname}: size {len(raw)} != {spec['body'] + 0x40}"
        assert hashlib.sha256(raw).hexdigest() == exp_sha, f"{fname}: sha256 mismatch"
        assert raw[:4] == b"Z8M1", f"{fname}: bad Z8M1 magic"
        assert struct.unpack_from("<I", raw, 0x10)[0] == spec["body"]
        assert (zlib.crc32(memoryview(raw)[:0x3C]) & 0xFFFFFFFF) == struct.unpack_from("<I", raw, 0x3C)[0]
        assert (zlib.crc32(memoryview(raw)[0x40:]) & 0xFFFFFFFF) == struct.unpack_from("<I", raw, 0x14)[0]

        off = int(spec["offset"], 16)
        hdr_len = spec["header"]
        body_len = spec["body"]
        total_len = spec["total"]
        hdr = stock_eg[off : off + hdr_len]
        assert hdr[:5] == b"PCNNP"
        assert struct.unpack_from("<QQQ", hdr, 0x18) == (hdr_len, body_len, total_len)
        assert hashlib.sha256(hdr).hexdigest() == spec["header_sha256"]

        new_body = raw[0x40:]
        old_body = stock_eg[off + hdr_len : off + hdr_len + body_len]
        eg[off + hdr_len : off + hdr_len + body_len] = new_body
        diff_bytes = sum(a != b for a, b in zip(old_body, new_body))
        results.append(
            {
                "key": f"PCNNP_{key}",
                "label": spec["label"],
                "variant": var_key,
                "file": fname,
                "body_offset": hex(off + hdr_len),
                "body_bytes": body_len,
                "diff_bytes": diff_bytes,
            }
        )
    return results


def apply_neupro_models(eg: bytearray, stock_eg: bytes, af_map: dict, e7_dir: Path) -> list[dict]:
    results = []
    for key, spec in af_map["neupro_models"].items():
        off = int(spec["offset"], 16)
        size = spec["size"]
        old_blob = stock_eg[off : off + size]
        assert hashlib.sha256(old_blob).hexdigest() == spec["stock_sha256"]
        new_blob = (e7_dir / "optimized_models/neupro_s" / spec["file"]).read_bytes()
        assert len(new_blob) == size
        assert hashlib.sha256(new_blob).hexdigest() == spec["file_sha256"]
        assert new_blob[:16] == old_blob[:16]
        eg[off : off + size] = new_blob
        diff_bytes = sum(a != b for a, b in zip(old_blob, new_blob))
        results.append({"key": key, "label": spec["label"], "file": spec["file"], "offset": hex(off), "bytes": size, "diff_bytes": diff_bytes})
    return results


def compile_hotswap(outdir: Path, hs_cfg: dict, wsl_distro: str) -> bytes:
    """Compile src/hotswap/{hotswap_core.c,hotswap_hooks.S} via WSL aarch64-linux-gnu-gcc-14."""
    p_va = int(hs_cfg["payload"]["va"], 16)
    wdir = base.to_wsl(outdir)
    src = base.to_wsl(PROJECT / "src/hotswap")
    flags = "-ffixed-x18 -fno-pic -fno-pie -fno-stack-protector -ffreestanding -fno-builtin -O2"
    commands = [
        f"aarch64-linux-gnu-gcc-14 {flags} -c {shlex.quote(src + '/hotswap_core.c')} -o {shlex.quote(wdir + '/hotswap_core.o')}",
        f"aarch64-linux-gnu-gcc-14 {flags} -c {shlex.quote(src + '/hotswap_hooks.S')} -o {shlex.quote(wdir + '/hotswap_hooks.o')}",
        f"aarch64-linux-gnu-gcc-14 -nostdlib -no-pie -Wl,-T,{shlex.quote(src + '/hotswap.ld')} -Wl,--defsym,HOTSWAP_BASE={p_va:#x} -Wl,--build-id=none {shlex.quote(wdir + '/hotswap_core.o')} {shlex.quote(wdir + '/hotswap_hooks.o')} -o {shlex.quote(wdir + '/bird744_hotswap.elf')}",
        f"aarch64-linux-gnu-objcopy -O binary {shlex.quote(wdir + '/bird744_hotswap.elf')} {shlex.quote(wdir + '/bird744_hotswap.bin')}",
        f"aarch64-linux-gnu-readelf -W -S -r {shlex.quote(wdir + '/bird744_hotswap.elf')} > {shlex.quote(wdir + '/hotswap-sections.txt')}",
        f"aarch64-linux-gnu-objdump -d {shlex.quote(wdir + '/bird744_hotswap.elf')} > {shlex.quote(wdir + '/bird744_hotswap.disasm')}",
    ]
    base.run_wsl(" && ".join(commands), PROJECT, wsl_distro, outdir / "hotswap-build.log")

    elf = (outdir / "hotswap-sections.txt").read_text(encoding="utf-8")
    sections = base.parse_sections(elf)
    for sec in (".data", ".bss", ".got"):
        assert sections.get(sec, 0) == 0, f"nonzero {sec} in bird744_hotswap.elf"
    assert "There are no relocations in this file" in elf

    payload = (outdir / "bird744_hotswap.bin").read_bytes()
    exp_len = hs_cfg["payload"]["size"]
    exp_sha = hs_cfg["payload"]["sha256"]
    assert len(payload) == exp_len, f"hotswap size {len(payload)} != {exp_len}"
    assert hashlib.sha256(payload).hexdigest() == exp_sha, "hotswap sha256 mismatch"
    return payload


def build_v11_v18_base(stock_eg: bytes, base_dir: Path, wsl_distro: str, batt_version: str = "v18") -> bytearray:
    """Reproduce V1.1 Pre-Capture + v18/v19 Battery HUD clean-room inside base_dir."""
    a2_map_path = PROJECT / "config/c103-a2-five-role-map.json"
    a2_map = json.loads(a2_map_path.read_text(encoding="utf-8"))
    batt_mod = v19 if batt_version == "v19" else v18
    v18_img, _ = batt_mod.build_v18_bytes(stock_eg)

    base_dir.mkdir(parents=True, exist_ok=True)
    inc = base_dir / "a2_generated.inc"
    base.write_include(a2_map, inc, combo_v11.CAVE_VA)
    inc.write_text(
        inc.read_text(encoding="utf-8")
        + ".equ A2_FILL0_CONT_BRANCH, 0x14000000\n.equ A2_FILL1_CONT_BRANCH, 0x14000000\n",
        encoding="utf-8",
    )
    combo_v11.compile_a2_at_cave(base_dir, combo_v11.CAVE_VA, wsl_distro)
    dis = (base_dir / "payload.disasm").read_text(encoding="utf-8")
    b0 = base.encode_branch(combo_v11.last_instr_addr(dis, "a2_fill0"), 0x40E7CA44, False)
    b1 = base.encode_branch(combo_v11.last_instr_addr(dis, "a2_fill1"), 0x40E7CF60, False)
    inc_txt = inc.read_text(encoding="utf-8")
    inc_txt = inc_txt.replace(".equ A2_FILL0_CONT_BRANCH, 0x14000000", f".equ A2_FILL0_CONT_BRANCH, {b0:#x}")
    inc_txt = inc_txt.replace(".equ A2_FILL1_CONT_BRANCH, 0x14000000", f".equ A2_FILL1_CONT_BRANCH, {b1:#x}")
    inc.write_text(inc_txt, encoding="utf-8")
    combo_v11.compile_a2_at_cave(base_dir, combo_v11.CAVE_VA, wsl_distro)

    payload = (base_dir / "payload.bin").read_bytes()
    elf = (base_dir / "elf-sections.txt").read_text(encoding="utf-8")
    sections = base.parse_sections(elf)
    for sec in (".data", ".bss", ".got"):
        assert sections.get(sec, 0) == 0
    assert "There are no relocations in this file" in elf
    symbols = base.parse_symbols((base_dir / "symbols.txt").read_text(encoding="utf-8"))

    base_va = base.va(a2_map["firmware"]["base_va"])
    patched = bytearray(v18_img)
    for role_name, sym in (("mark", "a2_mark"), ("keep", "a2_keep"), ("re_store", "a2_restore"), ("release", "a2_release")):
        for site in a2_map["roles"][role_name]["call_sites"]:
            a = base.va(site["call_va"])
            assert base.word_at(v18_img, a, base_va) == int(site["instruction_word"], 16)
            patched[a - base_va : a - base_va + 4] = base.encode_branch(a, symbols[sym], True).to_bytes(4, "little")
    for i, site in enumerate(a2_map["roles"]["fill"]["call_sites"]):
        a = base.va(site["call_va"]) + 4
        row = next(g for g in site["guard"]["instructions"] if base.va(g["va"]) == a)
        assert base.word_at(v18_img, a, base_va) == int(row["word"], 16)
        patched[a - base_va : a - base_va + 4] = base.encode_branch(a, symbols[f"a2_fill{i}"], False).to_bytes(4, "little")

    cave_off = combo_v11.CAVE_VA - base_va
    assert not any(v18_img[cave_off : cave_off + len(payload)])
    patched[cave_off : cave_off + len(payload)] = payload
    return patched


def build_zplugin_v6(
    stock_eg: bytes,
    patched_eg: bytes,
    coalesce_gap: int = 64,
    vendor: str = "Nikon",
    model: str = "Z50II",
    firmware: int = Z50II_FW_C103,
    region: int = 1,
) -> tuple[bytes, dict]:
    """Emit and offline-verify SAPLUGIN v6 (.zplugin)."""
    assert len(stock_eg) == len(patched_eg)
    n = len(stock_eg)
    runs: list[tuple[int, int]] = []
    i = 0
    while i < n:
        if stock_eg[i] == patched_eg[i]:
            i += 1
            continue
        start = i
        while i < n and stock_eg[i] != patched_eg[i]:
            i += 1
        if runs and start - (runs[-1][0] + runs[-1][1]) <= coalesce_gap:
            ps, _ = runs[-1]
            runs[-1] = (ps, i - ps)
        else:
            runs.append((start, i - start))

    count = len(runs)
    table_off = 256
    data_off = table_off + count * 32
    literals = bytearray()
    records = bytearray()
    cursor = data_off
    for off, length in runs:
        orig_crc = zlib.crc32(memoryview(stock_eg)[off : off + length]) & 0xFFFFFFFF
        new_slice = memoryview(patched_eg)[off : off + length]
        new_crc = zlib.crc32(new_slice) & 0xFFFFFFFF
        records += struct.pack("<IIQQII", region, length, off, cursor, orig_crc, new_crc)
        literals += new_slice
        cursor += length

    body_bytes = bytes(records) + bytes(literals)
    body_sha = hashlib.sha256(body_bytes).digest()
    orig_sha = hashlib.sha256(stock_eg).digest()
    res_sha = hashlib.sha256(patched_eg).digest()
    vendor_b = vendor.encode("ascii").ljust(32, b"\x00")
    model_b = model.encode("ascii").ljust(32, b"\x00")

    header = struct.pack(
        "<8s4H4I32s32s4Q32s32s32s32s",
        b"ZPLUGIN\x00",
        6,
        256,
        32,
        0,
        count,
        region,
        firmware,
        0,
        vendor_b,
        model_b,
        n,
        table_off,
        data_off,
        cursor,
        bytes(32),
        orig_sha,
        res_sha,
        body_sha,
    )
    blob = header + body_bytes

    # Bidirectional replay self-check
    replay = bytearray(stock_eg)
    for idx in range(count):
        r_reg, r_len, r_off, r_data, r_ocrc, r_rcrc = struct.unpack_from("<IIQQII", blob, table_off + idx * 32)
        assert r_reg == region and r_len >= 1
        assert (zlib.crc32(memoryview(stock_eg)[r_off : r_off + r_len]) & 0xFFFFFFFF) == r_ocrc
        lit = memoryview(blob)[r_data : r_data + r_len]
        assert (zlib.crc32(lit) & 0xFFFFFFFF) == r_rcrc
        replay[r_off : r_off + r_len] = lit
    assert hashlib.sha256(replay).digest() == res_sha

    # Match ZFlashCore/zc_sappatch_guard physical 64 KiB NOR erase-unit numbering (EG extent base 0x160000 -> unit 22)
    eg_base_unit = 0x160000 // NOR_UNIT_SIZE
    touched_units = sorted(
        {eg_base_unit + ((off + k) >> 16) for off, length in runs for k in range(0, length, NOR_UNIT_SIZE)}
        | {eg_base_unit + ((off + length - 1) >> 16) for off, length in runs}
    )
    changed_bytes = sum(a != b for a, b in zip(stock_eg, patched_eg))
    return blob, {
        "file_bytes": len(blob),
        "records": count,
        "literal_bytes": len(literals),
        "changed_bytes": changed_bytes,
        "coalesce_gap": coalesce_gap,
        "affected_units": touched_units,
        "touched_64k_units": len(touched_units),
        "sha256": hashlib.sha256(blob).hexdigest(),
        "expected_region_sha256": res_sha.hex(),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--eg", type=Path, default=None, help="Path to stock Z50II C1.03 eg2295_0103d0.bi")
    ap.add_argument("--out", type=Path, default=PROJECT / "build/af_combo")
    ap.add_argument("--wsl-distro", default="Ubuntu")
    ap.add_argument("--z8-arena", type=Path, default=None, help="Override path to Z8 arena_v35.bin")
    ap.add_argument("--e7-models", type=Path, default=None, help="Path to cloned YCX81/expeed7-models repo")
    ap.add_argument("--skip-combo", action="store_true", help="Omit V1.1 Pre-Capture + Battery HUD")
    ap.add_argument("--batt", choices=["v18", "v19"], default="v18", help="Battery HUD version (default: v18; v19 adds anti-burst-sag + 6500 mV floor)")
    ap.add_argument("--hotswap", action="store_true", help="Include in-camera rebootless tri-profile bird hot-swap (0x401B0000)")
    ap.add_argument("--no-dynamic-af", action="store_true", help="Omit Dynamic-Area AF (S/M/L)")
    ap.add_argument("--ipu-keys", type=str, default=None, help="Comma-separated IPU keys (e.g. 740,744,754)")
    ap.add_argument("--models", action="store_true", help="Include all 5 IPU + 2 NeuPro-S upgraded models")
    ap.add_argument("--bird", choices=["v4", "v3_cal", "v3", "v2", "stock"], default="v4")
    ap.add_argument("--vehicle", choices=["cal", "opt", "stock"], default="cal")
    ap.add_argument("--neupro", action="store_true", help="Include NeuPro-S Auto-mode models")
    ap.add_argument("--emit-zplugin", type=str, default=None, help="Output .zplugin filename inside --out")
    ap.add_argument(
        "--coalesce-gap",
        type=int,
        default=None,
        help="SAPLUGIN gap coalesce threshold (default: 0 for code-only, 64 when AI models are included)",
    )
    args = ap.parse_args()

    af_map = json.loads(DEFAULT_AF_MAP.read_text(encoding="utf-8"))
    stock_eg = v18.resolve_eg(args.eg).read_bytes()
    base_va = int(af_map["firmware"]["base_va"], 16)
    assert hashlib.sha256(stock_eg).hexdigest() == af_map["firmware"]["sha256"], "Stock C1.03 EG SHA mismatch"

    outdir = args.out.resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    if args.skip_combo:
        eg = bytearray(stock_eg)
    else:
        eg = build_v11_v18_base(stock_eg, outdir / "v11_v18_base", args.wsl_distro, batt_version=args.batt)

    # 1. Single-Point AF Subject Detection
    arena_bytes, arena_info = build_relocated_arena(af_map, args.z8_arena)
    arena_off = int(af_map["memory_layout"]["single_point_arena"]["start"], 16) - base_va
    assert eg[arena_off : arena_off + len(arena_bytes)] == b"\x00" * len(arena_bytes), "SinglePoint cave overlap!"
    eg[arena_off : arena_off + len(arena_bytes)] = arena_bytes
    for p in af_map["single_point_patches"]:
        va, old_w, new_w = int(p["va"], 16), int(p["old"], 16), int(p["new"], 16)
        cur = struct.unpack_from("<I", eg, va - base_va)[0]
        assert cur == old_w, f"Preimage mismatch at {hex(va)} ({p['note']}): got {hex(cur)}"
        struct.pack_into("<I", eg, va - base_va, new_w)

    report: dict = {
        "firmware_sha256": af_map["firmware"]["sha256"],
        "includes_precap_v11_batt_hud": not args.skip_combo,
        "battery_hud_version": None if args.skip_combo else args.batt,
        "single_point_af": arena_info,
    }

    # 2. Dynamic-Area AF (S/M/L) Subject Detection
    if not args.no_dynamic_af:
        dyn_dir = outdir / "dynappend"
        dyn_dir.mkdir(parents=True, exist_ok=True)
        dyn_bytes = compile_dynappend(dyn_dir, af_map, args.wsl_distro)
        dyn_va = int(af_map["dynamic_af"]["stub_va"], 16)
        dyn_off = dyn_va - base_va
        assert eg[dyn_off : dyn_off + len(dyn_bytes)] == b"\x00" * len(dyn_bytes), "DynAF cave overlap!"
        eg[dyn_off : dyn_off + len(dyn_bytes)] = dyn_bytes
        for p in af_map["dynamic_af"]["patches"]:
            va, old_w, new_w = int(p["va"], 16), int(p["old"], 16), int(p["new"], 16)
            cur = struct.unpack_from("<I", eg, va - base_va)[0]
            assert cur == old_w, f"DynAF preimage mismatch at {hex(va)} ({p['note']}): got {hex(cur)}"
            struct.pack_into("<I", eg, va - base_va, new_w)
        report["dynamic_af"] = {
            "enabled": True,
            "stub_va": hex(dyn_va),
            "stub_bytes": len(dyn_bytes),
            "stub_sha256": hashlib.sha256(dyn_bytes).hexdigest(),
            "patches": len(af_map["dynamic_af"]["patches"]),
        }

    # 3. Optional EXPEED 7 Upgraded AI Models
    if args.models or args.ipu_keys or args.neupro:
        e7_dir = resolve_e7_models(args.e7_models)
        keys = set(k.strip() for k in args.ipu_keys.split(",") if k.strip()) if args.ipu_keys else None
        if args.models or args.ipu_keys:
            report["ipu_models"] = apply_ipu_models(eg, stock_eg, af_map, e7_dir, args.bird, args.vehicle, keys)
        if args.models or args.neupro:
            report["neupro_models"] = apply_neupro_models(eg, stock_eg, af_map, e7_dir)

    # 4. Optional In-Camera Rebootless Tri-Profile Bird Hot-Swap (0x401B0000)
    if args.hotswap:
        assert not args.skip_combo, "--hotswap requires Battery HUD (cannot be combined with --skip-combo)"
        hs_cfg = json.loads(DEFAULT_HOTSWAP_MAP.read_text(encoding="utf-8"))
        hs_dir = outdir / "hotswap"
        hs_dir.mkdir(parents=True, exist_ok=True)
        hs_bytes = compile_hotswap(hs_dir, hs_cfg, args.wsl_distro)
        hs_va = int(hs_cfg["payload"]["va"], 16)
        hs_off = hs_va - base_va
        assert eg[hs_off : hs_off + len(hs_bytes)] == b"\x00" * len(hs_bytes), "HotSwap cave overlap!"
        eg[hs_off : hs_off + len(hs_bytes)] = hs_bytes
        for p in hs_cfg["patches"]:
            va = int(p["va"], 16)
            exp_pre = int(p.get("v18_stage_old_word", p["old_word"]), 16)
            new_w = int(p["new_word"], 16)
            cur = struct.unpack_from("<I", eg, va - base_va)[0]
            assert cur == exp_pre, f"HotSwap preimage mismatch at {hex(va)} ({p['name']}): got {hex(cur)} != {hex(exp_pre)}"
            struct.pack_into("<I", eg, va - base_va, new_w)
        report["hotswap"] = {
            "enabled": True,
            "payload_va": hex(hs_va),
            "payload_bytes": len(hs_bytes),
            "payload_sha256": hashlib.sha256(hs_bytes).hexdigest(),
            "patches": len(hs_cfg["patches"]),
        }

    assert eg[:0x40000] == stock_eg[:0x40000], "Boot prefix modified!"

    out_bi = outdir / "candidate-af-combo.bi"
    out_bi.write_bytes(bytes(eg))
    report["candidate_bi"] = str(out_bi)
    report["candidate_sha256"] = hashlib.sha256(eg).hexdigest()

    if args.emit_zplugin:
        has_models = bool(args.models or args.ipu_keys or args.neupro)
        gap = args.coalesce_gap if args.coalesce_gap is not None else (64 if has_models else 0)
        zp_bytes, zp_info = build_zplugin_v6(stock_eg, bytes(eg), coalesce_gap=gap)
        zp_path = outdir / args.emit_zplugin
        zp_path.write_bytes(zp_bytes)
        manifest = {
            "schema": "z502-c103-package-manifest/1",
            "generated_by": "tools/build_af_combo.py",
            "version": 1,
            "package": zp_path.name,
            "package_sha256": zp_info["sha256"],
            "installable": True,
            "dryrun": False,
            "region": {"file": "eg2295_0103d0.bi", "bytes": len(stock_eg), "sha256": af_map["firmware"]["sha256"]},
            "patched": {"file": out_bi.name, "bytes": len(eg), "sha256": report["candidate_sha256"], "changed_bytes": zp_info["changed_bytes"]},
            "records": zp_info["records"],
            "literal_bytes": zp_info["literal_bytes"],
            "file_bytes": zp_info["file_bytes"],
            "affected_units": zp_info["affected_units"],
            "expected_region_sha256": zp_info["expected_region_sha256"],
            "warnings": [],
        }
        Path(str(zp_path) + ".json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
        report["zplugin"] = manifest

    (outdir / "af-combo-manifest.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
