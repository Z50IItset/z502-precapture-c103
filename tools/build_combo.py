#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reproducible builder for the sealed Z50II C1.03 combo candidate (V1.1 + v18).

Compiles `src/a2/` at relocated code cave `0x401AC000` with `-DA2_ENABLE=1
-DA2_MODE=1 -DA2_PRE_COUNT=0`, builds `v18` battery HUD via `build_battery_v18`,
and applies V1.1 hooks conflict-free to produce `candidate-combo.bi`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "tools"))
import build_a2 as base
import build_battery_v18 as v18

CAVE_VA = 0x401AC000
EXPECTED_UNITS = [26, 65, 66, 230, 231, 245, 246, 911, 913, 914, 916, 917, 1182]


def compile_a2_at_cave(outdir: Path, cave_va: int, wsl_distro: str) -> None:
    wdir = base.to_wsl(outdir)
    src = base.to_wsl(PROJECT / "src/a2")
    cfg = "-DA2_ENABLE=1 -DA2_MODE=1 -DA2_PRE_COUNT=0"
    commands = [
        f"aarch64-linux-gnu-gcc-14 -ffixed-x18 -fno-pic -fno-pie -fno-stack-protector -ffreestanding -fno-builtin {cfg} -c -x assembler-with-cpp -I{shlex.quote(wdir)} {shlex.quote(src + '/payload.S')} -o {shlex.quote(wdir + '/payload.o')}",
        f"aarch64-linux-gnu-gcc-14 -ffixed-x18 -fno-pic -fno-pie -fno-stack-protector -ffreestanding -fno-builtin {cfg} -c {shlex.quote(src + '/config.c')} -o {shlex.quote(wdir + '/config.o')}",
        f"aarch64-linux-gnu-gcc-14 -ffixed-x18 -fno-pic -fno-pie -fno-stack-protector -ffreestanding -fno-builtin -O2 {cfg} -c {shlex.quote(src + '/logic.c')} -o {shlex.quote(wdir + '/logic.o')}",
        f"aarch64-linux-gnu-gcc-14 -nostdlib -no-pie -Wl,-T,{shlex.quote(src + '/payload.ld')} -Wl,--defsym,A2_PAYLOAD_BASE={cave_va:#x} -Wl,--build-id=none {shlex.quote(wdir + '/payload.o')} {shlex.quote(wdir + '/config.o')} {shlex.quote(wdir + '/logic.o')} -o {shlex.quote(wdir + '/a2.elf')}",
        f"aarch64-linux-gnu-objcopy -O binary {shlex.quote(wdir + '/a2.elf')} {shlex.quote(wdir + '/payload.bin')}",
        f"aarch64-linux-gnu-nm -n {shlex.quote(wdir + '/a2.elf')} > {shlex.quote(wdir + '/symbols.txt')}",
        f"aarch64-linux-gnu-readelf -W -S -r {shlex.quote(wdir + '/a2.elf')} > {shlex.quote(wdir + '/elf-sections.txt')}",
        f"aarch64-linux-gnu-objdump -d {shlex.quote(wdir + '/a2.elf')} > {shlex.quote(wdir + '/payload.disasm')}",
    ]
    base.run_wsl(" && ".join(commands), PROJECT, wsl_distro, outdir / "build.log")


