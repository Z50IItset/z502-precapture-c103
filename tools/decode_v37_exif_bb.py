#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""decode_v37_exif_bb.py — Pure-stdlib Nikon Z50II COMBO-v3.7-EXIF-BB decoder.

Extracts MakerNote Tag 0x00B7 (AFInfo2, 80 B) from Nikon .NEF / .JPG files
(or raw 80 B AFInfo2 / 48 B Z5BB binary dumps) and decodes the 48-byte
AFInfo2[12..59] telemetry record with CRC-16/CCITT-FALSE verification.

Usage:
  python decode_v37_exif_bb.py <file_or_dir> [--json out.json]
  python decode_v37_exif_bb.py --self-test
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path
from typing import Any

REC_FMT = "<HBBBBBBHHHHhhhhHBBhhhhHhhHHH"
REC_SIZE = struct.calcsize(REC_FMT)
assert REC_SIZE == 48
REC_MAGIC = 0x4237
REC_VERSION = 1

SLOT_NAMES = {0: "S0:E75", 1: "S1:V2", 2: "S2:V0", 3: "S3:B6"}
PHASE_NAMES = {0: "IDLE", 1: "READY", 2: "SAMPLE", 3: "SUBMIT", 4: "WAIT", 5: "DECODE"}
EYE_CLS_NAMES = {0: "-", 2: "R", 3: "L"}
ROUTE_NAMES = {0: "LCD", 3: "EVF"}


def crc16_ccitt_false(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def decode_record(rec_bytes: bytes) -> dict[str, Any]:
    if len(rec_bytes) != REC_SIZE:
        return {"valid": False, "error": f"expected {REC_SIZE} B, got {len(rec_bytes)} B"}
    fields = struct.unpack(REC_FMT, rec_bytes)
    (
        magic, version, flags, dram_fp, live_phase, pub_n, last_diag,
        ring_seq, complete_cnt, b1_rescue_cnt, b1_refine_cnt,
        eye_cx, eye_cy, eye_w, eye_h, eye_score, eye_cls, tap_route,
        head_cx, head_cy, head_w, head_h, head_score,
        body_cx, body_cy, body_score,
        age_ms, crc16,
    ) = fields
    calc_crc = crc16_ccitt_false(rec_bytes[:46])
    crc_ok = (calc_crc == crc16)
    magic_ok = (magic == REC_MAGIC and version == REC_VERSION)
    fp_char = chr(dram_fp) if 32 <= dram_fp < 127 else f"0x{dram_fp:02x}"
    active_slot = (flags >> 6) & 3
    return {
        "valid": bool(magic_ok and crc_ok),
        "magic": f"0x{magic:04x}",
        "version": version,
        "crc16": f"0x{crc16:04x}",
        "crc16_calc": f"0x{calc_crc:04x}",
        "crc_ok": crc_ok,
        "flags": f"0x{flags:02x}",
        "ring_hit": bool(flags & 0x01),
        "live_on": bool(flags & 0x02),
        "live_paused": bool(flags & 0x04),
        "b1_had_rescue": bool(flags & 0x08),
        "b1_had_refine": bool(flags & 0x10),
        "b6_rt_ready": bool(flags & 0x20),
        "active_slot": active_slot,
        "slot_name": SLOT_NAMES.get(active_slot, str(active_slot)),
        "dram_fp": fp_char,
        "live_phase": live_phase,
        "live_phase_name": PHASE_NAMES.get(live_phase, str(live_phase)),
        "pub_n": pub_n,
        "last_diag": last_diag,
        "ring_seq": ring_seq,
        "complete_cnt": complete_cnt,
        "b1_rescue_cnt": b1_rescue_cnt,
        "b1_refine_cnt": b1_refine_cnt,
        "eye": {
            "cx": eye_cx, "cy": eye_cy, "w": eye_w, "h": eye_h,
            "score": eye_score, "prob": round(eye_score / 65535.0, 4),
            "cls": eye_cls, "cls_name": EYE_CLS_NAMES.get(eye_cls, str(eye_cls)),
        },
        "tap_route": tap_route,
        "tap_route_name": ROUTE_NAMES.get(tap_route, str(tap_route)),
        "head": {
            "cx": head_cx, "cy": head_cy, "w": head_w, "h": head_h,
            "score": head_score, "prob": round(head_score / 65535.0, 4),
        },
        "body": {
            "cx": body_cx, "cy": body_cy,
            "score": body_score, "prob": round(body_score / 65535.0, 4),
        },
        "age_ms": None if age_ms == 0xFFFF else age_ms,
        "age_ms_raw": age_ms,
    }


def decode_afinfo2(afinfo2: bytes) -> dict[str, Any]:
    if len(afinfo2) == REC_SIZE:
        return decode_record(afinfo2)
    if len(afinfo2) < 60:
        return {"valid": False, "error": f"AFInfo2 too short ({len(afinfo2)} B)"}
    rec = decode_record(afinfo2[12:60])
    rec["afinfo2_len"] = len(afinfo2)
    rec["afinfo2_ver"] = afinfo2[0:4].decode("ascii", errors="replace")
    return rec


# --- Pure-stdlib TIFF / JPEG EXIF / Nikon MakerNote Tag 0x00B7 extractor ---
_TIFF_TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}


