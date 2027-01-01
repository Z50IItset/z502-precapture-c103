#!/usr/bin/env python3
"""Unicorn AArch64 offline verification suite for v4.3-C (B1-a)."""
import json
import struct
import sys
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X18,
    UC_ARM64_REG_X19,
    UC_ARM64_REG_X20,
    UC_ARM64_REG_X21,
    UC_ARM64_REG_X29,
    UC_ARM64_REG_X30,
)

HERE = Path(__file__).resolve().parent

CAVE_BASE = 0x401CF000
CAVE_SIZE = 0x1000
STUB_PAGE_UI = 0x403F5000
STUB_PAGE_APPC = 0x40D54000
STUB_PAGE_SAVE = 0x40FE1000
HOOK_PAGE_UI = 0x4038C000
HOOK_PAGE_APPC = 0x40D61000
STACK_BASE = 0x0A00100000
STACK_SIZE = 0x10000
WORD4_PAGE = 0x0A03E6A000
WORD4_VA = 0x0A03E6A3D4
RET_SENTINEL = 0x401CFFFC

DSID_PLAYBACK = 0x0200151E
DSID_MENUS = 0x0200151F
DSID_IMGREVIEW = 0x02001520
DSID_STANDBY_C3 = 0x02001521

UI_MS_TABLE = {
    0: 2000,
    1: 4000,
    3: 10000,
    4: 20000,
    5: 30000,
    6: 60000,
    7: 300000,
    8: 600000,
    9: 900000,
    10: 1200000,
    11: 1800000,
    12: 0xFFFFFFFF,
}


def crc8_ref(payload: int) -> int:
    crc = 0
    for shift in (0, 8):
        crc ^= (payload >> shift) & 0xFF
        for _ in range(8):
            crc = ((crc << 1) ^ (0x07 if (crc & 0x80) else 0)) & 0xFF
    return crc


def encode_word4(stock_byte: int, payload_13: int, magic: int = 0xA000) -> int:
    p = (payload_13 & 0x1FFF) | (magic & 0xE000)
    return (crc8_ref(p) << 24) | (p << 8) | (stock_byte & 0xFF)


