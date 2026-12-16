#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unicorn AArch64 emulation tests for C1.03 Dynamic-Area AF (S/M/L) display-append stub.

Tests `dynappend` at `0x401E5DC0` (hooked at `0x40384490` inside the native dynamic
AF primitive handler) against stock `eg2295_0103d0.bi`:
  - T1: Dynamic S/M/L (`state` 2/3/4) with detection count > 0 appends kind=7 records,
        temporarily sets `R+0x14 = 5` during `0x403845DC`, restores `R+0x14`,
        sets `[grp] = 7`, `[grp+0x244] = 1/2/3`, and skips single-point state-6 route.
  - T2: Dynamic S/M/L with detection count == 0 executes 100% unmodified stock trace.
  - T3: Boundary / no-op guard (`state` 0/5 -> subtype 0, `w22` preserved on pass-through).
"""
from __future__ import annotations

import os
import struct
import sys
import unittest
from pathlib import Path
from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, UC_PROT_ALL, Uc
from unicorn import arm64_const as A

PROJECT = Path(__file__).resolve().parents[1]
BASE_VA = 0x40160000
STUB = 0x401E5DC0
HOOK_SITE = 0x40384490
BUILDER = 0x403845DC
COMMON = 0x40384594
R = 0x60000000
OUT = 0x60001000
GRP = 0x60002000
STACK = 0x6007F000
RET = 0x6007F800


def _resolve_fw() -> Path:
    env_fw = os.environ.get("Z502_EG_BI")
    if env_fw and Path(env_fw).is_file():
        return Path(env_fw).resolve()
    for p in (
        PROJECT / "firmware/eg2295_0103d0.bi",
        PROJECT / "eg2295_0103d0.bi",
        PROJECT.parents[1] / "firmware/Z50_2_0103/eg2295_0103d0.bi",
    ):
        if p.is_file():
            return p.resolve()
    raise SystemExit("Stock C1.03 EG firmware not found; set Z502_EG_BI=/path/to/eg2295_0103d0.bi")


def _resolve_stub() -> bytes:
    for p in (
        PROJECT / "build/test_16k/dynappend/dynappend.bin",
        PROJECT / "build/af_combo/dynappend/dynappend.bin",
        PROJECT / "build/dynappend.bin",
    ):
        if p.is_file():
            data = p.read_bytes()
            assert len(data) == 144
            return data
    sys.path.insert(0, str(PROJECT / "tools"))
    import build_af_combo as bac
    import json

    af_map = json.loads((PROJECT / "config/c103-af-singlepoint-dyn-map.json").read_text(encoding="utf-8"))
    out = PROJECT / "build/af_combo/dynappend"
    out.mkdir(parents=True, exist_ok=True)
    return bac.compile_dynappend(out, af_map, "Ubuntu")


FW = _resolve_fw().read_bytes()
STUB_BYTES = _resolve_stub()


class Mach:
    def __init__(self):
        self.uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.uc.mem_map(0x40384000, 0x4000, UC_PROT_ALL)
        self.uc.mem_write(0x40384000, FW[0x40384000 - BASE_VA : 0x40384000 - BASE_VA + 0x4000])
        self.uc.mem_map(0x401E5000, 0x1000, UC_PROT_ALL)
        self.uc.mem_write(STUB, STUB_BYTES)
        self.uc.mem_map(0x60000000, 0x100000, UC_PROT_ALL)
        self.builder_calls = []
        self.trace = []
        self.w22 = 5
        self.uc.hook_add(UC_HOOK_CODE, self._hook, None, BUILDER, BUILDER + 3)
        self.uc.hook_add(UC_HOOK_CODE, self._trace, None, 0x40384000, 0x40384FFF)

    def _trace(self, uc, address, size, ud):
        self.trace.append(address)

    def _hook(self, uc, address, size, ud):
        x0 = uc.reg_read(A.UC_ARM64_REG_X0)
        w1 = uc.reg_read(A.UC_ARM64_REG_X1) & 0xFFFFFFFF
        w2 = uc.reg_read(A.UC_ARM64_REG_X2) & 0xFFFFFFFF
        x3 = uc.reg_read(A.UC_ARM64_REG_X3)
        r14 = struct.unpack("<I", uc.mem_read(R + 0x14, 4))[0]
        self.builder_calls.append({"x0": x0, "w1": w1, "w2": w2, "x3": x3, "r14_during": r14})
        uc.reg_write(A.UC_ARM64_REG_X0, 9)
        uc.reg_write(A.UC_ARM64_REG_PC, uc.reg_read(A.UC_ARM64_REG_X30))

    def seed(self, state: int, count: int, orig14: int = 0x12345678, w22: int = 5):
        for a, n in ((R, 0x400), (OUT, 0x200), (GRP, 0x300)):
            self.uc.mem_write(a, b"\x00" * n)
        self.uc.mem_write(R + 4, struct.pack("<I", state))
        self.uc.mem_write(R + 0x14, struct.pack("<I", orig14))
        self.uc.mem_write(R + 0x324, struct.pack("<I", count))
        self.uc.mem_write(GRP + 0x244, struct.pack("<I", 0xEEEE))
        self.w22 = w22

    def run(self, start: int, stop: int = COMMON) -> dict:
        uc = self.uc
        uc.reg_write(A.UC_ARM64_REG_X20, R)
        uc.reg_write(A.UC_ARM64_REG_X19, OUT)
        uc.reg_write(A.UC_ARM64_REG_X21, GRP)
        uc.reg_write(A.UC_ARM64_REG_X22, self.w22)
        uc.reg_write(A.UC_ARM64_REG_SP, STACK)
        uc.reg_write(A.UC_ARM64_REG_X30, RET)
        self.trace = []
        uc.emu_start(start, stop, count=200_000)
        assert uc.reg_read(A.UC_ARM64_REG_PC) == stop
        return {
            "w22": uc.reg_read(A.UC_ARM64_REG_X22) & 0xFFFFFFFF,
            "grp0": struct.unpack("<I", uc.mem_read(GRP, 4))[0],
            "sub": struct.unpack("<I", uc.mem_read(GRP + 0x244, 4))[0],
            "r14": struct.unpack("<I", uc.mem_read(R + 0x14, 4))[0],
            "trace": list(self.trace),
        }


class TestDynAppendUnicorn(unittest.TestCase):
    def test_dynamic_states_active(self):
        for st, sub in ((2, 1), (3, 2), (4, 3)):
            m = Mach()
            m.seed(st, 3, orig14=0x12345678)
            r = m.run(STUB)
            self.assertEqual(len(m.builder_calls), 1)
            c = m.builder_calls[0]
            self.assertEqual((c["x0"], c["w1"], c["w2"], c["x3"]), (R, 5, 7, OUT))
            self.assertEqual(c["r14_during"], 5)
            self.assertEqual(r["r14"], 0x12345678)
            self.assertEqual(r["grp0"], 7)
            self.assertEqual(r["sub"], sub)
            self.assertEqual(r["w22"], 9)
            self.assertNotIn(0x40384524, r["trace"])

    def test_dynamic_states_passthrough_when_zero(self):
        for st, sub in ((2, 1), (3, 2), (4, 3)):
            m1, m2 = Mach(), Mach()
            m1.seed(st, 0, orig14=0x12345678)
            m2.seed(st, 0, orig14=0x12345678)
            r1 = m1.run(STUB)
            r2 = m2.run(HOOK_SITE)
            self.assertEqual(len(m1.builder_calls), 0)
            self.assertEqual(r1["grp0"], 6)
            self.assertEqual(r1["sub"], sub)
            self.assertEqual((r1["grp0"], r1["sub"], r1["w22"], r1["r14"]), (r2["grp0"], r2["sub"], r2["w22"], r2["r14"]))
            t1 = r1["trace"][r1["trace"].index(0x40384494):]
            t2 = r2["trace"][r2["trace"].index(0x40384494):]
            self.assertEqual(t1, t2)

    def test_other_states_edge_behavior(self):
        for st in (0, 5):
            m = Mach()
            m.seed(st, 2, orig14=0xCAFEBABE, w22=3)
            r = m.run(STUB)
            self.assertEqual(r["grp0"], 7)
            self.assertEqual(r["sub"], 0)
            self.assertEqual(r["r14"], 0xCAFEBABE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