def _parse_ifd(buf: bytes, tiff_base: int, ifd_off: int, endian: str) -> dict[int, tuple[int, int, bytes]]:
    pos = tiff_base + ifd_off
    if pos + 2 > len(buf):
        return {}
    count = struct.unpack_from(endian + "H", buf, pos)[0]
    out: dict[int, tuple[int, int, bytes]] = {}
    pos += 2
    for _ in range(count):
        if pos + 12 > len(buf):
            break
        tag, typ, cnt, val_raw = struct.unpack_from(endian + "HHII", buf, pos)
        sz = _TIFF_TYPE_SIZES.get(typ, 1) * cnt
        if sz <= 4:
            raw = buf[pos + 8 : pos + 8 + sz]
        else:
            vpos = tiff_base + val_raw
            raw = buf[vpos : vpos + sz] if vpos + sz <= len(buf) else b""
        out[tag] = (typ, cnt, raw)
        pos += 12
    return out


def _extract_makernote_afinfo2(mn: bytes) -> bytes | None:
    # Nikon Type 3 MakerNote: b"Nikon\x00\x02\x10\x00\x00" + embedded TIFF header
    if mn.startswith(b"Nikon\x00") and len(mn) >= 18:
        tiff_base = 10
        bom = mn[tiff_base : tiff_base + 2]
        if bom in (b"II", b"MM"):
            endian = "<" if bom == b"II" else ">"
            ifd0 = struct.unpack_from(endian + "I", mn, tiff_base + 4)[0]
            tags = _parse_ifd(mn, tiff_base, ifd0, endian)
            if 0x00B7 in tags:
                return tags[0x00B7][2]
    return None


def _extract_afinfo2_from_tiff(buf: bytes, tiff_base: int = 0) -> bytes | None:
    if tiff_base + 8 > len(buf):
        return None
    bom = buf[tiff_base : tiff_base + 2]
    if bom not in (b"II", b"MM"):
        return None
    endian = "<" if bom == b"II" else ">"
    magic = struct.unpack_from(endian + "H", buf, tiff_base + 2)[0]
    if magic != 42:
        return None
    ifd0_off = struct.unpack_from(endian + "I", buf, tiff_base + 4)[0]
    ifd0 = _parse_ifd(buf, tiff_base, ifd0_off, endian)
    if 0x8769 not in ifd0:
        return None
    exif_off = struct.unpack_from(endian + "I", ifd0[0x8769][2], 0)[0]
    exif_ifd = _parse_ifd(buf, tiff_base, exif_off, endian)
    if 0x927C not in exif_ifd:
        return None
    return _extract_makernote_afinfo2(exif_ifd[0x927C][2])


def extract_afinfo2_from_file(path: Path) -> bytes | None:
    data = path.read_bytes()
    if len(data) in (48, 80) and path.suffix.lower() in (".bin", ".raw", ".af2"):
        return data
    # JPEG APP1 Exif
    if data[:2] == b"\xFF\xD8":
        pos = 2
        while pos + 4 <= len(data):
            if data[pos] != 0xFF:
                break
            marker = data[pos + 1]
            if marker in (0xD9, 0xDA):
                break
            seg_len = struct.unpack_from(">H", data, pos + 2)[0]
            if marker == 0xE1 and data[pos + 4 : pos + 10] == b"Exif\x00\x00":
                return _extract_afinfo2_from_tiff(data, pos + 10)
            pos += 2 + seg_len
        return None
    # TIFF / NEF
    return _extract_afinfo2_from_tiff(data, 0)