class StandbyHarness:
    def __init__(self):
        self.manifest = json.loads((HERE / "v43_c_manifest.json").read_text(encoding="utf-8"))
        self.blob = (HERE / "out/standby_b1a.bin").read_bytes()
        self.syms = {k: int(v, 16) for k, v in self.manifest["symbols"].items()}
        self.stock_settings = {
            DSID_PLAYBACK: 4,
            DSID_MENUS: 6,
            DSID_IMGREVIEW: 3,
            DSID_STANDBY_C3: 5,
        }
        self.appc_getter_calls = []
        self.ui_getter_calls = []
        self.save_req_calls = 0

        self.mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        for page in (
            CAVE_BASE,
            STUB_PAGE_UI,
            STUB_PAGE_APPC,
            STUB_PAGE_SAVE,
            HOOK_PAGE_UI,
            HOOK_PAGE_APPC,
            WORD4_PAGE,
        ):
            self.mu.mem_map(page, 0x1000)
        self.mu.mem_map(STACK_BASE, STACK_SIZE)

        self.mu.mem_write(CAVE_BASE, self.blob)

        ret_word = struct.pack("<I", 0xD65F03C0)
        self.mu.mem_write(0x40D54A3C, ret_word)
        self.mu.mem_write(0x403F5150, ret_word)
        self.mu.mem_write(0x40FE11F8, ret_word)
        self.mu.mem_write(RET_SENTINEL, ret_word)

        appc_bl = int(self.manifest["hooks"][0]["patch_word"], 16)
        ui_bl = int(self.manifest["hooks"][1]["patch_word"], 16)
        self.mu.mem_write(0x40D61B14, struct.pack("<II", appc_bl, 0xD65F03C0))
        self.mu.mem_write(0x4038C794, struct.pack("<II", ui_bl, 0xD65F03C0))

        self.mu.hook_add(UC_HOOK_CODE, self._on_code)

    def _on_code(self, uc: Uc, address: int, size: int, user_data):
        insn = struct.unpack("<I", uc.mem_read(address, 4))[0]
        if (insn & 0xFFFFFFE0) == 0xD50B7E20:  # dc civac, xN
            uc.reg_write(UC_ARM64_REG_PC, address + 4)
            return

        if address == 0x40D54A3C:
            dsid = uc.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF
            self.appc_getter_calls.append(dsid)
            uc.reg_write(UC_ARM64_REG_X0, self.stock_settings.get(dsid, 0))
        elif address == 0x403F5150:
            dsid = uc.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF
            self.ui_getter_calls.append(dsid)
            uc.reg_write(UC_ARM64_REG_X0, self.stock_settings.get(dsid, 0))
        elif address == 0x40FE11F8:
            self.save_req_calls += 1

    def write_word4(self, value: int):
        self.mu.mem_write(WORD4_VA, struct.pack("<I", value & 0xFFFFFFFF))

    def read_word4(self) -> int:
        return struct.unpack("<I", self.mu.mem_read(WORD4_VA, 4))[0]

    def call(self, entry_va: int, arg0: int = 0) -> int:
        sp_init = STACK_BASE + STACK_SIZE - 0x100
        self.mu.reg_write(UC_ARM64_REG_SP, sp_init)
        self.mu.reg_write(UC_ARM64_REG_X0, arg0)
        self.mu.reg_write(UC_ARM64_REG_X1, 0xCAFEBABE)
        self.mu.reg_write(UC_ARM64_REG_X18, 0x1818181818181818)
        self.mu.reg_write(UC_ARM64_REG_X19, 0x1919191919191919)
        self.mu.reg_write(UC_ARM64_REG_X20, 0x2020202020202020)
        self.mu.reg_write(UC_ARM64_REG_X21, 0x2121212121212121)
        self.mu.reg_write(UC_ARM64_REG_X29, 0x2929292929292929)
        self.mu.reg_write(UC_ARM64_REG_X30, RET_SENTINEL)
        self.mu.emu_start(entry_va, RET_SENTINEL, timeout=2_000_000, count=5000)

        assert self.mu.reg_read(UC_ARM64_REG_SP) == sp_init, "SP imbalance"
        assert self.mu.reg_read(UC_ARM64_REG_X18) == 0x1818181818181818, "x18 clobbered"
        assert self.mu.reg_read(UC_ARM64_REG_X19) == 0x1919191919191919, "x19 clobbered"
        assert self.mu.reg_read(UC_ARM64_REG_X20) == 0x2020202020202020, "x20 clobbered"
        assert self.mu.reg_read(UC_ARM64_REG_X21) == 0x2121212121212121, "x21 clobbered"
        assert self.mu.reg_read(UC_ARM64_REG_X29) == 0x2929292929292929, "x29 clobbered"
        return self.mu.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF

    def call_via_hook_site(self, site_va: int, dsid: int) -> int:
        sp_init = STACK_BASE + STACK_SIZE - 0x100
        self.mu.reg_write(UC_ARM64_REG_SP, sp_init)
        self.mu.reg_write(UC_ARM64_REG_X0, dsid)
        self.mu.reg_write(UC_ARM64_REG_X18, 0x1818181818181818)
        self.mu.reg_write(UC_ARM64_REG_X19, 0x1919191919191919)
        self.mu.reg_write(UC_ARM64_REG_X21, 0x2121212121212121)
        self.mu.reg_write(UC_ARM64_REG_X30, RET_SENTINEL)
        self.mu.emu_start(site_va, site_va + 4, timeout=2_000_000, count=5000)
        assert self.mu.reg_read(UC_ARM64_REG_SP) == sp_init
        assert self.mu.reg_read(UC_ARM64_REG_X18) == 0x1818181818181818
        assert self.mu.reg_read(UC_ARM64_REG_X19) == 0x1919191919191919
        assert self.mu.reg_read(UC_ARM64_REG_X21) == 0x2121212121212121
        return self.mu.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF


