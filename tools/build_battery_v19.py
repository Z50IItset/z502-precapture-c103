#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build Z50II C1.03 All-Profile Smooth Battery Percentage HUD (v19).

Upgrades v18 with a 6500 mV 0% floor, slower anti-burst-sag EMA (`asr #8` +
16-frame drop hysteresis), and smooth `+1%` recovery every 20 frames. Reproduces
candidate image `eg-batt-icon-v19.bi` byte-for-byte from a user-supplied stock
C1.03 EG image (`eg2295_0103d0.bi`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
from pathlib import Path
from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

PROJECT = Path(__file__).resolve().parents[1]
BASE = 0x40160000
EG_SIZE = 80017781
EG_SHA = "824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8"

CODE = 0x401A0000
LUT = 0x401A0E00
LUT_MV = [6500, 6860, 7080, 7170, 7250, 7330, 7420, 7550, 7720, 7910, 8150]

# (parent_kind13_va, child_kind4_va) pairs across all active display profiles
PROFILE_PAIRS = [
    (0x438F2CDC, 0x438F2D64),
    (0x438F2E30, 0x438F2EB8),
    (0x438F2F84, 0x438F300C),
    (0x438F30D8, 0x438F3160),
    (0x438F9ED0, 0x438F9F58),
    (0x4391097C, 0x43910A04),
    (0x43910AD0, 0x43910B58),
    (0x43910C24, 0x43910CAC),
    (0x43910D78, 0x43910E00),
    (0x43917AE8, 0x43917B70),
    (0x4391BC6C, 0x4391BCF4),
    (0x4391BDC0, 0x4391BE48),
    (0x4391BF14, 0x4391BF9C),
    (0x43924C90, 0x43924D18),
    (0x43924DE4, 0x43924E6C),
    (0x43924F38, 0x43924FC0),
    (0x4392A0C4, 0x4392A108),
    (0x4392A14C, 0x4392A190),
    (0x4392A1D4, 0x4392A218),
    (0x43948064, 0x439480EC),
    (0x4394AE40, 0x4394AEC8),
    (0x4394DC1C, 0x4394DCA4),
    (0x4394FF9C, 0x43950024),
    (0x439506C8, 0x4395070C),
]

# RWData initial item[2]+0x1C slot IDs -> 0xC0
SLOT_ADDRS = [
    0xA02837B08 + 0xBC,
    0xA02837C98 + 0xBC,
    0xA02837E28 + 0xBC,
    0xA02837FB8 + 0xBC,
]

# view 0x15..0x18 item[2] icon draw BL sites -> bl 0x401A0000
BL_SITES = {
    0x404241B0: 0x97FFED45,
    0x404243A8: 0x97FFECC7,
    0x40424594: 0x97FFEC4C,
    0x40424740: 0x97FFEBE1,
}

# view 0x15..0x18 item[1] secondary icon draw BL sites -> NOP
NOP_SITES = [0x40424224, 0x40424414, 0x40424600, 0x404247A4]
NOP_WORD = 0xD503201F

# v18 EVF fix: shift composite-container view list 0xA02834440 (len 8) -> 0xA02834444 (len 4)
EVF_LIST_PATCHES = [
    (0x4041C3B4, "add x23, x23, #0x444", "add x23, x23, #0x448", None),
]

# Exact verified v18 patch words for shifting 0xA02834440 (len 8) -> 0xA02834444 (len 4)
EVF_TABLE_WORD_PATCHES = [
    (0x4041C3B4, 0xD2888817, 0xD2888897),
    (0x4041C4C8, 0xF100235F, 0xF100135F),
    (0x4041C510, 0x71001D3F, 0x71000D3F),
    (0x4041F094, 0xD2888809, 0xD2888889),
    (0x4041F0C8, 0x71001D5F, 0x71000D5F),
    (0x4042B464, 0xD2888800, 0xD2888880),
    (0x4042B474, 0x321D03E1, 0x52800081),
    (0x4042C3A4, 0xD2888800, 0xD2888880),
    (0x4042C3B8, 0x321D03E1, 0x52800081),
]

MAIN_ASM = """
draw_smooth_batt_pct:
    sub sp, sp, #0x80
    stp x29, x30, [sp, #0x00]
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    stp x23, x24, [sp, #0x30]
    stp x25, x26, [sp, #0x40]
    stp x27, x28, [sp, #0x50]

    mov w19, w0

    movz x1, #0xF3EC
    movk x1, #0x03CA, lsl #16
    movk x1, #0x000A, lsl #32
    ldr w20, [x1]

    cbz w20, bad
    mov w2, #0x270F
    cmp w20, w2
    b.hi bad

    movz x1, #0x15F8
    movk x1, #0x0340, lsl #16
    movk x1, #0x000A, lsl #32
    mov w2, #0x1218
    add x1, x1, x2
    ldr x21, [x1, #8]
    cbz x21, direct

    ldr w2, [x21, #0x10]
    cbz w2, initstate

    ldr w22, [x21, #0]
    lsl w23, w20, #8
    sub w24, w23, w22
    movz x1, #0x166C
    movk x1, #0x0334, lsl #16
    movk x1, #0x000A, lsl #32
    ldr w2, [x1]
    tst w2, #0x80000000
    b.ne sag_slow
    mov w3, #10240
    neg w3, w3
    cmp w24, w3
    b.ge ema_norm
sag_slow:
    asr w24, w24, #8
    b ema_apply
ema_norm:
    asr w24, w24, #5
ema_apply:
    add w22, w22, w24
    str w22, [x21, #0]
    lsr w25, w22, #8
    mov w0, w25
    bl pct_from_lut
    mov w26, w0
    ldr w27, [x21, #4]

    mov w2, #6550
    cmp w25, w2
    b.lo crit

    cmp w26, w27
    b.lo below
    b.gt above
    str wzr, [x21, #8]
    str wzr, [x21, #0xc]
    b display

below:
    ldr w28, [x21, #8]
    add w28, w28, #1
    str w28, [x21, #8]
    str wzr, [x21, #0xc]
    mov w2, #16
    cmp w28, w2
    b.lo display
    str wzr, [x21, #8]
    sub w27, w27, #1
    str w27, [x21, #4]
    b display

above:
    str wzr, [x21, #8]
    ldr w28, [x21, #0xc]
    add w28, w28, #1
    str w28, [x21, #0xc]
    sub w2, w26, w27
    mov w3, #3
    cmp w2, w3
    b.lo display
    mov w3, #20
    cmp w28, w3
    b.lo display
    str wzr, [x21, #0xc]
    add w27, w27, #1
    str w27, [x21, #4]
    b display

crit:
    cmp w26, w27
    b.hs crit2
    mov w27, w26
    str w27, [x21, #4]
crit2:
    str wzr, [x21, #8]
    str wzr, [x21, #0xc]
    b display

initstate:
    lsl w22, w20, #8
    str w22, [x21, #0]
    mov w0, w20
    bl pct_from_lut
    str w0, [x21, #4]
    str wzr, [x21, #8]
    str wzr, [x21, #0xc]
    mov w2, #1
    str w2, [x21, #0x10]
    mov w27, w0
    b display

direct:
    mov w0, w20
    bl pct_from_lut
    mov w27, w0
    b display

display:
    add x0, sp, #0x60
    mov w1, w27
    bl fmt_pct

    mov w28, #0x3a
    movz x1, #0x45D9
    movk x1, #0x0341, lsl #16
    movk x1, #0x000A, lsl #32
    ldrb w2, [x1]
    cmp w2, #2
    mov w3, #0x1b
    csel w28, w3, w28, eq

    movz x1, #0x3D3B
    movk x1, #0x0341, lsl #16
    movk x1, #0x000A, lsl #32
    ldrb w2, [x1]
    cmp w2, #1
    mov w3, #0x35
    csel w28, w3, w28, eq

    mov w2, #6650
    cmp w25, w2
    mov w3, #0x3e
    csel w28, w3, w28, lo

    mov w0, #0xC
    mov w1, w19
    mov w2, #2
    add x3, sp, #0x60
    mov w4, w28
    bl 0x4042B620
    b epilogue

bad:
    add x0, sp, #0x60
    bl fmt_dash
    mov w28, #0x3a

badcall:
    mov w0, #0xC
    mov w1, w19
    mov w2, #2
    add x3, sp, #0x60
    mov w4, w28
    bl 0x4042B620

epilogue:
    ldp x27, x28, [sp, #0x50]
    ldp x25, x26, [sp, #0x40]
    ldp x23, x24, [sp, #0x30]
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp, #0x00]
    add sp, sp, #0x80
    ret

pct_from_lut:
    movz x1, #0x0E00
    movk x1, #0x401A, lsl #16
    ldrh w2, [x1, #20]
    cmp w0, w2
    b.hs pct100
    ldrh w2, [x1]
    cmp w0, w2
    b.ls pct0
    mov w3, #0
ploop:
    add x4, x1, x3, lsl #1
    ldrh w5, [x4]
    ldrh w6, [x4, #2]
    cmp w0, w6
    b.lo pfound
    add w3, w3, #1
    cmp w3, #10
    b.lt ploop
    mov w0, #100
    ret
pfound:
    sub w7, w0, w5
    sub w2, w6, w5
    mov w4, #10
    mul w7, w7, w4
    udiv w7, w7, w2
    mov w4, #10
    mul w3, w3, w4
    add w0, w3, w7
    ret
pct100:
    mov w0, #100
    ret
pct0:
    mov w0, #0
    ret

fmt_pct:
    mov x13, x0
    mov w0, w1
    mov w1, #0x20
    strb w1, [x13]
    strb w1, [x13, #1]
    strb w1, [x13, #2]
    mov w1, #0x25
    strb w1, [x13, #3]
    strb wzr, [x13, #4]
    mov w1, #100
    udiv w2, w0, w1
    msub w3, w2, w1, w0
    cbz w2, not100
    mov w1, #0x31
    strb w1, [x13]
    mov w1, #0x30
    strb w1, [x13, #1]
    strb w1, [x13, #2]
    ret
not100:
    mov w1, #10
    udiv w4, w3, w1
    msub w5, w4, w1, w3
    cbz w4, ones_only
    add w4, w4, #0x30
    strb w4, [x13, #1]
    add w5, w5, #0x30
    strb w5, [x13, #2]
    ret
ones_only:
    add w5, w5, #0x30
    strb w5, [x13, #2]
    ret

fmt_dash:
    mov w1, #0x2D
    strb w1, [x0]
    strb w1, [x0, #1]
    strb w1, [x0, #2]
    mov w1, #0x25
    strb w1, [x0, #3]
    strb wzr, [x0, #4]
    ret
"""


def asm(text: str, addr: int) -> bytes:
    lines = [ln.split("//")[0].strip() for ln in text.splitlines()]
    cleaned = "\n".join(ln for ln in lines if ln)
    enc, _ = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(cleaned, addr=addr)
    return bytes(enc)


def expand_rect(rect: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    if rect == (0, 0, 0, 0):
        return rect
    x0, y0, x1, y1 = rect
    return (x0 - 4, y0 - 4, x1, y1 + 4)


def resolve_eg(explicit: Path | None) -> Path:
    if explicit is not None:
        return explicit.resolve()
    env_fw = os.environ.get("Z502_EG_BI")
    if env_fw and Path(env_fw).is_file():
        return Path(env_fw).resolve()
    for candidate in (
        PROJECT / "firmware/eg2295_0103d0.bi",
        PROJECT / "eg2295_0103d0.bi",
        PROJECT.parents[1] / "firmware/Z50_2_0103/eg2295_0103d0.bi",
    ):
        if candidate.is_file():
            return candidate.resolve()
    raise SystemExit("Stock C1.03 EG firmware not found; pass --eg /path/to/eg2295_0103d0.bi")


def build_v18_bytes(stock_eg: bytes) -> tuple[bytes, dict]:
    if len(stock_eg) != EG_SIZE or hashlib.sha256(stock_eg).hexdigest() != EG_SHA:
        raise SystemExit("Stock C1.03 EG firmware identity mismatch")

    code = asm(MAIN_ASM, CODE)
    lut = struct.pack("<11H", *LUT_MV)
    patched = bytearray(stock_eg)

    for addr, blob in ((CODE, code), (LUT, lut)):
        if any(stock_eg[addr - BASE:addr - BASE + len(blob)]):
            raise SystemExit(f"REFUSED: cave not zero at {addr:#x}")
        patched[addr - BASE:addr - BASE + len(blob)] = blob

    for parent_va, child_va in PROFILE_PAIRS:
        pb = bytearray(stock_eg[parent_va - BASE:parent_va - BASE + 68])
        cb = bytearray(stock_eg[child_va - BASE:child_va - BASE + 68])
        assert struct.unpack_from("<I", pb, 4)[0] == 13
        assert struct.unpack_from("<I", cb, 4)[0] == 4
        r0 = expand_rect(struct.unpack_from("<4H", pb, 0x18))
        r1 = expand_rect(struct.unpack_from("<4H", pb, 0x20))
        struct.pack_into("<I", pb, 4, 6)
        struct.pack_into("<I", pb, 8, 0)
        struct.pack_into("<I", pb, 12, 0)
        struct.pack_into("<4H", pb, 0x18, *r0)
        struct.pack_into("<4H", pb, 0x20, *r1)
        struct.pack_into("<H", pb, 0x30, 6)
        struct.pack_into("<H", pb, 0x34, 6)
        struct.pack_into("<I", pb, 0x40, 0)
        struct.pack_into("<I", cb, 4, 2)
        struct.pack_into("<4H", cb, 0x18, *r0)
        struct.pack_into("<4H", cb, 0x20, *r1)
        struct.pack_into("<H", cb, 0x3E, 0)
        patched[parent_va - BASE:parent_va - BASE + 68] = pb
        patched[child_va - BASE:child_va - BASE + 68] = cb

    for va in SLOT_ADDRS:
        off = 0x4856000 + (va - 0xA02808000)
        assert struct.unpack_from("<I", stock_eg, off)[0] == 0
        struct.pack_into("<I", patched, off, 0xC0)

    for site, expected in BL_SITES.items():
        got = struct.unpack_from("<I", stock_eg, site - BASE)[0]
        assert got == expected, (hex(site), hex(got), hex(expected))
        patched[site - BASE:site - BASE + 4] = asm(f"bl {CODE:#x}", site)

    for site in NOP_SITES:
        struct.pack_into("<I", patched, site - BASE, NOP_WORD)

    for va, expected, new_word in EVF_TABLE_WORD_PATCHES:
        got = struct.unpack_from("<I", stock_eg, va - BASE)[0]
        assert got == expected, (hex(va), hex(got), hex(expected))
        struct.pack_into("<I", patched, va - BASE, new_word)

    result = bytes(patched)
    changed = [i for i, (a, b) in enumerate(zip(stock_eg, result)) if a != b]
    units = sorted({(0x160000 + c) // 0x10000 for c in changed})
    meta = {
        "candidate_sha256": hashlib.sha256(result).hexdigest(),
        "changed_bytes": len(changed),
        "nor_units": units,
        "code_bytes": len(code),
    }
    return result, meta


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--eg", type=Path, default=None, help="Path to stock eg2295_0103d0.bi")
    ap.add_argument("--out", type=Path, default=PROJECT / "build/v19/eg-batt-icon-v19.bi")
    args = ap.parse_args()

    stock_eg = resolve_eg(args.eg).read_bytes()
    result, meta = build_v18_bytes(stock_eg)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(result)
    (args.out.with_suffix(args.out.suffix + ".json")).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