def last_instr_addr(disasm: str, func: str) -> int:
    lines = disasm.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.endswith(f"<{func}>:"))
    last = None
    for ln in lines[start + 1:]:
        if not ln.strip():
            break
        m = re.match(r"\s*([0-9a-f]+):", ln)
        if m:
            last = int(m.group(1), 16)
    if last is None:
        raise RuntimeError(f"no instructions in {func}")
    return last


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--eg", type=Path, default=None, help="Path to stock eg2295_0103d0.bi")
    ap.add_argument("--out", type=Path, default=PROJECT / "build/combo")
    ap.add_argument("--wsl-distro", default="Ubuntu")
    args = ap.parse_args()

    mapping_path = PROJECT / "config/c103-a2-five-role-map.json"
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    stock_eg = v18.resolve_eg(args.eg).read_bytes()
    v18_img, v18_meta = v18.build_v18_bytes(stock_eg)

    outdir = args.out.resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    inc = outdir / "a2_generated.inc"
    base.write_include(mapping, inc, CAVE_VA)
    inc.write_text(
        inc.read_text(encoding="utf-8")
        + ".equ A2_FILL0_CONT_BRANCH, 0x14000000\n.equ A2_FILL1_CONT_BRANCH, 0x14000000\n",
        encoding="utf-8",
    )

    compile_a2_at_cave(outdir, CAVE_VA, args.wsl_distro)
    dis = (outdir / "payload.disasm").read_text(encoding="utf-8")
    w0 = last_instr_addr(dis, "a2_fill0")
    w1 = last_instr_addr(dis, "a2_fill1")
    b0 = base.encode_branch(w0, 0x40E7CA44, False)
    b1 = base.encode_branch(w1, 0x40E7CF60, False)
    inc_txt = inc.read_text(encoding="utf-8")
    inc_txt = inc_txt.replace(".equ A2_FILL0_CONT_BRANCH, 0x14000000", f".equ A2_FILL0_CONT_BRANCH, {b0:#x}")
    inc_txt = inc_txt.replace(".equ A2_FILL1_CONT_BRANCH, 0x14000000", f".equ A2_FILL1_CONT_BRANCH, {b1:#x}")
    inc.write_text(inc_txt, encoding="utf-8")
    compile_a2_at_cave(outdir, CAVE_VA, args.wsl_distro)

    payload = (outdir / "payload.bin").read_bytes()
    elf = (outdir / "elf-sections.txt").read_text(encoding="utf-8")
    sections = base.parse_sections(elf)
    for sec in (".data", ".bss", ".got"):
        assert sections.get(sec, 0) == 0, f"nonzero {sec}"
    assert "There are no relocations in this file" in elf
    symbols = base.parse_symbols((outdir / "symbols.txt").read_text(encoding="utf-8"))

    base_va = base.va(mapping["firmware"]["base_va"])
    patched = bytearray(v18_img)
    patches = []
    for role_name, sym in (("mark", "a2_mark"), ("keep", "a2_keep"), ("re_store", "a2_restore"), ("release", "a2_release")):
        for site in mapping["roles"][role_name]["call_sites"]:
            a = base.va(site["call_va"])
            expected = int(site["instruction_word"], 16)
            assert base.word_at(v18_img, a, base_va) == expected
            new = base.encode_branch(a, symbols[sym], True)
            patched[a - base_va:a - base_va + 4] = new.to_bytes(4, "little")
            patches.append({"role": role_name, "site_va": hex(a), "target": hex(symbols[sym]), "link": True})
    for i, site in enumerate(mapping["roles"]["fill"]["call_sites"]):
        a = base.va(site["call_va"]) + 4
        row = next(g for g in site["guard"]["instructions"] if base.va(g["va"]) == a)
        expected = int(row["word"], 16)
        assert base.word_at(v18_img, a, base_va) == expected
        new = base.encode_branch(a, symbols[f"a2_fill{i}"], False)
        patched[a - base_va:a - base_va + 4] = new.to_bytes(4, "little")
        patches.append({"role": f"fill{i}", "site_va": hex(a), "target": hex(symbols[f"a2_fill{i}"]), "link": False})

    cave_off = CAVE_VA - base_va
    assert not any(v18_img[cave_off:cave_off + len(payload)]), "cave not zero"
    patched[cave_off:cave_off + len(payload)] = payload

    result = bytes(patched)
    v18_diff = {i for i, (x, y) in enumerate(zip(stock_eg, v18_img)) if x != y}
    a2_diff = {i for i, (x, y) in enumerate(zip(v18_img, result)) if x != y}
    assert not (v18_diff & a2_diff), "overlap between v18 and A2 V1.1"
    gran = mapping["nor_units"]["granularity_bytes"]
    nor_base = base.va(mapping["nor_units"]["nor_base_va"])
    units = sorted({((base_va + i) - nor_base) // gran for i in (v18_diff | a2_diff)})
    assert units == EXPECTED_UNITS, f"unit mismatch {units} != {EXPECTED_UNITS}"

    out_bi = outdir / "candidate-combo.bi"
    out_bi.write_bytes(result)
    summary = {
        "v18_sha256": v18_meta["candidate_sha256"],
        "candidate_sha256": hashlib.sha256(result).hexdigest(),
        "payload_size_bytes": len(payload),
        "v18_changed_bytes": len(v18_diff),
        "a2_changed_bytes": len(a2_diff),
        "changed_nor_units": units,
        "patches": len(patches),
    }
    (outdir / "combo-manifest.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
