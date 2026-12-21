#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Recompile src/hotswap/ via WSL GCC-14 and sync config/c103-hotswap-hooks.json.

Verifies `.data/.bss/.got == 0`, `0` relocations, and `< 64 KiB` cave budget,
then updates payload size/SHA-256, symbol addresses, and all 7 AArch64 branch
patch words (`P1..P7`) deterministically from the freshly linked ELF.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "tools"))
import build_a2 as base

CFG_PATH = PROJECT / "config/c103-hotswap-hooks.json"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=PROJECT / "build/hotswap_sync")
    ap.add_argument("--wsl-distro", default="Ubuntu")
    ap.add_argument("--dry-run", action="store_true", help="Print updated values without writing JSON")
    args = ap.parse_args()

    cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    p_va = int(cfg["payload"]["va"], 16)
    cave_lo = int(cfg["payload"]["cave"][0], 16)
    cave_hi = int(cfg["payload"]["cave"][1], 16)

    outdir = args.out.resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    wdir = base.to_wsl(outdir)
    src = base.to_wsl(PROJECT / "src/hotswap")
    flags = "-ffixed-x18 -fno-pic -fno-pie -fno-stack-protector -ffreestanding -fno-builtin -O2"
    commands = [
        f"aarch64-linux-gnu-gcc-14 {flags} -c {shlex.quote(src + '/hotswap_core.c')} -o {shlex.quote(wdir + '/hotswap_core.o')}",
        f"aarch64-linux-gnu-gcc-14 {flags} -c {shlex.quote(src + '/hotswap_hooks.S')} -o {shlex.quote(wdir + '/hotswap_hooks.o')}",
        f"aarch64-linux-gnu-gcc-14 -nostdlib -no-pie -Wl,-T,{shlex.quote(src + '/hotswap.ld')} -Wl,--defsym,HOTSWAP_BASE={p_va:#x} -Wl,--build-id=none {shlex.quote(wdir + '/hotswap_core.o')} {shlex.quote(wdir + '/hotswap_hooks.o')} -o {shlex.quote(wdir + '/bird744_hotswap.elf')}",
        f"aarch64-linux-gnu-objcopy -O binary {shlex.quote(wdir + '/bird744_hotswap.elf')} {shlex.quote(wdir + '/bird744_hotswap.bin')}",
        f"aarch64-linux-gnu-nm -n {shlex.quote(wdir + '/bird744_hotswap.elf')} > {shlex.quote(wdir + '/hotswap-symbols.txt')}",
        f"aarch64-linux-gnu-readelf -W -S -r {shlex.quote(wdir + '/bird744_hotswap.elf')} > {shlex.quote(wdir + '/hotswap-sections.txt')}",
        f"aarch64-linux-gnu-objdump -d {shlex.quote(wdir + '/bird744_hotswap.elf')} > {shlex.quote(wdir + '/bird744_hotswap.disasm')}",
    ]
    base.run_wsl(" && ".join(commands), PROJECT, args.wsl_distro, outdir / "hotswap-sync.log")

    elf_txt = (outdir / "hotswap-sections.txt").read_text(encoding="utf-8")
    sections = base.parse_sections(elf_txt)
    for sec in (".data", ".bss", ".got"):
        assert sections.get(sec, 0) == 0, f"nonzero {sec} in bird744_hotswap.elf"
    assert "There are no relocations in this file" in elf_txt, "unexpected relocations in bird744_hotswap.elf"

    payload = (outdir / "bird744_hotswap.bin").read_bytes()
    elf_bytes = (outdir / "bird744_hotswap.elf").read_bytes()
    assert p_va >= cave_lo and p_va + len(payload) <= cave_hi, f"payload {len(payload)} B exceeds cave"

    symbols = base.parse_symbols((outdir / "hotswap-symbols.txt").read_text(encoding="utf-8"))

    cfg["payload"]["size"] = len(payload)
    cfg["payload"]["sha256"] = hashlib.sha256(payload).hexdigest()
    cfg["payload"]["elf_sha256"] = hashlib.sha256(elf_bytes).hexdigest()

    for key in list(cfg["entry_points"].keys()):
        assert key in symbols, f"missing entry_point symbol: {key}"
        cfg["entry_points"][key] = f"0x{symbols[key]:08x}"

    for key in list(cfg["entry_symbols"].keys()):
        if key in symbols:
            cfg["entry_symbols"][key] = f"0x{symbols[key]:08x}"

    for p in cfg["patches"]:
        va = int(p["va"], 16)
        target = p["target"]
        assert target in symbols, f"missing patch target symbol: {target}"
        link = p["kind"] == "bl"
        new_word = base.encode_branch(va, symbols[target], link)
        p["new_word"] = f"0x{new_word:08x}"

    cfg["zero_overlap"]["payload_range"] = [f"0x{p_va:08x}", f"0x{p_va + len(payload):08x}"]
    cfg["build_gates"]["data_bss_got_zero"] = True
    cfg["build_gates"]["relocations"] = 0
    cfg["build_gates"]["payload_fits_64k"] = len(payload) <= 65536
    cfg["build_gates"]["sections"] = {
        ".text": sections.get(".text", 0),
        ".rodata": sections.get(".rodata", 0),
    }

    summary = {
        "payload_size": cfg["payload"]["size"],
        "payload_sha256": cfg["payload"]["sha256"],
        "elf_sha256": cfg["payload"]["elf_sha256"],
        "sections": cfg["build_gates"]["sections"],
        "entry_points": cfg["entry_points"],
        "patches": {p["name"]: p["new_word"] for p in cfg["patches"]},
    }
    if not args.dry_run:
        CFG_PATH.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
        summary["written"] = str(CFG_PATH)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
