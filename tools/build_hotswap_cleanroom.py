#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Clean-room builder for Z50II C1.03 Rebootless Bird Hot-Swap `.zplugin`.

Packages the freestanding hot-swap engine (`src/hotswap/`, `0x401B0000`, 3,968 B)
with ZERO `arena_v35.bin` bytes, ZERO embedded third-party `.BIN` model weights,
and ZERO unmodified stock firmware bytes (`coalesce_gap=0`).

Because `hs_hud_wrap` (`0x401B0A08`) delegates idle battery rendering to
`0x401A0000`, this builder pairs the unmodified, Unicorn-verified hot-swap
payload with the clean-room Battery HUD (`v19` by default, or `v18`), and
optionally includes clean-room C15/C30 14-bit RAW Pre-Capture (`V1.1`) in
`--mode cleanroom-3in1`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "tools"))
import build_af_combo as bac
import build_battery_v18 as v18
import build_battery_v19 as v19


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--eg", type=Path, default=None, help="Path to stock Z50II C1.03 eg2295_0103d0.bi")
    ap.add_argument(
        "--mode",
        choices=["batt-hotswap", "cleanroom-3in1"],
        default="batt-hotswap",
        help=(
            "batt-hotswap: Battery HUD + Hot-Swap engine only (default); "
            "cleanroom-3in1: Pre-Capture V1.1 + Battery HUD + Hot-Swap engine"
        ),
    )
    ap.add_argument("--batt", choices=["v18", "v19"], default="v19", help="Battery HUD version (default: v19)")
    ap.add_argument("--out", type=Path, default=PROJECT / "build/hotswap_cleanroom")
    ap.add_argument("--wsl-distro", default="Ubuntu")
    ap.add_argument("--emit-zplugin", type=str, default=None, help="Override output .zplugin filename inside --out")
    args = ap.parse_args()

    hs_cfg = json.loads(bac.DEFAULT_HOTSWAP_MAP.read_text(encoding="utf-8"))
    stock_eg = v18.resolve_eg(args.eg).read_bytes()
    base_va = int(hs_cfg["firmware"]["base"], 16)
    assert len(stock_eg) == hs_cfg["firmware"]["size"], "Stock C1.03 EG size mismatch"
    assert hashlib.sha256(stock_eg).hexdigest() == hs_cfg["firmware"]["sha256"], "Stock C1.03 EG SHA-256 mismatch"

    outdir = args.out.resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    # 1. Clean-room base: Battery HUD (required by hs_hud_wrap -> 0x401A0000) + optional V1.1 Pre-Capture
    if args.mode == "cleanroom-3in1":
        eg = bac.build_v11_v18_base(stock_eg, outdir / "v11_batt_base", args.wsl_distro, batt_version=args.batt)
    else:
        batt_mod = v19 if args.batt == "v19" else v18
        batt_img, _ = batt_mod.build_v18_bytes(stock_eg)
        eg = bytearray(batt_img)

    # 2. Compile & install unmodified, Unicorn-verified hot-swap payload (0x401B0000, 3,968 B)
    hs_dir = outdir / "hotswap"
    hs_dir.mkdir(parents=True, exist_ok=True)
    hs_bytes = bac.compile_hotswap(hs_dir, hs_cfg, args.wsl_distro)
    hs_va = int(hs_cfg["payload"]["va"], 16)
    hs_off = hs_va - base_va
    assert eg[hs_off : hs_off + len(hs_bytes)] == b"\x00" * len(hs_bytes), "HotSwap cave overlap!"
    eg[hs_off : hs_off + len(hs_bytes)] = hs_bytes

    for p in hs_cfg["patches"]:
        va = int(p["va"], 16)
        exp_pre = int(p.get("v18_stage_old_word", p["old_word"]), 16)
        new_w = int(p["new_word"], 16)
        cur = struct.unpack_from("<I", eg, va - base_va)[0]
        assert cur == exp_pre, f"HotSwap preimage mismatch at {hex(va)} ({p['name']}): got {hex(cur)} != {hex(exp_pre)}"
        struct.pack_into("<I", eg, va - base_va, new_w)

    # 3. Clean-room compliance invariants: zero boot prefix change, zero AF arena, zero embedded AI models
    assert eg[:0x40000] == stock_eg[:0x40000], "Boot prefix modified!"
    af_cave_start = 0x401E4000 - base_va
    af_cave_end = 0x401E5E50 - base_va
    assert eg[af_cave_start:af_cave_end] == b"\x00" * (af_cave_end - af_cave_start), "Unexpected bytes in AF cave!"
    for label, off, length in (
        ("PCNNP_740", 0x42220000 - base_va, 0x11C9D4),
        ("PCNNP_744", 0x42340000 - base_va, 0x178EDE),
        ("PCNNP_754", 0x425E0000 - base_va, 0x178276),
    ):
        assert eg[off : off + length] == stock_eg[off : off + length], f"Embedded model modified: {label}"

    # 4. Emit SAPLUGIN v6 .zplugin with coalesce_gap=0 (strictly 0 unmodified stock bytes)
    batt_tag = args.batt.upper()
    if args.emit_zplugin:
        zp_name = args.emit_zplugin
    elif args.mode == "cleanroom-3in1":
        zp_name = f"Z50II-C103-CleanRoom-PreCapV11-Batt{batt_tag}-HotSwap3P-E75.zplugin"
    else:
        zp_name = f"Z50II-C103-CleanRoom-Batt{batt_tag}-HotSwap3P-E75.zplugin"

    zp_bytes, zp_info = bac.build_zplugin_v6(stock_eg, bytes(eg), coalesce_gap=0)
    assert zp_info["literal_bytes"] == zp_info["changed_bytes"], "Non-zero unmodified stock bytes in literals!"

    zp_path = outdir / zp_name
    zp_path.write_bytes(zp_bytes)

    manifest = {
        "schema": "z502-c103-package-manifest/1",
        "generated_by": "tools/build_hotswap_cleanroom.py",
        "version": 1,
        "mode": args.mode,
        "clean_room": True,
        "includes_precap_v11": args.mode == "cleanroom-3in1",
        "battery_hud_version": args.batt,
        "includes_singlepoint_arena": False,
        "includes_embedded_models": False,
        "unmodified_stock_literal_bytes": 0,
        "package": zp_path.name,
        "package_sha256": zp_info["sha256"],
        "installable": True,
        "dryrun": False,
        "region": {
            "file": "eg2295_0103d0.bi",
            "bytes": len(stock_eg),
            "sha256": hs_cfg["firmware"]["sha256"],
        },
        "hotswap": {
            "payload_va": hex(hs_va),
            "payload_bytes": len(hs_bytes),
            "payload_sha256": hashlib.sha256(hs_bytes).hexdigest(),
            "patches": len(hs_cfg["patches"]),
        },
        "records": zp_info["records"],
        "literal_bytes": zp_info["literal_bytes"],
        "changed_bytes": zp_info["changed_bytes"],
        "file_bytes": zp_info["file_bytes"],
        "affected_units": zp_info["affected_units"],
        "touched_64k_units": zp_info["touched_64k_units"],
        "expected_region_sha256": zp_info["expected_region_sha256"],
        "warnings": [],
    }
    Path(str(zp_path) + ".json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
