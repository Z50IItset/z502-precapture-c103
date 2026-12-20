#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline build & invariant verification for the C1.03 AF + Pre-Capture V1.1 + Battery v18 combo."""
from __future__ import annotations

import hashlib
import json
import os
import struct
import sys
import unittest
import zlib
from pathlib import Path
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "tools"))
import build_af_combo as bac
import build_battery_v18 as v18

MAP_PATH = PROJECT / "config/c103-af-singlepoint-dyn-map.json"
BASE_VA = 0x40160000


def replay_zplugin(stock_eg: bytes, zp_path: Path) -> tuple[bytes, dict]:
    zp = zp_path.read_bytes()
    magic, ver, hbytes, rbytes, _, cnt, reg, fw, _, _, _, rlen, tbl, dat, fbytes = struct.unpack_from(
        "<8s4H4I32s32s4Q", zp, 0
    )
    assert magic == b"ZPLUGIN\x00" and ver == 6 and hbytes == 256 and rbytes == 32
    assert reg == 1 and fw == 0x00010003 and rlen == len(stock_eg) and fbytes == len(zp)
    assert hashlib.sha256(zp[tbl:]).digest() == zp[224:256]
    assert hashlib.sha256(stock_eg).digest() == zp[160:192]

    eg = bytearray(stock_eg)
    for idx in range(cnt):
        r_reg, r_len, r_off, r_data, r_ocrc, r_rcrc = struct.unpack_from("<IIQQII", zp, tbl + idx * 32)
        assert r_reg == reg and r_len >= 1
        assert (zlib.crc32(memoryview(stock_eg)[r_off : r_off + r_len]) & 0xFFFFFFFF) == r_ocrc
        lit = memoryview(zp)[r_data : r_data + r_len]
        assert (zlib.crc32(lit) & 0xFFFFFFFF) == r_rcrc
        eg[r_off : r_off + r_len] = lit
    assert hashlib.sha256(eg).digest() == zp[192:224]
    return bytes(eg), {"records": cnt, "expected_sha256": zp[192:224].hex()}


