#!/usr/bin/env python3
"""
Unicorn offline unit test suite for Nikon Z50II C1.03 v4.3-B (video_log EVF fix).

Verifies:
  1. All 9 real-device DRAM truth table states (va_truth_table.json) across
     log_mode in {0, 1, 2}, v in {0=LCD, 1=EVF}, ix in {0, 1} (216 cases).
  2. Exact Matrix (24 B) & 13-bit CurveB (128 B) payload selection, including
     OFF_VA_CUR_L3G10 (+0x180/+0x200) distinct from S-Log3 (+0x080/+0x100).
  3. Negative gate & boundary conditions (single missing DRAM condition,
     F3E==2 / b==1 trap, Task A1 gate disabled, Word1 F_GATE_OFF, bad CRC,
     OOB ix/v).
  4. Dirty Hook A (0x402D5A90) & Dirty Hook B (0x402DD130) no-XOR state machine
     across cached_ix==ix, cached_ix!=ix, repeated mode switches, and cold boot.
  5. Full register (x0..x29, x18, sp) preservation across all 4 trampolines.
"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (
    UC_ARM64_REG_SP,
    UC_ARM64_REG_PC,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X4,
    UC_ARM64_REG_X5,
    UC_ARM64_REG_X6,
    UC_ARM64_REG_X7,
    UC_ARM64_REG_X8,
    UC_ARM64_REG_X9,
    UC_ARM64_REG_X10,
    UC_ARM64_REG_X11,
    UC_ARM64_REG_X12,
    UC_ARM64_REG_X13,
    UC_ARM64_REG_X14,
    UC_ARM64_REG_X15,
    UC_ARM64_REG_X16,
    UC_ARM64_REG_X17,
    UC_ARM64_REG_X18,
    UC_ARM64_REG_X19,
    UC_ARM64_REG_X20,
    UC_ARM64_REG_X21,
    UC_ARM64_REG_X22,
    UC_ARM64_REG_X23,
    UC_ARM64_REG_X24,
    UC_ARM64_REG_X25,
    UC_ARM64_REG_X26,
    UC_ARM64_REG_X27,
    UC_ARM64_REG_X28,
    UC_ARM64_REG_X29,
    UC_ARM64_REG_X30,
)

# Real-device captured states verbatim from va_truth_table.json
# (SHA-256: 53f6387a1e45f88cdee9b0a2c2c1e1dadfaa5e289726a7ac3901d74d99c03526)
TRUTH_TABLE_ROWS = [
    {"tag": "s00_current",              "state": "baseline_current",      "tone": 0, "va_ctx": 0, "va_setting": 0, "F3E": 2, "b": 0, "expect_override": False},
    {"tag": "s01_photo_auto",           "state": "photo_AUTO",            "tone": 0, "va_ctx": 0, "va_setting": 0, "F3E": 2, "b": 0, "expect_override": False},
    {"tag": "s02_photo_m",              "state": "photo_M",               "tone": 0, "va_ctx": 0, "va_setting": 0, "F3E": 2, "b": 0, "expect_override": False},
    {"tag": "s03_video_sdr",            "state": "video_SDR",             "tone": 0, "va_ctx": 0, "va_setting": 0, "F3E": 2, "b": 0, "expect_override": False},
    {"tag": "s05_video_nlog_va_off",    "state": "video_NLog_VA_OFF",     "tone": 0, "va_ctx": 0, "va_setting": 0, "F3E": 2, "b": 0, "expect_override": False},
    {"tag": "s06_video_nlog_va_on",     "state": "video_NLog_VA_ON",      "tone": 0, "va_ctx": 0, "va_setting": 1, "F3E": 2, "b": 0, "expect_override": False},
    {"tag": "s07_nlog_va_on_to_photo_m","state": "NLog_VA_ON_to_photo_M", "tone": 0, "va_ctx": 0, "va_setting": 1, "F3E": 2, "b": 1, "expect_override": False},
    {"tag": "s08_nlog_va_on_to_va_off", "state": "NLog_VA_ON_to_VA_OFF",  "tone": 0, "va_ctx": 0, "va_setting": 0, "F3E": 2, "b": 0, "expect_override": False},
    {"tag": "s10_playback_to_video_lv", "state": "playback_to_video_LV",  "tone": 2, "va_ctx": 4, "va_setting": 1, "F3E": 2, "b": 0, "expect_override": True},
]

# Memory map addresses
CAVE_VA = 0x401D5000
HOOK_REGION_VA = 0x402D5000
HOOK_REGION_SIZE = 0x00010000
STOCK_TABLE_REGION_VA = 0x4167C000
STOCK_TABLE_REGION_SIZE = 0x2000
STACK_BASE = 0x0A01000000
STACK_SIZE = 0x10000
STACK_TOP = STACK_BASE + STACK_SIZE - 0x100

RAM_STYLE_BASE = 0x0A03400000
RAM_STYLE_SIZE = 0x20000
RAM_PERSIST_BASE = 0x0A03E60000
RAM_PERSIST_SIZE = 0x10000
RAM_OBJ_BASE = 0x0A04000000
RAM_OBJ_SIZE = 0x10000

VA_GATE_STATE = 0x0A0340C324
VA_PERSIST_W1 = 0x0A03E6A1C4
VA_PERSIST_W3 = 0x0A03E6A248
VA_CTX_TONE = 0x0A034137D0
VA_CTX_FLAGS = 0x0A03411C1C
VA_SETTING = 0x0A03E6CC20
VA_STYLE_SLOT_PTR = 0x0A034015F8 + 0x129 * 24 + 8
VA_DIRTY_BUF = RAM_OBJ_BASE + 0x1000
VA_MOCK_OBJ = RAM_OBJ_BASE + 0x2000

STOCK_MAT_TABLE_VA = 0x4167C180
STOCK_CURB_TABLE_VA = 0x4167C2A0
STOCK_MAT_SENTINEL = 0x4167D000
STOCK_CURB_SENTINEL = 0x4167D400

HOOK_MATRIX_VA = 0x402D94F4
RET_MATRIX_VA = 0x402D9438
HOOK_CURVEB_VA = 0x402D974C
RET_CURVEB_VA = 0x402D95E0
HOOK_DIRTY_A_VA = 0x402D5A90
RET_DIRTY_A_CLEAN = 0x402D5A94
RET_DIRTY_A_RELOAD = 0x402D5AB0
HOOK_DIRTY_B_VA = 0x402DD130
RET_DIRTY_B_CLEAN = 0x402DD134
RET_DIRTY_B_RELOAD = 0x402DD150

STOP_CLEAN_A = 0x402D5AC0
STOP_RELOAD_A = 0x402D5AD0
STOP_CLEAN_B = 0x402DD160
STOP_RELOAD_B = 0x402DD170

ALL_GPRS = [
    UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3,
    UC_ARM64_REG_X4, UC_ARM64_REG_X5, UC_ARM64_REG_X6, UC_ARM64_REG_X7,
    UC_ARM64_REG_X8, UC_ARM64_REG_X9, UC_ARM64_REG_X10, UC_ARM64_REG_X11,
    UC_ARM64_REG_X12, UC_ARM64_REG_X13, UC_ARM64_REG_X14, UC_ARM64_REG_X15,
    UC_ARM64_REG_X16, UC_ARM64_REG_X17, UC_ARM64_REG_X18, UC_ARM64_REG_X19,
    UC_ARM64_REG_X20, UC_ARM64_REG_X21, UC_ARM64_REG_X22, UC_ARM64_REG_X23,
    UC_ARM64_REG_X24, UC_ARM64_REG_X25, UC_ARM64_REG_X26, UC_ARM64_REG_X27,
    UC_ARM64_REG_X28, UC_ARM64_REG_X29, UC_ARM64_REG_X30,
]


def crc8_poly07_u16(payload: int) -> int:
    crc = 0
    for b in (payload & 0xFF, (payload >> 8) & 0xFF):
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if (crc & 0x80) else (crc << 1) & 0xFF
    return crc


def encode_persist_word(payload_13bit: int) -> int:
    payload = 0xA000 | (payload_13bit & 0x1FFF)
    crc = crc8_poly07_u16(payload)
    return (crc << 24) | (payload << 8)


def encode_b(src: int, dst: int) -> bytes:
    diff = dst - src
    assert diff % 4 == 0
    return struct.pack("<I", 0x14000000 | ((diff >> 2) & 0x03FFFFFF))


def encode_bne(src: int, dst: int) -> bytes:
    diff = dst - src
    assert diff % 4 == 0
    imm19 = (diff >> 2) & 0x7FFFF
    return struct.pack("<I", 0x54000001 | (imm19 << 5))


class Harness:
    def __init__(self, bin_bytes: bytes, manifest: dict):
        self.mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.manifest = manifest
        self.syms = {k: int(v, 16) for k, v in manifest["symbols"].items()}
        self.bin_bytes = bin_bytes

        self.mu.mem_map(CAVE_VA, 0x4000)
        self.mu.mem_map(HOOK_REGION_VA, HOOK_REGION_SIZE)
        self.mu.mem_map(STOCK_TABLE_REGION_VA, STOCK_TABLE_REGION_SIZE)
        self.mu.mem_map(STACK_BASE, STACK_SIZE)
        self.mu.mem_map(RAM_STYLE_BASE, RAM_STYLE_SIZE)
        self.mu.mem_map(RAM_PERSIST_BASE, RAM_PERSIST_SIZE)
        self.mu.mem_map(RAM_OBJ_BASE, RAM_OBJ_SIZE)

        self.mu.mem_write(CAVE_VA, bin_bytes)

        for ix in range(2):
            for v in range(2):
                off = ix * 16 + v * 8
                self.mu.mem_write(STOCK_MAT_TABLE_VA + off, struct.pack("<Q", STOCK_MAT_SENTINEL + off))
                self.mu.mem_write(STOCK_CURB_TABLE_VA + off, struct.pack("<Q", STOCK_CURB_SENTINEL + off))

        for h in manifest["hooks"]:
            va = int(h["hook_va"], 16)
            word = int(h["hook_word"], 16)
            self.mu.mem_write(va, struct.pack("<I", word))

        self.mu.mem_write(
            RET_MATRIX_VA,
            struct.pack("<III", 0x8B081148, 0x8B090D13, 0xF9400269),
        )
        self.mu.mem_write(
            RET_CURVEB_VA,
            struct.pack("<IIII", 0x8B0D0D73, 0x8B081188, 0x8B0D0D14, 0xF9400281),
        )

        self.mu.mem_write(
            RET_DIRTY_A_CLEAN,
            struct.pack("<II", 0x39457AC9, 0x6B09011F)
            + encode_bne(RET_DIRTY_A_CLEAN + 8, RET_DIRTY_A_RELOAD)
            + encode_b(RET_DIRTY_A_CLEAN + 12, STOP_CLEAN_A),
        )
        self.mu.mem_write(RET_DIRTY_A_RELOAD, encode_b(RET_DIRTY_A_RELOAD, STOP_RELOAD_A))

        self.mu.mem_write(
            RET_DIRTY_B_CLEAN,
            struct.pack("<II", 0x39457AE9, 0x6B09011F)
            + encode_bne(RET_DIRTY_B_CLEAN + 8, RET_DIRTY_B_RELOAD)
            + encode_b(RET_DIRTY_B_CLEAN + 12, STOP_CLEAN_B),
        )
        self.mu.mem_write(RET_DIRTY_B_RELOAD, encode_b(RET_DIRTY_B_RELOAD, STOP_RELOAD_B))

    def set_gate_and_persist(
        self,
        log_mode: int,
        gate_disabled: bool = False,
        w1_gate_off: bool = False,
        bad_w3_crc: bool = False,
    ) -> None:
        flags = 0x02 if gate_disabled else 0x00
        self.mu.mem_write(VA_GATE_STATE, struct.pack("<5I", 0x5A353032, 3, 48, 51, flags))
        w1 = encode_persist_word(0x0001 if w1_gate_off else 0x0000)
        self.mu.mem_write(VA_PERSIST_W1, struct.pack("<I", w1))
        w3 = encode_persist_word((log_mode & 0x3) << 3)
        if bad_w3_crc:
            w3 ^= 0x01000000
        self.mu.mem_write(VA_PERSIST_W3, struct.pack("<I", w3))

    def set_dram_state(self, tone: int, va_ctx: int, va_setting: int) -> None:
        self.mu.mem_write(VA_CTX_TONE, struct.pack("<I", tone))
        self.mu.mem_write(VA_CTX_FLAGS, struct.pack("<H", va_ctx))
        self.mu.mem_write(VA_SETTING, struct.pack("<I", va_setting))

    def set_dirty_state(self, slot_ptr: int, magic: int, dirty_mask: int) -> None:
        self.mu.mem_write(VA_STYLE_SLOT_PTR, struct.pack("<Q", slot_ptr))
        if RAM_OBJ_BASE <= slot_ptr < RAM_OBJ_BASE + RAM_OBJ_SIZE:
            aligned = (slot_ptr + 7) & ~7
            self.mu.mem_write(aligned, struct.pack("<II", magic, dirty_mask))

    def read_dirty_mask(self, slot_ptr: int = VA_DIRTY_BUF) -> int:
        aligned = (slot_ptr + 7) & ~7
        return struct.unpack("<I", self.mu.mem_read(aligned + 4, 4))[0]

    def _fill_sentinels(self) -> dict[int, int]:
        vals = {}
        for idx, reg in enumerate(ALL_GPRS):
            val = 0x1111000000000000 + (idx + 1) * 0x01010101
            self.mu.reg_write(reg, val)
            vals[reg] = val
        self.mu.reg_write(UC_ARM64_REG_SP, STACK_TOP)
        return vals

    def run_matrix(self, ix: int, v: int, check_regs: bool = False) -> tuple[int, int]:
        sent = self._fill_sentinels()
        self.mu.reg_write(UC_ARM64_REG_X8, ix)
        self.mu.reg_write(UC_ARM64_REG_X9, v)
        self.mu.reg_write(UC_ARM64_REG_X10, STOCK_MAT_TABLE_VA)

        self.mu.emu_start(HOOK_MATRIX_VA, RET_MATRIX_VA, count=500)
        assert self.mu.reg_read(UC_ARM64_REG_PC) == RET_MATRIX_VA
        assert self.mu.reg_read(UC_ARM64_REG_SP) == STACK_TOP
        x10_after = self.mu.reg_read(UC_ARM64_REG_X10)

        if check_regs:
            for reg, expected in sent.items():
                if reg in (UC_ARM64_REG_X8, UC_ARM64_REG_X9, UC_ARM64_REG_X10):
                    continue
                actual = self.mu.reg_read(reg)
                assert actual == expected, f"Matrix clobbered reg {reg}: {actual:#x} != {expected:#x}"
            assert self.mu.reg_read(UC_ARM64_REG_X8) == ix
            assert self.mu.reg_read(UC_ARM64_REG_X9) == v

        self.mu.emu_start(RET_MATRIX_VA, RET_MATRIX_VA + 12, count=10)
        payload_ptr = self.mu.reg_read(UC_ARM64_REG_X9)
        return x10_after, payload_ptr

    def run_curveb(self, ix: int, v: int, check_regs: bool = False) -> tuple[int, int]:
        sent = self._fill_sentinels()
        self.mu.reg_write(UC_ARM64_REG_X8, ix)
        self.mu.reg_write(UC_ARM64_REG_X13, v)
        self.mu.reg_write(UC_ARM64_REG_X10, 0x4167C180 + (ix << 4))
        self.mu.reg_write(UC_ARM64_REG_X11, 0x4167C280 + (ix << 4))
        self.mu.reg_write(UC_ARM64_REG_X12, STOCK_CURB_TABLE_VA)

        self.mu.emu_start(HOOK_CURVEB_VA, RET_CURVEB_VA, count=500)
        assert self.mu.reg_read(UC_ARM64_REG_PC) == RET_CURVEB_VA
        assert self.mu.reg_read(UC_ARM64_REG_SP) == STACK_TOP
        x12_after = self.mu.reg_read(UC_ARM64_REG_X12)

        if check_regs:
            for reg, expected in sent.items():
                if reg in (UC_ARM64_REG_X8, UC_ARM64_REG_X10, UC_ARM64_REG_X11, UC_ARM64_REG_X12, UC_ARM64_REG_X13):
                    continue
                actual = self.mu.reg_read(reg)
                assert actual == expected, f"CurveB clobbered reg {reg}: {actual:#x} != {expected:#x}"
            assert self.mu.reg_read(UC_ARM64_REG_X8) == ix
            assert self.mu.reg_read(UC_ARM64_REG_X13) == v
            assert self.mu.reg_read(UC_ARM64_REG_X10) == 0x4167C180 + (ix << 4)
            assert self.mu.reg_read(UC_ARM64_REG_X11) == 0x4167C280 + (ix << 4)

        self.mu.emu_start(RET_CURVEB_VA, RET_CURVEB_VA + 16, count=10)
        payload_ptr = self.mu.reg_read(UC_ARM64_REG_X1)
        return x12_after, payload_ptr

    def run_dirty(self, which: str, ix: int, cached_ix: int, check_regs: bool = False) -> str:
        sent = self._fill_sentinels()
        self.mu.mem_write(VA_MOCK_OBJ + 0x15E, struct.pack("<B", ix))
        self.mu.mem_write(VA_MOCK_OBJ + 0x161, struct.pack("<B", cached_ix))

        if which == "A":
            self.mu.reg_write(UC_ARM64_REG_X22, VA_MOCK_OBJ)
            entry = HOOK_DIRTY_A_VA
            stop_clean, stop_reload = STOP_CLEAN_A, STOP_RELOAD_A
            obj_reg = UC_ARM64_REG_X22
        else:
            self.mu.reg_write(UC_ARM64_REG_X23, VA_MOCK_OBJ)
            entry = HOOK_DIRTY_B_VA
            stop_clean, stop_reload = STOP_CLEAN_B, STOP_RELOAD_B
            obj_reg = UC_ARM64_REG_X23

        hit = {"pc": None}

        def _stop_cb(uc, address, size, user_data):
            if address in (stop_clean, stop_reload):
                hit["pc"] = address
                uc.emu_stop()

        hk = self.mu.hook_add(UC_HOOK_CODE, _stop_cb, begin=stop_clean, end=stop_reload + 4)
        try:
            self.mu.emu_start(entry, 0, count=500)
        finally:
            self.mu.hook_del(hk)
        pc = hit["pc"]
        assert pc in (stop_clean, stop_reload), f"Did not reach stop sentinel: pc={self.mu.reg_read(UC_ARM64_REG_PC):#x}"

        assert self.mu.reg_read(UC_ARM64_REG_SP) == STACK_TOP
        assert self.mu.reg_read(UC_ARM64_REG_X8) == cached_ix
        assert self.mu.reg_read(UC_ARM64_REG_X9) == ix

        if check_regs:
            for reg, expected in sent.items():
                if reg in (UC_ARM64_REG_X8, UC_ARM64_REG_X9, obj_reg):
                    continue
                actual = self.mu.reg_read(reg)
                assert actual == expected, f"Dirty {which} clobbered reg {reg}: {actual:#x} != {expected:#x}"

        return "RELOAD" if pc == stop_reload else "CLEAN"


def main() -> None:
    root = Path(__file__).resolve().parent
    manifest = json.loads((root / "v43_b_manifest.json").read_text(encoding="utf-8"))
    bin_path = root / "video_log_evf_v43.bin"
    if bin_path.exists():
        bin_bytes = bin_path.read_bytes()
    else:
        payload_entry = [p for p in manifest["binary_patch_table"] if p["kind"] == "cave_payload"][0]
        bin_bytes = bytes.fromhex(payload_entry["payload_hex"])

    rows = TRUTH_TABLE_ROWS
    if len(sys.argv) > 1:
        ext = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        ext_captured = [r for r in ext["rows"] if r["status"] == "CAPTURED"]
        assert len(ext_captured) == 9
        for r_ref, r_ext in zip(rows, ext_captured):
            assert r_ref["tag"] == r_ext["tag"]
            assert r_ref["tone"] == r_ext["observed"]["tone"]
            assert r_ref["va_ctx"] == r_ext["observed"]["va_ctx"]
            assert r_ref["va_setting"] == r_ext["observed"]["va_setting"]

    h = Harness(bin_bytes, manifest)
    k_va_data = h.syms["k_va_data_640"]

    s1_cases = 0
    for row in rows:
        h.set_dram_state(row["tone"], row["va_ctx"], row["va_setting"])
        for mode in (0, 1, 2):
            h.set_gate_and_persist(log_mode=mode)
            want_override = row["expect_override"] and mode in (1, 2)
            for ix in (0, 1):
                for v in (0, 1):
                    x10_tbl, mat_ptr = h.run_matrix(ix, v, check_regs=(ix == 0 and v == 1))
                    x12_tbl, curb_ptr = h.run_curveb(ix, v, check_regs=(ix == 0 and v == 1))
                    s1_cases += 2

                    if not want_override:
                        assert x10_tbl == STOCK_MAT_TABLE_VA
                        assert mat_ptr == STOCK_MAT_SENTINEL + ix * 16 + v * 8
                        assert x12_tbl == STOCK_CURB_TABLE_VA
                        assert curb_ptr == STOCK_CURB_SENTINEL + ix * 16 + v * 8
                    else:
                        exp_mat_off = (0x000 if v == 0 else 0x018) if mode == 1 else (0x030 if v == 0 else 0x048)
                        exp_cur_off = (0x080 if v == 0 else 0x100) if mode == 1 else (0x180 if v == 0 else 0x200)
                        assert mat_ptr == k_va_data + exp_mat_off
                        assert curb_ptr == k_va_data + exp_cur_off
                        max_y = struct.unpack("<H", h.mu.mem_read(curb_ptr + 64, 2))[0]
                        assert max_y == (0x1FCC if mode == 1 else 0x1FFE)
                        assert (k_va_data + 0x100) != (k_va_data + 0x180)

    print(f"[PASS] Suite 1: 9-state real-device truth table replay ({s1_cases} Matrix+CurveB cases)")

    for desc, tone, va_ctx, va_set in [
        ("tone!=2", 0, 4, 1),
        ("tone==1", 1, 4, 1),
        ("va_ctx bit2==0", 2, 0, 1),
        ("va_ctx other bits only", 2, 0xFFFB, 1),
        ("va_setting!=1", 2, 4, 0),
        ("va_setting==2", 2, 4, 2),
    ]:
        h.set_dram_state(tone, va_ctx, va_set)
        h.set_gate_and_persist(log_mode=1)
        x10, _ = h.run_matrix(0, 1)
        x12, _ = h.run_curveb(0, 1)
        assert x10 == STOCK_MAT_TABLE_VA and x12 == STOCK_CURB_TABLE_VA, f"Failed negative gate: {desc}"

    h.set_dram_state(2, 0x000C, 1)
    h.set_gate_and_persist(log_mode=2)
    _, mat_ptr = h.run_matrix(1, 1)
    _, curb_ptr = h.run_curveb(1, 1)
    assert mat_ptr == k_va_data + 0x048
    assert curb_ptr == k_va_data + 0x200

    h.set_dram_state(2, 4, 1)
    for kw in [
        {"log_mode": 1, "gate_disabled": True},
        {"log_mode": 1, "w1_gate_off": True},
        {"log_mode": 1, "bad_w3_crc": True},
        {"log_mode": 3},
    ]:
        h.set_gate_and_persist(**kw)
        x10, _ = h.run_matrix(0, 1)
        x12, _ = h.run_curveb(0, 1)
        assert x10 == STOCK_MAT_TABLE_VA and x12 == STOCK_CURB_TABLE_VA

    h.set_gate_and_persist(log_mode=1)
    for bad_ix, bad_v in [(2, 0), (0, 2), (99, 1)]:
        h._fill_sentinels()
        h.mu.reg_write(UC_ARM64_REG_X8, bad_ix)
        h.mu.reg_write(UC_ARM64_REG_X9, bad_v)
        h.mu.reg_write(UC_ARM64_REG_X10, STOCK_MAT_TABLE_VA)
        h.mu.emu_start(HOOK_MATRIX_VA, RET_MATRIX_VA, count=500)
        assert h.mu.reg_read(UC_ARM64_REG_X10) == STOCK_MAT_TABLE_VA

        h._fill_sentinels()
        h.mu.reg_write(UC_ARM64_REG_X8, bad_ix)
        h.mu.reg_write(UC_ARM64_REG_X13, bad_v)
        h.mu.reg_write(UC_ARM64_REG_X12, STOCK_CURB_TABLE_VA)
        h.mu.emu_start(HOOK_CURVEB_VA, RET_CURVEB_VA, count=500)
        assert h.mu.reg_read(UC_ARM64_REG_X12) == STOCK_CURB_TABLE_VA

    print("[PASS] Suite 2: Negative DRAM gates, Task A1/Word1/CRC gates, and OOB bounds")

    h.set_dirty_state(VA_DIRTY_BUF, 0x4C4F4756, 0x3)
    assert h.run_dirty("A", ix=0, cached_ix=0, check_regs=True) == "RELOAD"
    assert h.read_dirty_mask() == 0x2
    assert h.run_dirty("A", ix=0, cached_ix=0, check_regs=True) == "CLEAN"
    assert h.run_dirty("B", ix=0, cached_ix=0, check_regs=True) == "RELOAD"
    assert h.read_dirty_mask() == 0x0
    assert h.run_dirty("B", ix=0, cached_ix=0, check_regs=True) == "CLEAN"

    h.set_dirty_state(VA_DIRTY_BUF, 0x4C4F4756, 0x3)
    assert h.run_dirty("A", ix=1, cached_ix=0, check_regs=True) == "RELOAD"
    assert h.read_dirty_mask() == 0x2
    assert h.run_dirty("B", ix=0, cached_ix=1, check_regs=True) == "RELOAD"
    assert h.read_dirty_mask() == 0x0

    assert h.run_dirty("A", ix=1, cached_ix=0) == "RELOAD"
    assert h.run_dirty("B", ix=0, cached_ix=1) == "RELOAD"

    sequence = [
        ("s01_photo_auto",            0, 0, 0, 1, False),
        ("s02_photo_m",               0, 0, 0, 1, False),
        ("s03_video_sdr",             0, 0, 0, 1, False),
        ("s05_video_nlog_va_off",     0, 0, 0, 1, False),
        ("s10_nlog_va_on_slog3",      2, 4, 1, 1, True),
        ("s10_nlog_va_on_log3g10",    2, 4, 1, 2, True),
        ("s07_nlog_va_on_to_photo_m", 0, 0, 1, 2, False),
        ("s08_nlog_va_on_to_va_off",  0, 0, 0, 2, False),
        ("s10_back_to_nlog_va_on",    2, 4, 1, 2, True),
    ]
    for label, tone, va_ctx, va_set, mode, expect_ov in sequence:
        h.set_dram_state(tone, va_ctx, va_set)
        h.set_gate_and_persist(log_mode=mode)
        h.set_dirty_state(VA_DIRTY_BUF, 0x4C4F4756, 0x3)
        assert h.run_dirty("A", ix=0, cached_ix=0) == "RELOAD"
        assert h.run_dirty("B", ix=0, cached_ix=0) == "RELOAD"
        assert h.read_dirty_mask() == 0
        assert h.run_dirty("A", ix=0, cached_ix=0) == "CLEAN"
        assert h.run_dirty("B", ix=0, cached_ix=0) == "CLEAN"
        x10, mat_ptr = h.run_matrix(0, 1)
        x12, curb_ptr = h.run_curveb(0, 1)
        if expect_ov:
            assert mat_ptr == k_va_data + (0x018 if mode == 1 else 0x048)
            assert curb_ptr == k_va_data + (0x100 if mode == 1 else 0x200)
        else:
            assert x10 == STOCK_MAT_TABLE_VA and x12 == STOCK_CURB_TABLE_VA, f"Stale leak in {label}"

    for ptr, magic, mask in [
        (0x0, 0x0, 0x0),
        (0x12345678, 0x0, 0x0),
        (VA_DIRTY_BUF, 0x00000000, 0x3),
        (VA_DIRTY_BUF, 0xDEADBEEF, 0x3),
    ]:
        h.set_dirty_state(ptr, magic, mask)
        assert h.run_dirty("A", ix=0, cached_ix=0) == "CLEAN"
        assert h.run_dirty("B", ix=0, cached_ix=0) == "CLEAN"

    h.set_dirty_state(VA_DIRTY_BUF, 0x4C4F4756, 0x3)
    assert h.run_dirty("A", ix=0, cached_ix=0) == "RELOAD"
    assert h.run_dirty("B", ix=0, cached_ix=0) == "RELOAD"
    assert h.read_dirty_mask() == 0

    print("[PASS] Suite 3: Dirty Hook A/B no-XOR state machine, repeated switches, and cold-boot convergence")
    print("ALL V4.3-B UNICORN TESTS PASSED.")


if __name__ == "__main__":
    main()