def self_test() -> int:
    # Build a synthetic 80 B AFInfo2 with known telemetry in [12..59]
    hdr = b"0200" + bytes([0x01, 0x02, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00])
    tail = bytes(range(60, 80))
    flags = 0x01 | 0x02 | 0x08 | 0x20 | (3 << 6)  # ring_hit, live_on, rescue, b6_rt, slot=3
    body46 = struct.pack(
        REC_FMT[:-1],
        REC_MAGIC, REC_VERSION, flags, ord("5"), 1, 3, 0,
        42, 128, 7, 19,
        91, 48, 5, 5, 16384, 2, 3,
        197, 133, 40, 40, 24576,
        203, 139, 32768,
        14,
    )
    crc = crc16_ccitt_false(body46)
    af2 = hdr + body46 + struct.pack("<H", crc) + tail
    assert len(af2) == 80
    d = decode_afinfo2(af2)
    assert d["valid"] and d["crc_ok"]
    assert d["ring_hit"] and d["live_on"] and d["b1_had_rescue"] and not d["b1_had_refine"]
    assert d["active_slot"] == 3 and d["dram_fp"] == "5" and d["ring_seq"] == 42
    assert d["complete_cnt"] == 128 and d["b1_rescue_cnt"] == 7 and d["b1_refine_cnt"] == 19
    assert d["eye"]["cx"] == 91 and d["eye"]["cls_name"] == "R" and d["tap_route_name"] == "EVF"
    assert d["head"]["cx"] == 197 and d["body"]["cx"] == 203 and d["age_ms"] == 14
    # Corrupt 1 bit -> CRC must fail
    bad = bytearray(af2); bad[20] ^= 0x01
    d_bad = decode_afinfo2(bytes(bad))
    assert not d_bad["valid"] and not d_bad["crc_ok"]
    print("SELF-TEST PASS (CRC-16/CCITT-FALSE + 48 B AFInfo2[12..59] unpack verified)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Decode Z50II COMBO-v3.7-EXIF-BB MakerNote AFInfo2[12..59]")
    ap.add_argument("target", nargs="?", help="NEF/JPG/raw file or directory")
    ap.add_argument("--json", dest="json_out", help="Write decoded JSON report to path")
    ap.add_argument("--self-test", action="store_true", help="Run built-in CRC16 & struct self-test")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if not args.target:
        ap.print_help()
        return 2

    p = Path(args.target)
    if p.is_dir():
        files = sorted(f for f in p.iterdir() if f.is_file() and f.suffix.lower() in (".nef", ".jpg", ".jpeg", ".bin", ".af2"))
    else:
        files = [p]

    rows = []
    hdr = f"{'File':24s} {'OK':3s} {'Hit':3s} {'Slot':6s} {'FP':2s} {'Seq':5s} {'Ph':6s} {'N':2s} {'Rsc':4s} {'Ref':4s} {'Eye(cx,cy,sc)':16s} {'Head(cx,cy)':12s} {'Age':5s}"
    print(hdr)
    print("-" * len(hdr))
    for f in files:
        af2 = extract_afinfo2_from_file(f)
        if af2 is None:
            rec = {"file": f.name, "valid": False, "error": "AFInfo2 (0x00B7) not found"}
            print(f"{f.name[:24]:24s} NO  --  (AFInfo2 0x00B7 not found)")
        else:
            rec = decode_afinfo2(af2)
            rec["file"] = f.name
            if rec["valid"]:
                e = rec["eye"]; h = rec["head"]
                es = f"{e['cx']},{e['cy']},{e['score']}" if e["cls"] else "-"
                hs = f"{h['cx']},{h['cy']}" if h["score"] else "-"
                age = "-" if rec["age_ms"] is None else f"{rec['age_ms']}ms"
                print(f"{f.name[:24]:24s} OK  {'Y' if rec['ring_hit'] else 'N':3s} {rec['slot_name']:6s} {rec['dram_fp']:2s} {rec['ring_seq']:5d} {rec['live_phase_name']:6s} {rec['pub_n']:2d} {rec['b1_rescue_cnt']:4d} {rec['b1_refine_cnt']:4d} {es:16s} {hs:12s} {age:5s}")
            else:
                print(f"{f.name[:24]:24s} BAD magic={rec.get('magic')} crc_ok={rec.get('crc_ok')}")
        rows.append(rec)

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