class TestAfComboBuilder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock_eg = v18.resolve_eg(None).read_bytes()
        cls.af_map = json.loads(MAP_PATH.read_text(encoding="utf-8"))
        assert hashlib.sha256(cls.stock_eg).hexdigest() == cls.af_map["firmware"]["sha256"]

    def _assert_af_invariants(self, patched: bytes):
        self.assertEqual(patched[:0x40000], self.stock_eg[:0x40000])
        for name in ("v18_battery_hud", "v11_precapture", "single_point_arena", "dynamic_af_stub"):
            r = self.af_map["memory_layout"][name]
            s = int(r["start"], 16) - BASE_VA
            e = int(r["end"], 16) - BASE_VA
            self.assertEqual(self.stock_eg[s:e], b"\x00" * (e - s), f"Stock cave not zero for {name}")
            self.assertNotEqual(patched[s:e], b"\x00" * (e - s), f"Empty cave in patched {name}")

        md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
        s1_slice = patched[0x401E4114 - BASE_VA : 0x401E4130 - BASE_VA]
        mnemonics = [f"{ins.mnemonic} {ins.op_str}" for ins in md.disasm(s1_slice, 0x401E4114)]
        self.assertEqual(
            mnemonics,
            [
                "ldr w10, [x9, #0x60]",
                "sub w11, w10, #1",
                "cmp w11, #1",
                "b.ls #0x401e412c",
                "cmp w10, #0xc",
                "b.ne #0x401e4378",
                "mov w10, #0x11",
            ],
        )

    def test_code_only_build_and_replay(self):
        try:
            arena_path = bac.resolve_z8_arena(None, self.af_map)
        except SystemExit:
            self.skipTest("External arena_v35.bin not present locally")
        outdir = PROJECT / "build/test_verify_code"
        outdir.mkdir(parents=True, exist_ok=True)
        eg = bac.build_v11_v18_base(self.stock_eg, outdir / "v11_v18_base", "Ubuntu")
        base_va = BASE_VA
        arena_bytes, _ = bac.build_relocated_arena(self.af_map, arena_path)
        arena_off = int(self.af_map["memory_layout"]["single_point_arena"]["start"], 16) - base_va
        eg[arena_off : arena_off + len(arena_bytes)] = arena_bytes
        for p in self.af_map["single_point_patches"]:
            va, new_w = int(p["va"], 16), int(p["new"], 16)
            struct.pack_into("<I", eg, va - base_va, new_w)
        dyn_dir = outdir / "dynappend"
        dyn_dir.mkdir(parents=True, exist_ok=True)
        dyn_bytes = bac.compile_dynappend(dyn_dir, self.af_map, "Ubuntu")
        dyn_off = int(self.af_map["dynamic_af"]["stub_va"], 16) - base_va
        eg[dyn_off : dyn_off + len(dyn_bytes)] = dyn_bytes
        for p in self.af_map["dynamic_af"]["patches"]:
            va, new_w = int(p["va"], 16), int(p["new"], 16)
            struct.pack_into("<I", eg, va - base_va, new_w)

        zp_bytes, _ = bac.build_zplugin_v6(self.stock_eg, bytes(eg), coalesce_gap=0)
        zp_path = outdir / "code_only.zplugin"
        zp_path.write_bytes(zp_bytes)
        patched, info = replay_zplugin(self.stock_eg, zp_path)
        self._assert_af_invariants(patched)
        self.assertEqual(info["expected_sha256"], "14e4d46f51f9902594fd94b884560d925b2b33527acac656de323138f73a451f")

    def test_v4_5in1_build_if_models_present(self):
        try:
            arena_path = bac.resolve_z8_arena(None, self.af_map)
            e7_dir = bac.resolve_e7_models(None)
        except SystemExit:
            self.skipTest("External arena_v35.bin or expeed7-models not present locally")
        outdir = PROJECT / "build/test_verify_v4"
        outdir.mkdir(parents=True, exist_ok=True)
        eg = bac.build_v11_v18_base(self.stock_eg, outdir / "v11_v18_base", "Ubuntu")
        base_va = BASE_VA
        arena_bytes, _ = bac.build_relocated_arena(self.af_map, arena_path)
        arena_off = int(self.af_map["memory_layout"]["single_point_arena"]["start"], 16) - base_va
        eg[arena_off : arena_off + len(arena_bytes)] = arena_bytes
        for p in self.af_map["single_point_patches"]:
            struct.pack_into("<I", eg, int(p["va"], 16) - base_va, int(p["new"], 16))
        dyn_dir = outdir / "dynappend"
        dyn_dir.mkdir(parents=True, exist_ok=True)
        dyn_bytes = bac.compile_dynappend(dyn_dir, self.af_map, "Ubuntu")
        dyn_off = int(self.af_map["dynamic_af"]["stub_va"], 16) - base_va
        eg[dyn_off : dyn_off + len(dyn_bytes)] = dyn_bytes
        for p in self.af_map["dynamic_af"]["patches"]:
            struct.pack_into("<I", eg, int(p["va"], 16) - base_va, int(p["new"], 16))
        bac.apply_ipu_models(eg, self.stock_eg, self.af_map, e7_dir, "v4", "cal", {"740", "744", "754"})

        zp_bytes, _ = bac.build_zplugin_v6(self.stock_eg, bytes(eg), coalesce_gap=64)
        zp_path = outdir / "v4_5in1.zplugin"
        zp_path.write_bytes(zp_bytes)
        patched, info = replay_zplugin(self.stock_eg, zp_path)
        self._assert_af_invariants(patched)
        self.assertEqual(info["expected_sha256"], "2b5330cda7d8071ef37d662b08846bd97255ef552c7a6253655140af6c6c5338")
        for k, spec in self.af_map["neupro_models"].items():
            off = int(spec["offset"], 16)
            self.assertEqual(patched[off : off + spec["size"]], self.stock_eg[off : off + spec["size"]], k)
        for k in ("700", "750"):
            spec = self.af_map["ipu_models"][k]
            off = int(spec["offset"], 16)
            self.assertEqual(patched[off : off + spec["total"]], self.stock_eg[off : off + spec["total"]], k)

    def test_v32_6in1_hotswap_build_if_models_present(self):
        try:
            arena_path = bac.resolve_z8_arena(None, self.af_map)
            e7_dir = bac.resolve_e7_models(None)
        except SystemExit:
            self.skipTest("External arena_v35.bin or expeed7-models not present locally")
        outdir = PROJECT / "build/test_verify_v32"
        outdir.mkdir(parents=True, exist_ok=True)
        eg = bac.build_v11_v18_base(self.stock_eg, outdir / "v11_v19_base", "Ubuntu", batt_version="v19")
        base_va = BASE_VA
        arena_bytes, _ = bac.build_relocated_arena(self.af_map, arena_path)
        arena_off = int(self.af_map["memory_layout"]["single_point_arena"]["start"], 16) - base_va
        eg[arena_off : arena_off + len(arena_bytes)] = arena_bytes
        for p in self.af_map["single_point_patches"]:
            struct.pack_into("<I", eg, int(p["va"], 16) - base_va, int(p["new"], 16))
        dyn_dir = outdir / "dynappend"
        dyn_dir.mkdir(parents=True, exist_ok=True)
        dyn_bytes = bac.compile_dynappend(dyn_dir, self.af_map, "Ubuntu")
        dyn_off = int(self.af_map["dynamic_af"]["stub_va"], 16) - base_va
        eg[dyn_off : dyn_off + len(dyn_bytes)] = dyn_bytes
        for p in self.af_map["dynamic_af"]["patches"]:
            struct.pack_into("<I", eg, int(p["va"], 16) - base_va, int(p["new"], 16))
        bac.apply_ipu_models(eg, self.stock_eg, self.af_map, e7_dir, "v4", "cal", {"740", "744", "754"})

        hs_cfg = json.loads((PROJECT / "config/c103-hotswap-hooks.json").read_text(encoding="utf-8"))
        hs_dir = outdir / "hotswap"
        hs_dir.mkdir(parents=True, exist_ok=True)
        hs_bytes = bac.compile_hotswap(hs_dir, hs_cfg, "Ubuntu")
        hs_off = int(hs_cfg["payload"]["va"], 16) - base_va
        self.assertEqual(eg[hs_off : hs_off + len(hs_bytes)], b"\x00" * len(hs_bytes))
        eg[hs_off : hs_off + len(hs_bytes)] = hs_bytes
        for p in hs_cfg["patches"]:
            va = int(p["va"], 16)
            exp_pre = int(p.get("v18_stage_old_word", p["old_word"]), 16)
            self.assertEqual(struct.unpack_from("<I", eg, va - base_va)[0], exp_pre, p["name"])
            struct.pack_into("<I", eg, va - base_va, int(p["new_word"], 16))

        zp_bytes, _ = bac.build_zplugin_v6(self.stock_eg, bytes(eg), coalesce_gap=64)
        zp_path = outdir / "v32_6in1.zplugin"
        zp_path.write_bytes(zp_bytes)
        patched, info = replay_zplugin(self.stock_eg, zp_path)
        self._assert_af_invariants(patched)
        self.assertEqual(info["expected_sha256"], "a1070df9e7db6118b8b46bf8f5f1295095f6719ae347fc11fec99659a69bbb73")
        self.assertEqual(hashlib.sha256(zp_bytes).hexdigest(), "57a914962306b772ecd75cbf032d1abdb93a8be8e0906b03d39e54019d9aea28")


if __name__ == "__main__":
    unittest.main(verbosity=2)
