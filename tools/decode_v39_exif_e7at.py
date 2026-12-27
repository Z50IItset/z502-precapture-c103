#!/usr/bin/env python3
"""decode_v39_exif_e7at.py — Pure-stdlib Nikon Z50II COMBO-v3.9 E7AT & v3.7 EXIF decoder.

Features:
  - Backward-compatible decoding of MakerNote Tag 0x00B7 (AFInfo2[12..59], 48 B):
      * v3.7 (version=1, magic=0x4237): Hot-swap + Slot 36 + Hook B1 + eye/head/body
      * v3.9 E7AT (version=2, magic=0x4237): Hot-swap + Slot 36 + Hook B1 + Slot 37
        (BIRDNP_V2 action/score/refine/veto) + Hook #16 AF_S1_TELEM_VA
        (t_cell_eye, t_cell_win, t_raw_spatial, st_cell_eye, ipu_subbox_src, s1_applied)
  - Supports .JPG / .JPEG (APP1 Exif), .NEF / .TIF / .TIFF, and raw 80 B / 48 B dumps.
  - Integrated Nikon ShotInfo 0806 (Tag 0x0091) stream-cipher decryption using
    SerialNumber (Tag 0x001D) + ShutterCount (Tag 0x00A7) to identify AF Area Mode
    (Single-Point / Wide-S / Wide-L / Wide-C1 / Wide-C2 / Auto-Area / etc.).
  - Batch directory scanning with grouped summary table:
      * t_cell_eye - t_raw_spatial P05 / P50 / P95
      * Hook #16 S1 applied rate
      * Slot 37 refine rate & twig veto rate
  - CSV and JSON export.

Usage:
  python decode_v39_exif_e7at.py <file_or_dir> [-r] [--csv out.csv] [--json out.json]
  python decode_v39_exif_e7at.py --self-test
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import struct
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

# ---- Record layouts (48 bytes in AFInfo2[12..59]) ----
REC_MAGIC = 0x4237
REC_VER_V37 = 1
REC_VER_V39 = 2
REC_SIZE = 48
S1_SENTINEL = 0x7FFF  # 32767: Hook #16 / Slot 37 unavailable sentinel

REC_FMT_V37 = "<HBBBBBBHHHHhhhhHBBhhhhHhhHHH"
REC_FMT_V39 = "<HBBBBBBHHHHhhHBBHBBhHHhhhBBHhH"
assert struct.calcsize(REC_FMT_V37) == REC_SIZE
assert struct.calcsize(REC_FMT_V39) == REC_SIZE

SLOT_NAMES = {0: "S0:E75", 1: "S1:V2", 2: "S2:V0", 3: "S3:B6"}
PHASE_NAMES = {0: "IDLE", 1: "READY", 2: "SAMPLE", 3: "SUBMIT", 4: "WAIT", 5: "DECODE"}
EYE_CLS_NAMES = {0: "-", 2: "R", 3: "L"}
ROUTE_NAMES = {0: "LCD", 3: "EVF"}
S37_ACTION_NAMES = {0: "NONE", 1: "REFINE_EYE", 2: "REFINE_HEAD", 3: "VETO"}
S1_SUBBOX_SRC_NAMES = {0: "NONE", 1: "EYE", 2: "HEAD", 3: "RSVD"}

# ---- Nikon MakerNote Tag 0x0091 ShotInfo 0806 decryption tables (standard ExifTool/dcraw) ----
NIKON_XLAT0 = bytes([
    0xC1, 0xBF, 0x6D, 0x0D, 0x59, 0xC5, 0x13, 0x9D, 0x83, 0x61, 0x6B, 0x4F, 0xC7, 0x7F, 0x3D, 0x3D,
    0x53, 0x59, 0xE3, 0xC7, 0xE9, 0x2F, 0x95, 0xA7, 0x95, 0x1F, 0xDF, 0x7F, 0x2B, 0x29, 0xC7, 0x0D,
    0xDF, 0x07, 0xEF, 0x71, 0x89, 0x3D, 0x13, 0x3D, 0x3B, 0x13, 0xFB, 0x0D, 0x89, 0xC1, 0x65, 0x1F,
    0xB3, 0x0D, 0x6B, 0x29, 0xE3, 0xFB, 0xEF, 0xA3, 0x6B, 0x47, 0x7F, 0x95, 0x35, 0xA7, 0x47, 0x4F,
    0xC7, 0xF1, 0x59, 0x95, 0x35, 0x11, 0x29, 0x61, 0xF1, 0x3D, 0xB3, 0x2B, 0x0D, 0x43, 0x89, 0xC1,
    0x9D, 0x9D, 0x89, 0x65, 0xF1, 0xE9, 0xDF, 0xBF, 0x3D, 0x7F, 0x53, 0x97, 0xE5, 0xE9, 0x95, 0x17,
    0x1D, 0x3D, 0x8B, 0xFB, 0xC7, 0xE3, 0x67, 0xA7, 0x07, 0xF1, 0x71, 0xA7, 0x53, 0xB5, 0x29, 0x89,
    0xE5, 0x2B, 0xA7, 0x17, 0x29, 0xE9, 0x4F, 0xC5, 0x65, 0x6D, 0x6B, 0xEF, 0x0D, 0x89, 0x49, 0x2F,
    0xB3, 0x43, 0x53, 0x65, 0x1D, 0x49, 0xA3, 0x13, 0x89, 0x59, 0xEF, 0x6B, 0xEF, 0x65, 0x1D, 0x0B,
    0x59, 0x13, 0xE3, 0x4F, 0x9D, 0xB3, 0x29, 0x43, 0x2B, 0x07, 0x1D, 0x95, 0x59, 0x59, 0x47, 0xFB,
    0xE5, 0xE9, 0x61, 0x47, 0x2F, 0x35, 0x7F, 0x17, 0x7F, 0xEF, 0x7F, 0x95, 0x95, 0x71, 0xD3, 0xA3,
    0x0B, 0x71, 0xA3, 0xAD, 0x0B, 0x3B, 0xB5, 0xFB, 0xA3, 0xBF, 0x4F, 0x83, 0x1D, 0xAD, 0xE9, 0x2F,
    0x71, 0x65, 0xA3, 0xE5, 0x07, 0x35, 0x3D, 0x0D, 0xB5, 0xE9, 0xE5, 0x47, 0x3B, 0x9D, 0xEF, 0x35,
    0xA3, 0xBF, 0xB3, 0xDF, 0x53, 0xD3, 0x97, 0x53, 0x49, 0x71, 0x07, 0x35, 0x61, 0x71, 0x2F, 0x43,
    0x2F, 0x11, 0xDF, 0x17, 0x97, 0xFB, 0x95, 0x3B, 0x7F, 0x6B, 0xD3, 0x25, 0xBF, 0xAD, 0xC7, 0xC5,
    0xC5, 0xB5, 0x8B, 0xEF, 0x2F, 0xD3, 0x07, 0x6B, 0x25, 0x49, 0x95, 0x25, 0x49, 0x6D, 0x71, 0xC7,
])

NIKON_XLAT1 = bytes([
    0xA7, 0xBC, 0xC9, 0xAD, 0x91, 0xDF, 0x85, 0xE5, 0xD4, 0x78, 0xD5, 0x17, 0x46, 0x7C, 0x29, 0x4C,
    0x4D, 0x03, 0xE9, 0x25, 0x68, 0x11, 0x86, 0xB3, 0xBD, 0xF7, 0x6F, 0x61, 0x22, 0xA2, 0x26, 0x34,
    0x2A, 0xBE, 0x1E, 0x46, 0x14, 0x68, 0x9D, 0x44, 0x18, 0xC2, 0x40, 0xF4, 0x7E, 0x5F, 0x1B, 0xAD,
    0x0B, 0x94, 0xB6, 0x67, 0xB4, 0x0B, 0xE1, 0xEA, 0x95, 0x9C, 0x66, 0xDC, 0xE7, 0x5D, 0x6C, 0x05,
    0xDA, 0xD5, 0xDF, 0x7A, 0xEF, 0xF6, 0xDB, 0x1F, 0x82, 0x4C, 0xC0, 0x68, 0x47, 0xA1, 0xBD, 0xEE,
    0x39, 0x50, 0x56, 0x4A, 0xDD, 0xDF, 0xA5, 0xF8, 0xC6, 0xDA, 0xCA, 0x90, 0xCA, 0x01, 0x42, 0x9D,
    0x8B, 0x0C, 0x73, 0x43, 0x75, 0x05, 0x94, 0xDE, 0x24, 0xB3, 0x80, 0x34, 0xE5, 0x2C, 0xDC, 0x9B,
    0x3F, 0xCA, 0x33, 0x45, 0xD0, 0xDB, 0x5F, 0xF5, 0x52, 0xC3, 0x21, 0xDA, 0xE2, 0x22, 0x72, 0x6B,
    0x3E, 0xD0, 0x5B, 0xA8, 0x87, 0x8C, 0x06, 0x5D, 0x0F, 0xDD, 0x09, 0x19, 0x93, 0xD0, 0xB9, 0xFC,
    0x8B, 0x0F, 0x84, 0x60, 0x33, 0x1C, 0x9B, 0x45, 0xF1, 0xF0, 0xA3, 0x94, 0x3A, 0x12, 0x77, 0x33,
    0x4D, 0x44, 0x78, 0x28, 0x3C, 0x9E, 0xFD, 0x65, 0x57, 0x16, 0x94, 0x6B, 0xFB, 0x59, 0xD0, 0xC8,
    0x22, 0x36, 0xDB, 0xD2, 0x63, 0x98, 0x43, 0xA1, 0x04, 0x87, 0x86, 0xF7, 0xA6, 0x26, 0xBB, 0xD6,
    0x59, 0x4D, 0xBF, 0x6A, 0x2E, 0xAA, 0x2B, 0xEF, 0xE6, 0x78, 0xB6, 0x4E, 0xE0, 0x2F, 0xDC, 0x7C,
    0xBE, 0x57, 0x19, 0x32, 0x7E, 0x2A, 0xD0, 0xB8, 0xBA, 0x29, 0x00, 0x3C, 0x52, 0x7D, 0xA8, 0x49,
    0x3B, 0x2D, 0xEB, 0x25, 0x49, 0xFA, 0xA3, 0xAA, 0x39, 0xA7, 0xC5, 0xA7, 0x50, 0x11, 0x36, 0xFB,
    0xC6, 0x67, 0x4A, 0xF5, 0xA5, 0x12, 0x65, 0x7E, 0xB0, 0xDF, 0xAF, 0x4E, 0xB3, 0x61, 0x7F, 0x2F,
])
assert len(NIKON_XLAT0) == 256 and len(NIKON_XLAT1) == 256

# Default EXPEED 7 ShotInfo 0806 decrypted byte offset for fine-grained AF Area Mode
# (0-based from start of ShotInfo tag, where bytes 0..3 are ASCII "0806").
DEFAULT_SHOTINFO_0806_AF_OFFSET = 0x28

# ShotInfo 0806 fine-grained AF Area Mode table (EXPEED 7 Z8/Z9/Z50II)
SHOTINFO_0806_AF_MODES = {
    0x00: "Pinpoint",
    0x01: "Single-Point",
    0x02: "Dynamic-S",
    0x03: "Dynamic-M",
    0x04: "Dynamic-L",
    0x05: "Wide-S",
    0x06: "Wide-L",
    0x07: "Wide-C1",
    0x08: "Wide-C2",
    0x09: "3D-Tracking",
    0x0A: "Auto-Area",
    # Extended / alternate Nikon EXPEED 7 encodings
    0x80: "Single-Point",
    0x81: "Dynamic-S",
    0x82: "Dynamic-M",
    0x83: "Dynamic-L",
    0xC0: "Auto-Area",
    0xC1: "Pinpoint",
    0xC3: "Wide-S",
    0xC4: "Wide-L",
    0xC5: "3D-Tracking",
    0xD0: "Wide-C1",
    0xD1: "Wide-C2",
}

# Fallback AFInfo2[5] (version "0200") AF Area Mode mapping
AFINFO2_AF_MODES = {
    0x00: "Single-Point",
    0x80: "Single-Point",
    0x81: "Dynamic-S",
    0x82: "Dynamic-M",
    0x83: "Dynamic-L",
    0xC0: "Auto-Area",
    0xC1: "Pinpoint",
    0xC3: "Wide-S",
    0xC4: "Wide-L",
    0xC5: "3D-Tracking",
    0xD0: "Wide-C1/C2",
}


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


def nikon_crypt_stream(data: bytes, serial: int, shutter_count: int) -> bytes:
    """Symmetric Nikon ShotInfo / LensData stream cipher (ExifTool Nikon.pm Decrypt)."""
    if not data:
        return b""
    key = (
        ((shutter_count >> 0) & 0xFF)
        ^ ((shutter_count >> 8) & 0xFF)
        ^ ((shutter_count >> 16) & 0xFF)
        ^ ((shutter_count >> 24) & 0xFF)
    )
    ci = NIKON_XLAT0[serial & 0xFF]
    cj = NIKON_XLAT1[key]
    ck = 0x60
    out = bytearray(len(data))
    for i, b in enumerate(data):
        cj = (cj + ci * ck) & 0xFF
        ck = (ck + 1) & 0xFF
        out[i] = b ^ cj
    return bytes(out)


def decrypt_shotinfo_0806(
    shotinfo_raw: bytes,
    serial: int | None,
    shutter_count: int | None,
    af_offset: int = DEFAULT_SHOTINFO_0806_AF_OFFSET,
) -> dict[str, Any]:
    """Decrypt Nikon ShotInfo 0806 (Tag 0x0091) and extract AF Area Mode."""
    if not shotinfo_raw or len(shotinfo_raw) < 4:
        return {"present": False, "decrypted": False}
    ver = shotinfo_raw[:4].decode("ascii", errors="replace")
    info: dict[str, Any] = {
        "present": True,
        "version": ver,
        "length": len(shotinfo_raw),
        "decrypted": False,
        "af_area_mode": None,
        "af_area_mode_raw": None,
    }
    if ver != "0806" or serial is None or shutter_count is None:
        return info
    dec_body = nikon_crypt_stream(shotinfo_raw[4:], serial, shutter_count)
    full_dec = shotinfo_raw[:4] + dec_body
    info["decrypted"] = True
    if 4 <= af_offset < len(full_dec):
        raw_code = full_dec[af_offset]
        info["af_area_mode_raw"] = raw_code
        info["af_area_mode"] = SHOTINFO_0806_AF_MODES.get(raw_code, f"Unknown(0x{raw_code:02X})")
    return info


def decode_record(rec_bytes: bytes) -> dict[str, Any]:
    """Decode either v3.7 (version=1) or v3.9 E7AT (version=2) 48-byte telemetry record."""
    if len(rec_bytes) != REC_SIZE:
        return {"valid": False, "error": f"expected {REC_SIZE} B, got {len(rec_bytes)} B"}

    magic, version = struct.unpack_from("<HB", rec_bytes, 0)
    crc16 = struct.unpack_from("<H", rec_bytes, 46)[0]
    calc_crc = crc16_ccitt_false(rec_bytes[:46])
    crc_ok = (calc_crc == crc16)

    if magic != REC_MAGIC or version not in (REC_VER_V37, REC_VER_V39):
        return {
            "valid": False,
            "magic": f"0x{magic:04x}",
            "version": version,
            "crc16": f"0x{crc16:04x}",
            "crc16_calc": f"0x{calc_crc:04x}",
            "crc_ok": crc_ok,
            "error": f"unsupported magic/version (0x{magic:04x}/v{version})",
        }

    if version == REC_VER_V37:
        (
            magic, version, flags, dram_fp, live_phase, pub_n, last_diag,
            ring_seq, complete_cnt, b1_rescue_cnt, b1_refine_cnt,
            eye_cx, eye_cy, eye_w, eye_h, eye_score, eye_cls, tap_route,
            head_cx, head_cy, head_w, head_h, head_score,
            body_cx, body_cy, body_score,
            age_ms, crc16,
        ) = struct.unpack(REC_FMT_V37, rec_bytes)
        fp_char = chr(dram_fp) if 32 <= dram_fp < 127 else f"0x{dram_fp:02x}"
        active_slot = (flags >> 6) & 3
        return {
            "valid": bool(crc_ok),
            "format": "v3.7",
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
            "s37": None,
            "s1": None,
        }

    # version == REC_VER_V39 (v3.9 E7AT)
    (
        magic, version, flags, dram_fp, live_phase, pub_n, last_diag,
        ring_seq, complete_cnt, b1_rescue_cnt, b1_refine_cnt,
        eye_cx, eye_cy, eye_score, eye_cls, tap_route, age_ms,
        s37_action_raw, s37_diag, s37_score_raw, s37_refine_cnt, s37_veto_cnt,
        t_cell_eye_raw, t_cell_win_raw, t_raw_spatial_raw,
        st_cell_eye_raw, s1_flags, s1_seq, head_cx, crc16,
    ) = struct.unpack(REC_FMT_V39, rec_bytes)

    fp_char = chr(dram_fp) if 32 <= dram_fp < 127 else f"0x{dram_fp:02x}"
    active_slot = (flags >> 6) & 3

    s37_act_code = s37_action_raw & 0x03
    s37_on = bool(s37_action_raw & 0x04)
    s37_loaded = bool(s37_action_raw & 0x08)
    s37_tripped = bool(s37_action_raw & 0x10)
    s37_pub_valid = bool(s37_action_raw & 0x20)
    s37_score = None if s37_score_raw == S1_SENTINEL else s37_score_raw

    s1_valid = bool(s1_flags & 0x01)
    s1_applied = bool(s1_flags & 0x02)
    ipu_subbox_src = (s1_flags >> 2) & 0x03
    t_cell_eye = None if (not s1_valid or t_cell_eye_raw == S1_SENTINEL) else t_cell_eye_raw
    t_cell_win = None if (not s1_valid or t_cell_win_raw == S1_SENTINEL) else t_cell_win_raw
    t_raw_spatial = None if (not s1_valid or t_raw_spatial_raw == S1_SENTINEL) else t_raw_spatial_raw
    st_cell_eye = None if (not s1_valid or st_cell_eye_raw == 0xFF) else st_cell_eye_raw

    delta_eye_raw = (
        (t_cell_eye - t_raw_spatial)
        if (t_cell_eye is not None and t_raw_spatial is not None)
        else None
    )
    delta_win_raw = (
        (t_cell_win - t_raw_spatial)
        if (t_cell_win is not None and t_raw_spatial is not None)
        else None
    )

    return {
        "valid": bool(crc_ok),
        "format": "v3.9-E7AT",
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
            "cx": eye_cx, "cy": eye_cy,
            "score": eye_score, "prob": round(eye_score / 65535.0, 4),
            "cls": eye_cls, "cls_name": EYE_CLS_NAMES.get(eye_cls, str(eye_cls)),
        },
        "head": {"cx": head_cx},
        "tap_route": tap_route,
        "tap_route_name": ROUTE_NAMES.get(tap_route, str(tap_route)),
        "age_ms": None if age_ms == 0xFFFF else age_ms,
        "age_ms_raw": age_ms,
        "s37": {
            "action": s37_act_code,
            "action_name": S37_ACTION_NAMES.get(s37_act_code, str(s37_act_code)),
            "action_raw": f"0x{s37_action_raw:02x}",
            "on": s37_on,
            "loaded": s37_loaded,
            "tripped": s37_tripped,
            "pub_valid": s37_pub_valid,
            "diag": s37_diag,
            "score_q12": s37_score,
            "score_raw": s37_score_raw,
            "refine_cnt": s37_refine_cnt,
            "veto_cnt": s37_veto_cnt,
        },
        "s1": {
            "valid": s1_valid,
            "applied": s1_applied,
            "ipu_subbox_src": ipu_subbox_src,
            "ipu_subbox_src_name": S1_SUBBOX_SRC_NAMES.get(ipu_subbox_src, str(ipu_subbox_src)),
            "t_cell_eye": t_cell_eye,
            "t_cell_eye_raw": t_cell_eye_raw,
            "t_cell_win": t_cell_win,
            "t_cell_win_raw": t_cell_win_raw,
            "t_raw_spatial": t_raw_spatial,
            "t_raw_spatial_raw": t_raw_spatial_raw,
            "st_cell_eye": st_cell_eye,
            "st_cell_eye_raw": st_cell_eye_raw,
            "delta_eye_raw": delta_eye_raw,
            "delta_win_raw": delta_win_raw,
            "frame_seq_lo16": s1_seq,
            "flags": f"0x{s1_flags:02x}",
        },
    }


def decode_afinfo2(afinfo2: bytes) -> dict[str, Any]:
    """Decode either a raw 48 B telemetry record or an 80 B AFInfo2 tag payload."""
    if len(afinfo2) == REC_SIZE:
        return decode_record(afinfo2)
    if len(afinfo2) < 60:
        return {"valid": False, "error": f"AFInfo2 too short ({len(afinfo2)} B)"}
    rec = decode_record(afinfo2[12:60])
    rec["afinfo2_len"] = len(afinfo2)
    rec["afinfo2_ver"] = afinfo2[0:4].decode("ascii", errors="replace")
    af2_mode_raw = afinfo2[5]
    rec["afinfo2_area_mode_raw"] = af2_mode_raw
    rec["afinfo2_area_mode"] = AFINFO2_AF_MODES.get(af2_mode_raw, f"Unknown(0x{af2_mode_raw:02X})")
    return rec


# ---- Pure-stdlib TIFF / JPEG EXIF / Nikon MakerNote parser ----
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


def _parse_uint_tag(entry: tuple[int, int, bytes] | None, endian: str) -> int | None:
    if entry is None:
        return None
    typ, _cnt, raw = entry
    if typ == 4 and len(raw) >= 4:
        return struct.unpack_from(endian + "I", raw, 0)[0]
    if typ == 3 and len(raw) >= 2:
        return struct.unpack_from(endian + "H", raw, 0)[0]
    if typ == 1 and len(raw) >= 1:
        return raw[0]
    return None


def _parse_serial_tag(entry: tuple[int, int, bytes] | None) -> int | None:
    if entry is None:
        return None
    _typ, _cnt, raw = entry
    s = raw.split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip()
    m = re.search(r"(\d+)", s)
    return int(m.group(1)) if m else None


def _extract_makernote_bundle(mn: bytes) -> dict[str, Any]:
    """Extract AFInfo2 (0x00B7), ShotInfo (0x0091), SerialNumber (0x001D), ShutterCount (0x00A7)."""
    bundle: dict[str, Any] = {
        "afinfo2": None,
        "shotinfo": None,
        "serial_number": None,
        "shutter_count": None,
    }
    if mn.startswith(b"Nikon\x00") and len(mn) >= 18:
        tiff_base = 10
        bom = mn[tiff_base : tiff_base + 2]
        if bom in (b"II", b"MM"):
            endian = "<" if bom == b"II" else ">"
            ifd0 = struct.unpack_from(endian + "I", mn, tiff_base + 4)[0]
            tags = _parse_ifd(mn, tiff_base, ifd0, endian)
            if 0x00B7 in tags:
                bundle["afinfo2"] = tags[0x00B7][2]
            if 0x0091 in tags:
                bundle["shotinfo"] = tags[0x0091][2]
            if 0x001D in tags:
                bundle["serial_number"] = _parse_serial_tag(tags[0x001D])
            if 0x00A7 in tags:
                bundle["shutter_count"] = _parse_uint_tag(tags[0x00A7], endian)
    return bundle


def _extract_bundle_from_tiff(buf: bytes, tiff_base: int = 0) -> dict[str, Any]:
    empty = {"afinfo2": None, "shotinfo": None, "serial_number": None, "shutter_count": None}
    if tiff_base + 8 > len(buf):
        return empty
    bom = buf[tiff_base : tiff_base + 2]
    if bom not in (b"II", b"MM"):
        return empty
    endian = "<" if bom == b"II" else ">"
    magic = struct.unpack_from(endian + "H", buf, tiff_base + 2)[0]
    if magic != 42:
        return empty
    ifd0_off = struct.unpack_from(endian + "I", buf, tiff_base + 4)[0]
    ifd0 = _parse_ifd(buf, tiff_base, ifd0_off, endian)
    if 0x8769 not in ifd0:
        return empty
    exif_off = struct.unpack_from(endian + "I", ifd0[0x8769][2], 0)[0]
    exif_ifd = _parse_ifd(buf, tiff_base, exif_off, endian)
    if 0x927C not in exif_ifd:
        return empty
    return _extract_makernote_bundle(exif_ifd[0x927C][2])


def extract_exif_bundle_from_bytes(data: bytes, suffix: str = "") -> dict[str, Any]:
    if len(data) in (48, 80) and suffix.lower() in (".bin", ".raw", ".af2"):
        return {"afinfo2": data, "shotinfo": None, "serial_number": None, "shutter_count": None}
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
                return _extract_bundle_from_tiff(data, pos + 10)
            pos += 2 + seg_len
        return {"afinfo2": None, "shotinfo": None, "serial_number": None, "shutter_count": None}
    return _extract_bundle_from_tiff(data, 0)


def extract_afinfo2_from_file(path: Path) -> bytes | None:
    """Backward-compatible helper returning raw AFInfo2 bytes."""
    return extract_exif_bundle_from_bytes(path.read_bytes(), path.suffix)["afinfo2"]


def decode_file(path: Path, shotinfo_af_offset: int = DEFAULT_SHOTINFO_0806_AF_OFFSET) -> dict[str, Any]:
    """Extract and decode AFInfo2 + ShotInfo 0806 from a .JPG / .NEF / .af2 / .bin file."""
    data = path.read_bytes()
    bundle = extract_exif_bundle_from_bytes(data, path.suffix)
    af2 = bundle["afinfo2"]
    if af2 is None:
        rec: dict[str, Any] = {"file": path.name, "path": str(path), "valid": False, "error": "AFInfo2 (0x00B7) not found"}
    else:
        rec = decode_afinfo2(af2)
        rec["file"] = path.name
        rec["path"] = str(path)

    si = decrypt_shotinfo_0806(
        bundle["shotinfo"] or b"",
        bundle["serial_number"],
        bundle["shutter_count"],
        af_offset=shotinfo_af_offset,
    )
    rec["serial_number"] = bundle["serial_number"]
    rec["shutter_count"] = bundle["shutter_count"]
    rec["shotinfo"] = si

    # Resolve AF Area Mode: prefer decrypted ShotInfo 0806 (distinguishes Wide-C1 vs Wide-C2),
    # fall back to AFInfo2[5] when ShotInfo 0806 is absent or undecryptable.
    if si.get("decrypted") and si.get("af_area_mode"):
        rec["af_area_mode"] = si["af_area_mode"]
        rec["af_area_mode_source"] = "ShotInfo0806"
    elif rec.get("afinfo2_area_mode"):
        rec["af_area_mode"] = rec["afinfo2_area_mode"]
        rec["af_area_mode_source"] = "AFInfo2"
    else:
        rec["af_area_mode"] = "Unknown"
        rec["af_area_mode_source"] = "None"
    return rec


# ---- Pure-stdlib percentile & grouped batch summary ----
def percentile(vals: list[float], p: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    if len(s) == 1:
        return float(s[0])
    k = (len(s) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(s[int(k)])
    return float(s[f] * (c - k) + s[c] * (k - f))


def summarize_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    valid_rows = [r for r in rows if r.get("valid")]
    n_total = len(rows)
    n_valid = len(valid_rows)

    deltas: list[float] = []
    s1_valid_cnt = 0
    s1_applied_cnt = 0
    s37_present_cnt = 0
    s37_ref_frames = 0
    s37_veto_frames = 0
    max_s37_ref_cnt = 0
    max_s37_veto_cnt = 0

    for r in valid_rows:
        s1 = r.get("s1")
        if s1 and s1.get("valid"):
            s1_valid_cnt += 1
            if s1.get("applied"):
                s1_applied_cnt += 1
            if s1.get("delta_eye_raw") is not None:
                deltas.append(float(s1["delta_eye_raw"]))
        s37 = r.get("s37")
        if s37 is not None:
            s37_present_cnt += 1
            act = s37.get("action_name")
            if act in ("REFINE_EYE", "REFINE_HEAD"):
                s37_ref_frames += 1
            elif act == "VETO":
                s37_veto_frames += 1
            max_s37_ref_cnt = max(max_s37_ref_cnt, int(s37.get("refine_cnt", 0)))
            max_s37_veto_cnt = max(max_s37_veto_cnt, int(s37.get("veto_cnt", 0)))

    return {
        "n_total": n_total,
        "n_valid": n_valid,
        "s1_valid_n": s1_valid_cnt,
        "delta_n": len(deltas),
        "delta_p05": percentile(deltas, 5.0),
        "delta_p50": percentile(deltas, 50.0),
        "delta_p95": percentile(deltas, 95.0),
        "s1_applied_n": s1_applied_cnt,
        "s1_applied_rate": (100.0 * s1_applied_cnt / s1_valid_cnt) if s1_valid_cnt else None,
        "s37_n": s37_present_cnt,
        "s37_refine_n": s37_ref_frames,
        "s37_refine_rate": (100.0 * s37_ref_frames / s37_present_cnt) if s37_present_cnt else None,
        "s37_veto_n": s37_veto_frames,
        "s37_veto_rate": (100.0 * s37_veto_frames / s37_present_cnt) if s37_present_cnt else None,
        "s37_max_refine_cnt": max_s37_ref_cnt,
        "s37_max_veto_cnt": max_s37_veto_cnt,
    }


def compute_grouped_summary(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        mode = r.get("af_area_mode", "Unknown")
        slot = r.get("slot_name", "-") if r.get("valid") else "INVALID"
        groups[(mode, slot)].append(r)

    summary_rows: list[dict[str, Any]] = []
    for (mode, slot), grp in sorted(groups.items()):
        st = summarize_group(grp)
        st["af_area_mode"] = mode
        st["slot_name"] = slot
        summary_rows.append(st)

    if rows:
        st_all = summarize_group(rows)
        st_all["af_area_mode"] = "ALL"
        st_all["slot_name"] = "ALL"
        summary_rows.append(st_all)
    return summary_rows


CSV_COLUMNS = [
    "file", "valid", "format", "version", "af_area_mode", "af_area_mode_source",
    "serial_number", "shutter_count", "shotinfo_decrypted",
    "ring_hit", "live_on", "active_slot", "slot_name", "dram_fp",
    "ring_seq", "live_phase_name", "pub_n", "age_ms",
    "b1_had_rescue", "b1_had_refine", "b1_rescue_cnt", "b1_refine_cnt",
    "eye_cx", "eye_cy", "eye_score", "eye_cls", "tap_route",
    "s37_action", "s37_score_q12", "s37_refine_cnt", "s37_veto_cnt", "s37_diag",
    "s1_valid", "s1_applied", "ipu_subbox_src", "st_cell_eye",
    "t_cell_eye", "t_cell_win", "t_raw_spatial", "delta_eye_raw", "delta_win_raw", "s1_seq",
]


def flatten_row_for_csv(r: dict[str, Any]) -> dict[str, Any]:
    e = r.get("eye") or {}
    s37 = r.get("s37") or {}
    s1 = r.get("s1") or {}
    si = r.get("shotinfo") or {}
    return {
        "file": r.get("file", ""),
        "valid": r.get("valid", False),
        "format": r.get("format", ""),
        "version": r.get("version", ""),
        "af_area_mode": r.get("af_area_mode", ""),
        "af_area_mode_source": r.get("af_area_mode_source", ""),
        "serial_number": r.get("serial_number", ""),
        "shutter_count": r.get("shutter_count", ""),
        "shotinfo_decrypted": si.get("decrypted", False),
        "ring_hit": r.get("ring_hit", ""),
        "live_on": r.get("live_on", ""),
        "active_slot": r.get("active_slot", ""),
        "slot_name": r.get("slot_name", ""),
        "dram_fp": r.get("dram_fp", ""),
        "ring_seq": r.get("ring_seq", ""),
        "live_phase_name": r.get("live_phase_name", ""),
        "pub_n": r.get("pub_n", ""),
        "age_ms": r.get("age_ms", ""),
        "b1_had_rescue": r.get("b1_had_rescue", ""),
        "b1_had_refine": r.get("b1_had_refine", ""),
        "b1_rescue_cnt": r.get("b1_rescue_cnt", ""),
        "b1_refine_cnt": r.get("b1_refine_cnt", ""),
        "eye_cx": e.get("cx", ""),
        "eye_cy": e.get("cy", ""),
        "eye_score": e.get("score", ""),
        "eye_cls": e.get("cls_name", ""),
        "tap_route": r.get("tap_route_name", ""),
        "s37_action": s37.get("action_name", ""),
        "s37_score_q12": s37.get("score_q12", ""),
        "s37_refine_cnt": s37.get("refine_cnt", ""),
        "s37_veto_cnt": s37.get("veto_cnt", ""),
        "s37_diag": s37.get("diag", ""),
        "s1_valid": s1.get("valid", ""),
        "s1_applied": s1.get("applied", ""),
        "ipu_subbox_src": s1.get("ipu_subbox_src_name", ""),
        "st_cell_eye": s1.get("st_cell_eye", ""),
        "t_cell_eye": s1.get("t_cell_eye", ""),
        "t_cell_win": s1.get("t_cell_win", ""),
        "t_raw_spatial": s1.get("t_raw_spatial", ""),
        "delta_eye_raw": s1.get("delta_eye_raw", ""),
        "delta_win_raw": s1.get("delta_win_raw", ""),
        "s1_seq": s1.get("frame_seq_lo16", ""),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow(flatten_row_for_csv(r))


# ---- Synthetic EXIF / TIFF / JPEG builder (for offline unit tests & self-test) ----
def build_synthetic_nikon_tiff(
    afinfo2: bytes,
    serial: int = 8012345,
    shutter_count: int = 1234,
    shotinfo_af_code: int | None = 0x07,
    shotinfo_af_offset: int = DEFAULT_SHOTINFO_0806_AF_OFFSET,
    endian: str = "<",
) -> bytes:
    """Build a minimal valid TIFF/NEF byte buffer with Nikon Type 3 MakerNote."""
    serial_bytes = f"{serial}\x00".encode("ascii")

    # Build ShotInfo 0806 (encrypted) if requested
    shotinfo_tag = None
    if shotinfo_af_code is not None:
        plain = bytearray(max(0x60, shotinfo_af_offset + 8))
        plain[shotinfo_af_offset] = shotinfo_af_code & 0xFF
        enc = nikon_crypt_stream(bytes(plain[4:]), serial, shutter_count)
        shotinfo_tag = b"0806" + enc

    # Build MakerNote embedded TIFF (starts at offset 10 after b"Nikon\x00\x02\x10\x00\x00")
    mn_entries: list[tuple[int, int, int, bytes]] = [
        (0x001D, 2, len(serial_bytes), serial_bytes),
        (0x00A7, 4, 1, struct.pack(endian + "I", shutter_count)),
        (0x00B7, 7, len(afinfo2), afinfo2),
    ]
    if shotinfo_tag is not None:
        mn_entries.append((0x0091, 7, len(shotinfo_tag), shotinfo_tag))
    mn_entries.sort(key=lambda x: x[0])

    bom = b"II" if endian == "<" else b"MM"
    mn_hdr = bom + struct.pack(endian + "HI", 42, 8)
    mn_ifd_size = 2 + 12 * len(mn_entries) + 4
    mn_data_off = 8 + mn_ifd_size
    mn_ifd = bytearray(struct.pack(endian + "H", len(mn_entries)))
    mn_extra = bytearray()
    for tag, typ, cnt, raw in mn_entries:
        if len(raw) <= 4:
            padded = raw.ljust(4, b"\x00")
            val_field = struct.unpack(endian + "I", padded)[0]
        else:
            val_field = mn_data_off + len(mn_extra)
            mn_extra.extend(raw)
            if len(mn_extra) & 1:
                mn_extra.append(0)
        mn_ifd.extend(struct.pack(endian + "HHII", tag, typ, cnt, val_field))
    mn_ifd.extend(struct.pack(endian + "I", 0))
    makernote = b"Nikon\x00\x02\x10\x00\x00" + mn_hdr + bytes(mn_ifd) + bytes(mn_extra)

    # Outer TIFF: IFD0 (1 entry: 0x8769 ExifIFD) -> ExifIFD (1 entry: 0x927C MakerNote)
    ifd0_off = 8
    ifd0_size = 2 + 12 + 4
    exif_off = ifd0_off + ifd0_size
    exif_size = 2 + 12 + 4
    mn_off = exif_off + exif_size

    out = bytearray()
    out.extend(bom + struct.pack(endian + "HI", 42, ifd0_off))
    out.extend(struct.pack(endian + "H", 1))
    out.extend(struct.pack(endian + "HHII", 0x8769, 4, 1, exif_off))
    out.extend(struct.pack(endian + "I", 0))
    out.extend(struct.pack(endian + "H", 1))
    out.extend(struct.pack(endian + "HHII", 0x927C, 7, len(makernote), mn_off))
    out.extend(struct.pack(endian + "I", 0))
    out.extend(makernote)
    return bytes(out)


def build_synthetic_nikon_jpeg(
    afinfo2: bytes,
    serial: int = 8012345,
    shutter_count: int = 1234,
    shotinfo_af_code: int | None = 0x07,
    shotinfo_af_offset: int = DEFAULT_SHOTINFO_0806_AF_OFFSET,
    endian: str = "<",
) -> bytes:
    """Wrap synthetic Nikon TIFF inside a minimal valid JPEG APP1 Exif container."""
    tiff = build_synthetic_nikon_tiff(
        afinfo2, serial=serial, shutter_count=shutter_count,
        shotinfo_af_code=shotinfo_af_code, shotinfo_af_offset=shotinfo_af_offset, endian=endian,
    )
    app1_payload = b"Exif\x00\x00" + tiff
    return b"\xFF\xD8\xFF\xE1" + struct.pack(">H", len(app1_payload) + 2) + app1_payload + b"\xFF\xD9"


def pack_v39_record(
    *,
    flags: int = 0x01 | 0x02 | 0x08 | 0x10 | 0x20 | (3 << 6),
    dram_fp: str = "5",
    live_phase: int = 1,
    pub_n: int = 3,
    last_diag: int = 0,
    ring_seq: int = 1,
    complete_cnt: int = 100,
    b1_rescue_cnt: int = 5,
    b1_refine_cnt: int = 12,
    eye_cx: int = 190,
    eye_cy: int = 120,
    eye_score: int = 45000,
    eye_cls: int = 2,
    tap_route: int = 3,
    age_ms: int = 14,
    s37_action: int = 1 | 0x04 | 0x08 | 0x20,
    s37_diag: int = 0,
    s37_score: int = 3200,
    s37_refine_cnt: int = 8,
    s37_veto_cnt: int = 2,
    t_cell_eye: int = 1024,
    t_cell_win: int = 1010,
    t_raw_spatial: int = 1000,
    st_cell_eye: int = 1,
    s1_flags: int = 0x01 | 0x02 | (1 << 2) | (5 << 4),
    s1_seq: int = 5,
    head_cx: int = 195,
) -> bytes:
    body46 = struct.pack(
        REC_FMT_V39[:-1],
        REC_MAGIC, REC_VER_V39, flags, ord(dram_fp[0]), live_phase, pub_n, last_diag,
        ring_seq, complete_cnt, b1_rescue_cnt, b1_refine_cnt,
        eye_cx, eye_cy, eye_score, eye_cls, tap_route, age_ms,
        s37_action, s37_diag, s37_score, s37_refine_cnt, s37_veto_cnt,
        t_cell_eye, t_cell_win, t_raw_spatial, st_cell_eye, s1_flags, s1_seq, head_cx,
    )
    return body46 + struct.pack("<H", crc16_ccitt_false(body46))


def self_test() -> int:
    hdr_d0 = b"0200" + bytes([0x01, 0xD0, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00])
    tail = bytes(range(60, 80))

    # 1. Backward compatibility: v3.7 record decode
    flags_v37 = 0x01 | 0x02 | 0x08 | 0x20 | (3 << 6)
    body_v37 = struct.pack(
        REC_FMT_V37[:-1],
        REC_MAGIC, REC_VER_V37, flags_v37, ord("5"), 1, 3, 0,
        42, 128, 7, 19,
        91, 48, 5, 5, 16384, 2, 3,
        197, 133, 40, 40, 24576,
        203, 139, 32768,
        14,
    )
    af2_v37 = hdr_d0 + body_v37 + struct.pack("<H", crc16_ccitt_false(body_v37)) + tail
    d37 = decode_afinfo2(af2_v37)
    assert d37["valid"] and d37["format"] == "v3.7" and d37["version"] == 1
    assert d37["active_slot"] == 3 and d37["dram_fp"] == "5" and d37["eye"]["cx"] == 91 and d37["age_ms"] == 14

    # 2. v3.9 E7AT valid S1 + Slot 37 roundtrip
    rec_v39 = pack_v39_record(t_cell_eye=1040, t_cell_win=1015, t_raw_spatial=1000, s37_score=3456, s37_veto_cnt=4)
    af2_v39 = hdr_d0 + rec_v39 + tail
    d39 = decode_afinfo2(af2_v39)
    assert d39["valid"] and d39["format"] == "v3.9-E7AT" and d39["version"] == 2
    assert d39["s1"]["valid"] and d39["s1"]["applied"] and d39["s1"]["ipu_subbox_src_name"] == "EYE"
    assert d39["s1"]["t_cell_eye"] == 1040 and d39["s1"]["t_raw_spatial"] == 1000 and d39["s1"]["delta_eye_raw"] == 40
    assert d39["s37"]["action_name"] == "REFINE_EYE" and d39["s37"]["score_q12"] == 3456 and d39["s37"]["veto_cnt"] == 4

    # 3. v3.9 E7AT sentinel (uninitialized AF_S1_TELEM_VA)
    rec_sent = pack_v39_record(
        t_cell_eye=S1_SENTINEL, t_cell_win=S1_SENTINEL, t_raw_spatial=S1_SENTINEL,
        st_cell_eye=0xFF, s1_flags=0, s1_seq=0,
        s37_action=3 | 0x04 | 0x08 | 0x20, s37_score=S1_SENTINEL,
    )
    dsent = decode_record(rec_sent)
    assert dsent["valid"] and not dsent["s1"]["valid"]
    assert dsent["s1"]["t_cell_eye"] is None and dsent["s1"]["t_cell_eye_raw"] == 0x7FFF
    assert dsent["s1"]["delta_eye_raw"] is None and dsent["s37"]["action_name"] == "VETO"
    assert dsent["s37"]["score_q12"] is None and dsent["s37"]["score_raw"] == 0x7FFF

    # 4. CRC corruption check
    bad = bytearray(af2_v39); bad[24] ^= 0x01
    dbad = decode_afinfo2(bytes(bad))
    assert not dbad["valid"] and not dbad["crc_ok"]

    # 5. Synthetic .JPG & .NEF + ShotInfo 0806 decryption across all 5 AF Area Modes + batch summary + CSV
    mode_cases = [
        ("Single-Point", 0x01, 10, True, 1),
        ("Wide-L",       0x06, 20, True, 2),
        ("Wide-C1",      0x07, 30, True, 1),
        ("Wide-C2",      0x08, 40, False, 3),
        ("Auto-Area",    0x0A, 50, True, 0),
    ]
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        for i, (expected_mode, code, delta, applied, s37_act) in enumerate(mode_cases):
            rec_b = pack_v39_record(
                ring_seq=i + 1,
                t_cell_eye=1000 + delta, t_cell_win=1005, t_raw_spatial=1000,
                s1_flags=0x01 | (0x02 if applied else 0) | (1 << 2),
                s1_seq=i + 1,
                s37_action=s37_act | 0x04 | 0x08 | 0x20,
            )
            af2_b = hdr_d0 + rec_b + tail
            if i % 2 == 0:
                p = tdir / f"DSC_{i:04d}.JPG"
                p.write_bytes(build_synthetic_nikon_jpeg(af2_b, serial=8099999, shutter_count=500 + i, shotinfo_af_code=code))
            else:
                p = tdir / f"DSC_{i:04d}.NEF"
                p.write_bytes(build_synthetic_nikon_tiff(af2_b, serial=8099999, shutter_count=500 + i, shotinfo_af_code=code))
            dec_r = decode_file(p)
            assert dec_r["valid"], dec_r
            assert dec_r["shotinfo"]["decrypted"], dec_r["shotinfo"]
            assert dec_r["af_area_mode"] == expected_mode, (dec_r["af_area_mode"], expected_mode)
            assert dec_r["af_area_mode_source"] == "ShotInfo0806"
            assert dec_r["s1"]["delta_eye_raw"] == delta

        all_rows = [decode_file(f) for f in sorted(tdir.iterdir())]
        summary = compute_grouped_summary(all_rows)
        all_row = [s for s in summary if s["af_area_mode"] == "ALL"][0]
        assert all_row["n_valid"] == 5
        assert abs(all_row["delta_p50"] - 30.0) < 1e-6
        assert abs(all_row["s1_applied_rate"] - 80.0) < 1e-6
        assert abs(all_row["s37_refine_rate"] - 60.0) < 1e-6
        assert abs(all_row["s37_veto_rate"] - 20.0) < 1e-6

        csv_p = tdir / "out.csv"
        write_csv(csv_p, all_rows)
        csv_lines = csv_p.read_text(encoding="utf-8").splitlines()
        assert len(csv_lines) == 6  # header + 5 rows

    print("SELF-TEST PASS (v3.7 + v3.9-E7AT + Sentinel + ShotInfo 0806 + JPG/NEF + Summary/CSV)")
    return 0


def _fmt_opt(val: float | None, fmt: str = "{:.1f}") -> str:
    return "-" if val is None else fmt.format(val)


def print_summary_table(summary_rows: list[dict[str, Any]]) -> None:
    print()
    hdr = (
        f"{'AF_Area_Mode':14s} {'Slot':8s} {'N':4s} {'S1_N':4s} "
        f"{'dEye_P05':9s} {'dEye_P50':9s} {'dEye_P95':9s} "
        f"{'S1_App%':8s} {'S37_Ref%':9s} {'S37_Veto%':9s}"
    )
    print(hdr)
    print("-" * len(hdr))
    for s in summary_rows:
        print(
            f"{s['af_area_mode'][:14]:14s} {s['slot_name'][:8]:8s} "
            f"{s['n_valid']:4d} {s['s1_valid_n']:4d} "
            f"{_fmt_opt(s['delta_p05']):>9s} {_fmt_opt(s['delta_p50']):>9s} {_fmt_opt(s['delta_p95']):>9s} "
            f"{_fmt_opt(s['s1_applied_rate'], '{:.1f}%'):>8s} "
            f"{_fmt_opt(s['s37_refine_rate'], '{:.1f}%'):>9s} "
            f"{_fmt_opt(s['s37_veto_rate'], '{:.1f}%'):>9s}"
        )


def main() -> int:
    ap = argparse.ArgumentParser(description="Decode Z50II COMBO-v3.9 E7AT & v3.7 EXIF Blackbox + ShotInfo 0806")
    ap.add_argument("target", nargs="?", help="NEF/JPG/raw file or directory")
    ap.add_argument("-r", "--recursive", action="store_true", help="Recursively scan directories")
    ap.add_argument("--csv", dest="csv_out", help="Export per-frame decoded telemetry to CSV")
    ap.add_argument("--json", dest="json_out", help="Write decoded JSON report + grouped summary")
    ap.add_argument(
        "--shotinfo-af-offset", type=lambda x: int(x, 0),
        default=DEFAULT_SHOTINFO_0806_AF_OFFSET,
        help=f"Decrypted ShotInfo 0806 byte offset for AF Area Mode (default: 0x{DEFAULT_SHOTINFO_0806_AF_OFFSET:02X})",
    )
    ap.add_argument("--self-test", action="store_true", help="Run built-in v3.7/v3.9/ShotInfo 0806/CSV self-test")
    args = ap.parse_args()

    if args.self_test:
        return self_test()
    if not args.target:
        ap.print_help()
        return 2

    p = Path(args.target)
    exts = {".nef", ".jpg", ".jpeg", ".tif", ".tiff", ".bin", ".af2", ".raw"}
    if p.is_dir():
        it = p.rglob("*") if args.recursive else p.iterdir()
        files = sorted(f for f in it if f.is_file() and f.suffix.lower() in exts)
    else:
        files = [p]

    rows: list[dict[str, Any]] = []
    hdr = (
        f"{'File':22s} {'Ver':4s} {'AF_Mode':12s} {'Slot':6s} {'FP':2s} {'Seq':4s} "
        f"{'S1':3s} {'dEye':6s} {'Src':4s} {'S37':11s} {'Veto':4s} {'Age':5s}"
    )
    print(hdr)
    print("-" * len(hdr))
    for f in files:
        rec = decode_file(f, shotinfo_af_offset=args.shotinfo_af_offset)
        rows.append(rec)
        if not rec.get("valid"):
            print(f"{f.name[:22]:22s} BAD  {rec.get('error', 'invalid')}")
            continue
        ver_s = f"v{rec['version']}"
        mode_s = rec.get("af_area_mode", "-")[:12]
        age_s = "-" if rec.get("age_ms") is None else f"{rec['age_ms']}ms"
        s1 = rec.get("s1")
        s37 = rec.get("s37")
        s1_s = ("ON" if s1["applied"] else "OK") if (s1 and s1["valid"]) else "-"
        deye_s = str(s1["delta_eye_raw"]) if (s1 and s1["delta_eye_raw"] is not None) else "-"
        src_s = s1["ipu_subbox_src_name"] if (s1 and s1["valid"]) else "-"
        s37_s = s37["action_name"] if s37 else "-"
        veto_s = str(s37["veto_cnt"]) if s37 else "-"
        print(
            f"{f.name[:22]:22s} {ver_s:4s} {mode_s:12s} {rec['slot_name']:6s} "
            f"{rec['dram_fp']:2s} {rec['ring_seq']:4d} {s1_s:3s} {deye_s:>6s} "
            f"{src_s:4s} {s37_s:11s} {veto_s:>4s} {age_s:>5s}"
        )

    summary = compute_grouped_summary(rows)
    print_summary_table(summary)

    if args.csv_out:
        write_csv(Path(args.csv_out), rows)
    if args.json_out:
        payload = {"rows": rows, "summary": summary}
        Path(args.json_out).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