def run_tests() -> dict:
    h = StandbyHarness()
    results = []

    def record(name: str, detail: str):
        results.append({"test": name, "status": "PASS", "detail": detail})
        print(f"[PASS] {name}: {detail}")

    h.write_word4(0x00000001)
    assert h.call(h.syms["z502_standby_b1a_menu_get"]) == 0
    for c3_enum in (3, 4, 5, 6, 7, 8, 11, 12):
        h.stock_settings[DSID_STANDBY_C3] = c3_enum
        assert h.call_via_hook_site(0x40D61B14, DSID_STANDBY_C3) == c3_enum
        assert h.call_via_hook_site(0x4038C794, DSID_STANDBY_C3) == c3_enum
    record("T1_factory_off_passthrough", "All 8 stock c3 enums (3..12) passed through on both BL sites")

    bird_word = encode_word4(stock_byte=0x01, payload_13=0x0003)
    h.write_word4(bird_word)
    h.save_req_calls = 0
    h.call(h.syms["z502_standby_b1a_menu_set"], 1)
    w_after_on = h.read_word4()
    assert h.save_req_calls == 1
    assert (w_after_on & 0xFF) == 0x01
    assert ((w_after_on >> 8) & 0x3) == 3
    assert (w_after_on & 0x00000800) == 0x00000800
    assert h.call(h.syms["z502_standby_b1a_menu_get"]) == 1
    h.appc_getter_calls.clear()
    h.ui_getter_calls.clear()
    for c3_enum in (3, 4, 5, 6, 7, 8, 11, 12):
        h.stock_settings[DSID_STANDBY_C3] = c3_enum
        appc_val = h.call_via_hook_site(0x40D61B14, DSID_STANDBY_C3)
        ui_val = h.call_via_hook_site(0x4038C794, DSID_STANDBY_C3)
        assert appc_val == 12
        assert ui_val == 12
        assert UI_MS_TABLE[ui_val] == 0xFFFFFFFF
    assert len(h.appc_getter_calls) == 8 and len(h.ui_getter_calls) == 8
    record("T2_switch_on_both_paths_return_12", "Both 0x40D61B14 and 0x4038C794 return 12 (0xFFFFFFFF ms) while calling stock getters")

    h.stock_settings[DSID_PLAYBACK] = 4
    h.stock_settings[DSID_MENUS] = 7
    h.stock_settings[DSID_IMGREVIEW] = 3
    for dsid, expected in ((DSID_PLAYBACK, 4), (DSID_MENUS, 7), (DSID_IMGREVIEW, 3)):
        assert h.call_via_hook_site(0x40D61B14, dsid) == expected
        assert h.call_via_hook_site(0x4038C794, dsid) == expected
    record("T3_other_settings_unaffected", "Playback(151E), Menus(151F), ImageReview(1520) 100% passthrough when ON")

    h.save_req_calls = 0
    h.call(h.syms["z502_standby_b1a_menu_set"], 0)
    w_after_off = h.read_word4()
    assert h.save_req_calls == 1
    assert (w_after_off & 0xFF) == 0x01
    assert ((w_after_off >> 8) & 0x3) == 3
    assert (w_after_off & 0x00000800) == 0
    assert h.call(h.syms["z502_standby_b1a_menu_get"]) == 0
    h.stock_settings[DSID_STANDBY_C3] = 5
    assert h.call_via_hook_site(0x40D61B14, DSID_STANDBY_C3) == 5
    assert h.call_via_hook_site(0x4038C794, DSID_STANDBY_C3) == 5
    record("T4_switch_off_restores_passthrough", "Bit 11 cleared, Bird=3 & stock byte preserved, both paths return stock 5")

    h.call(h.syms["z502_standby_b1a_menu_set"], 1)
    persisted_word = h.read_word4()
    h2 = StandbyHarness()
    h2.write_word4(persisted_word)
    assert h2.call(h2.syms["z502_standby_b1a_menu_get"]) == 1
    h2.stock_settings[DSID_STANDBY_C3] = 6
    assert h2.call_via_hook_site(0x40D61B14, DSID_STANDBY_C3) == 12
    assert h2.call_via_hook_site(0x4038C794, DSID_STANDBY_C3) == 12
    record("T5_cold_reboot_persistence", f"Persisted Word4=0x{persisted_word:08X} recovered ON after cold reboot")

    corrupt_cases = [
        ("all_zero", 0x00000000),
        ("all_ff", 0xFFFFFFFF),
        ("bad_magic_with_valid_crc", encode_word4(0x01, 0x0008, magic=0x8000)),
        ("bad_crc_single_bitflip", persisted_word ^ 0x01000000),
        ("payload_bitflip_bad_crc", persisted_word ^ 0x00001000),
    ]
    h.stock_settings[DSID_STANDBY_C3] = 7
    for label, bad_word in corrupt_cases:
        h.write_word4(bad_word)
        assert h.call(h.syms["z502_standby_b1a_menu_get"]) == 0, f"{label} should return 0"
        assert h.call_via_hook_site(0x40D61B14, DSID_STANDBY_C3) == 7
        assert h.call_via_hook_site(0x4038C794, DSID_STANDBY_C3) == 7
    record("T6_corrupt_word4_failsafe_off", f"All {len(corrupt_cases)} corrupt/invalid Word4 states fell back to OFF")

    clean_off = encode_word4(0x01, 0x0002)
    h.write_word4(clean_off)
    h.save_req_calls = 0
    for bogus in (2, 3, 12, 0xFF, 0xFFFFFFFF):
        h.call(h.syms["z502_standby_b1a_menu_set"], bogus)
    assert h.read_word4() == clean_off
    assert h.save_req_calls == 0
    record("T7_out_of_range_set_rejected", "menu_set(2/3/12/0xFF/0xFFFFFFFF) rejected as safe no-op")

    h.write_word4(0xDEADBEEF)
    h.save_req_calls = 0
    h.call(h.syms["z502_standby_b1a_menu_set"], 1)
    repaired = h.read_word4()
    assert h.save_req_calls == 1
    assert (repaired & 0xFF) == 0xEF
    assert repaired == encode_word4(0xEF, 0x0008)
    assert h.call(h.syms["z502_standby_b1a_menu_get"]) == 1
    record("T8_corrupt_word4_clean_reinit", f"Corrupted 0xDEADBEEF cleanly repaired to 0x{repaired:08X}")

    out_report = {
        "status": "PASS",
        "total_tests": len(results),
        "passed": len(results),
        "tests": results,
    }
    (HERE / "out/unicorn_test_results.json").write_text(
        json.dumps(out_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"ALL {len(results)}/{len(results)} UNICORN TESTS PASSED")
    return out_report


if __name__ == "__main__":
    run_tests()
