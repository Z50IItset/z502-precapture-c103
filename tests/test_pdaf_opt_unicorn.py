#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline Unicorn ARM64 verification for EXPEED 7 PDAF Full-Width Optimization & EXIF Decoder."""
from __future__ import annotations

import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_PROT_ALL
from unicorn import arm64_const as A

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "tools"))
import build_battery_v18 as v18
import build_pdaf_opt as pdaf


def verify_pdaf_unicorn(cand: bytes, base_va: int) -> int:
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    code_va = 0x40E0B000
    code_sz = 0x3000
    uc.mem_map(code_va, code_sz, UC_PROT_ALL)
    uc.mem_write(code_va, cand[code_va - base_va : code_va - base_va + code_sz])
    sp_base = 0x60000000
    uc.mem_map(sp_base, 0x10000, UC_PROT_ALL)

    passed = 0

    def run_snippet(start_va: int, stops: set[int], regs: dict[int, int], max_ins: int = 16) -> int:
        uc.reg_write(A.UC_ARM64_REG_SP, sp_base + 0x8000)
        for r, v in regs.items():
            uc.reg_write(r, v)
        pc = start_va
        for _ in range(max_ins):
            if pc in stops:
                return pc
            uc.emu_start(pc, pc + 4, count=1)
            pc = uc.reg_read(A.UC_ARM64_REG_PC)
        return pc

    for span in (2, 3, 4, 5, 6, 10):
        pc = run_snippet(0x40E0C598, {0x40E0C5A4, 0x40E0C77C, 0x40E0C830},
                         {A.UC_ARM64_REG_X29: span, A.UC_ARM64_REG_X1: 0})
        exp = 0x40E0C5A4 if span <= 2 else 0x40E0C77C
        assert pc == exp, f"col_span_A({span}): got {hex(pc)} != {hex(exp)}"
        passed += 1

    for span in (2, 3, 4, 5, 6):
        pc = run_snippet(0x40E0C760, {0x40E0C5A4, 0x40E0C77C, 0x40E0C830}, {A.UC_ARM64_REG_X11: span})
        exp = 0x40E0C5A4 if span <= 2 else 0x40E0C77C
        assert pc == exp, f"col_span_B({span}): got {hex(pc)} != {hex(exp)}"
        passed += 1

    for h in (95, 96, 120):
        pc = run_snippet(0x40E0B178, {0x40E0B180, 0x40E0B1CC}, {A.UC_ARM64_REG_X8: h})
        exp = 0x40E0B1CC if h < 0x60 else 0x40E0B180
        assert pc == exp, f"eye1_height({h}): got {hex(pc)} != {hex(exp)}"
        passed += 1

    for h in (95, 96, 120):
        pc = run_snippet(0x40E0B1EC, {0x40E0B1F4, 0x40E0B240}, {A.UC_ARM64_REG_X8: h})
        exp = 0x40E0B240 if h < 0x60 else 0x40E0B1F4
        assert pc == exp, f"eye2_height({h}): got {hex(pc)} != {hex(exp)}"
        passed += 1

    for diff in (0x15E00, 0x2BBFF, 0x2BC00):
        pc = run_snippet(0x40E0B520, {0x40E0B538, 0x40E0B784},
                         {A.UC_ARM64_REG_X10: 100000 + diff, A.UC_ARM64_REG_X2: 100000})
        exp = 0x40E0B784 if diff >= 0x2BC00 else 0x40E0B538
        assert pc == exp, f"eye_vs_head({hex(diff)}): got {hex(pc)} != {hex(exp)}"
        passed += 1

    return passed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--eg", type=Path, default=None)
    args = ap.parse_args()

    cfg = json.loads(pdaf.DEFAULT_PDAF_MAP.read_text(encoding="utf-8"))
    base_va = int(cfg["firmware"]["base"], 16)
    stock_eg = v18.resolve_eg(args.eg).read_bytes()
    img = bytearray(stock_eg)
    applied = pdaf.apply_pdaf_patches(img, stock_eg, cfg)
    assert len(applied) == 7

    n_pass = verify_pdaf_unicorn(bytes(img), base_va)
    print(f"PDAF Unicorn gates: {n_pass}/20 PASS")

    dec = PROJECT / "tools" / "decode_v37_exif_bb.py"
    if dec.is_file():
        r = subprocess.run([sys.executable, str(dec), "--self-test"], check=True, capture_output=True, text=True)
        print("EXIF decoder self-test:", r.stdout.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
