#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Clean-room builder for Z50II C1.03 EXPEED 7 PDAF Optimization `.zplugin` (v1.4).

Applies 7 surgical ARM64 instruction adjustments (28 bytes total, 1 NOR unit)
targeting the 4 structural bird-AF PDAF weaknesses documented by Tony-Liu217:
  1. col_span 3..4 moved out of bare MIN into native PairClu (0x40E0CEB0)
  2. col_span >= 3 full-width PairClu (prevents P33 background pull on wide boxes)
  3. Vertical eye height floor relaxed from #0xC0 (192) to #0x60 (96)
  4. Eye-vs-head consistency gate relaxed 2x (0x15E00 -> 0x2BC00)

Modes:
  - pdaf-only      : Standalone 28-byte clean-room PDAF patch (1 NOR unit)
  - cleanroom-4in1 : PreCap V1.1 + Battery HUD (v19/v18) + HotSwap3P + PDAF Full-Width
                     (strictly 0 unmodified stock bytes, 0 embedded models, 0 upstream binaries)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "tools"))
import build_af_combo as bac
import build_battery_v18 as v18
import build_battery_v19 as v19

DEFAULT_PDAF_MAP = PROJECT / "config" / "c103-exif-pdaf-map.json"


def apply_pdaf_patches(img: bytearray, stock_eg: bytes, cfg: dict) -> list[dict]:
    base_va = int(cfg["firmware"]["base"], 16)
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    applied = []
    for p in cfg["pdaf_fullwidth_patches"]:
        va = int(p["va"], 16)
        old_w = int(p["old_word"], 16)
        new_w = int(p["new_word"], 16)
        off = va - base_va
        cur = struct.unpack_from("<I", img, off)[0]
        stk = struct.unpack_from("<I", stock_eg, off)[0]
        assert cur == old_w and stk == old_w, (
            f"PDAF preimage mismatch at {hex(va)} ({p['id']}): cur={hex(cur)} stk={hex(stk)} exp={hex(old_w)}"
        )
        ins = list(md.disasm(struct.pack("<I", new_w), va))
        assert len(ins) == 1, f"Failed to decode {hex(new_w)} at {hex(va)}"
        dis = f"{ins[0].mnemonic} {ins[0].op_str}".strip()
        assert dis == p["new_disasm"], f"{p['id']}: decoded '{dis}' != '{p['new_disasm']}'"
        struct.pack_into("<I", img, off, new_w)
        applied.append({"id": p["id"], "va": hex(va), "old": hex(old_w), "new": hex(new_w), "disasm": dis})
    return applied


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--eg", type=Path, default=None, help="Path to stock Z50II C1.03 eg2295_0103d0.bi")
    ap.add_argument(
        "--mode",
        choices=["pdaf-only", "cleanroom-4in1"],
        default="pdaf-only",
        help="pdaf-only: 7-word standalone PDAF patch; cleanroom-4in1: PreCapV11 + BattV19 + HotSwap3P + PDAF",
    )
    ap.add_argument("--batt", choices=["v18", "v19"], default="v19", help="Battery HUD version for 4in1 (default: v19)")
    ap.add_argument("--out", type=Path, default=PROJECT / "build/pdaf_cleanroom")
    ap.add_argument("--wsl-distro", default="Ubuntu")
    ap.add_argument("--emit-zplugin", type=str, default=None)
    args = ap.parse_args()

    cfg = json.loads(DEFAULT_PDAF_MAP.read_text(encoding="utf-8"))
    stock_eg = v18.resolve_eg(args.eg).read_bytes()
    base_va = int(cfg["firmware"]["base"], 16)
    assert len(stock_eg) == cfg["firmware"]["size"], "Stock C1.03 EG size mismatch"
    assert hashlib.sha256(stock_eg).hexdigest() == cfg["firmware"]["sha256"], "Stock C1.03 EG SHA-256 mismatch"

    outdir = args.out.resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    if args.mode == "pdaf-only":
        eg = bytearray(stock_eg)
    else:
        hs_cfg = json.loads(bac.DEFAULT_HOTSWAP_MAP.read_text(encoding="utf-8"))
        eg = bac.build_v11_v18_base(stock_eg, outdir / "v11_batt_base", args.wsl_distro, batt_version=args.batt)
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
            assert cur == exp_pre, f"HotSwap preimage mismatch at {hex(va)} ({p['name']})"
            struct.pack_into("<I", eg, va - base_va, new_w)

    applied_pdaf = apply_pdaf_patches(eg, stock_eg, cfg)

    # Clean-room invariants: 0 boot prefix changes, 0 AF arena, 0 embedded AI models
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

    batt_tag = args.batt.upper()
    if args.emit_zplugin:
        zp_name = args.emit_zplugin
    elif args.mode == "pdaf-only":
        zp_name = "Z50II-C103-CleanRoom-PdafFullWidth-v1.4.zplugin"
    else:
        zp_name = f"Z50II-C103-CleanRoom-PreCapV11-Batt{batt_tag}-HotSwap3P-PdafFullWidth-v1.4.zplugin"

    zp_bytes, zp_info = bac.build_zplugin_v6(stock_eg, bytes(eg), coalesce_gap=0)
    assert zp_info["literal_bytes"] == zp_info["changed_bytes"], "Non-zero unmodified stock bytes in literals!"

    zp_path = outdir / zp_name
    zp_path.write_bytes(zp_bytes)

    manifest = {
        "schema": "z502-c103-package-manifest/1",
        "generated_by": "tools/build_pdaf_opt.py",
        "version": "1.4",
        "mode": args.mode,
        "clean_room": True,
        "includes_precap_v11": args.mode == "cleanroom-4in1",
        "battery_hud_version": args.batt if args.mode == "cleanroom-4in1" else None,
        "includes_hotswap3p": args.mode == "cleanroom-4in1",
        "includes_pdaf_fullwidth": True,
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
            "sha256": cfg["firmware"]["sha256"],
        },
        "pdaf_patches": applied_pdaf,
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
