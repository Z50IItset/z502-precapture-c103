#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Local-only full `.zplugin` assembler for Nikon Z50II C1.03 v4.1.2.

Legal & Clean-Room Design:
  This script contains ZERO Nikon stock firmware bytes, ZERO third-party `.BIN`
  model weights, and ZERO third-party ELF#2 binaries. Instead, it runs locally
  on the user's own computer to combine:
    1. User's own unpacked official Nikon Z50II C1.03 `eg2295_0103d0.bi`
    2. Official public `CleanRoom-v4.1.2` `.zplugin` (from GitHub Releases)
    3. Optional user-supplied local upstream assets downloaded directly from
       their respective repositories under their own licenses:
       - `--z8-extended`: `YCX81/z8-extended` (Core 2 ELF#2 Slot 36/37 patch;
         recompiles `src/hotswap/` with `HS_CLEANROOM_NO_ELF2=0` for Core 2
         576x384 live fusion + Slot 37 BIRDNP_V2)
       - `--bird-v2`: `PCNNP744_V2.BIN` (High-Recall Bird V2 embedded as ROM
         default at VA `0x423400B0` / file offset `0x21E00B0`)
       - `--e7-models`: `YCX81/expeed7-models` directory (optional embedded
         Animal `740` / Bird `744` / Airplane `754` IPU weights)
       - `--z8-arena`: `South-Bridge/z8-single-point-subject-detection`
         Single-Point / Dynamic-Area AF arena binary

  IMPORTANT: The resulting local full `.zplugin` contains third-party weights
  and/or ELF#2 binaries and MUST NOT be redistributed publicly.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "tools"))
import build_af_combo as bac
import build_v39_2 as v392

BASE_VA = 0x40160000
STOCK_SIZE = 80_017_781
STOCK_SHA256 = "824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8"

# Verified Z50II C1.03 IPU model body offsets in eg2295_0103d0.bi
# (header 0xB0 B preserved; body written at slot + 0xB0)
IPU_SLOTS = {
    "740": (0x20C00B0, 1_165_604),   # Animal (PCNNP_740)
    "744": (0x21E00B0, 1_543_726),   # Bird   (PCNNP_744)
    "754": (0x24800B0, 1_540_550),   # Plane  (PCNNP_754)
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strip_z8m1_header(raw: bytes) -> bytes:
    """Accept either Z8M1-wrapped (64 B header) or raw PCNNP body."""
    return raw[64:] if raw[:4] == b"Z8M1" else raw


def replay_cleanroom(stock_path: Path, cleanroom_pkg: Path) -> bytes:
    with tempfile.TemporaryDirectory() as tmpd:
        applied = Path(tmpd) / "cleanroom_applied.bi"
        cmd = [
            sys.executable,
            str(PROJECT / "tools/zc_sappatch_guard.py"),
            "apply-sim",
            "--pkg", str(cleanroom_pkg),
            "--eg", str(stock_path),
            "--out", str(applied),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Clean-room apply-sim failed:\n{res.stdout}\n{res.stderr}")
        return applied.read_bytes()


def embed_model_body(eg: bytearray, key: str, model_path: Path) -> dict:
    off, expected_len = IPU_SLOTS[key]
    body = strip_z8m1_header(model_path.read_bytes())
    if len(body) != expected_len:
        raise ValueError(
            f"Model {model_path.name} body size {len(body)} != expected {expected_len} for slot {key}"
        )
    eg[off : off + expected_len] = body
    return {
        "slot": key,
        "file": model_path.name,
        "offset": hex(off),
        "va": hex(BASE_VA + off),
        "bytes": expected_len,
        "sha256": sha256_bytes(body),
    }


def apply_e7_models_dir(eg: bytearray, models_dir: Path, bird_variant: str) -> list[dict]:
    """Embed optional Animal (740), Bird (744), Airplane (754) from a local expeed7-models clone."""
    applied: list[dict] = []
    candidates = {
        "740": ["PCNNP740.BIN", "models/PCNNP740.BIN"],
        "744": [
            f"PCNNP744_{bird_variant.upper()}.BIN",
            f"models/PCNNP744_{bird_variant.upper()}.BIN",
            "PCNNP744_V2.BIN",
            "PCNNP744_V4.BIN",
        ],
        "754": ["PCNNP754.BIN", "models/PCNNP754.BIN"],
    }
    for key, rels in candidates.items():
        for rel in rels:
            p = models_dir / rel
            if p.is_file():
                applied.append(embed_model_body(eg, key, p))
                break
    return applied


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--eg", type=Path, required=True,
                    help="Path to your local stock Nikon Z50II C1.03 eg2295_0103d0.bi")
    ap.add_argument("--cleanroom-zplugin", type=Path, required=True,
                    help="Path to official CleanRoom-v4.1.2 .zplugin from GitHub Releases")
    ap.add_argument("--out", type=Path, default=PROJECT / "build/v41_2_local_full",
                    help="Output directory for local full .zplugin")
    ap.add_argument("--wsl-distro", default="Ubuntu",
                    help="WSL distro with aarch64-linux-gnu-gcc-14 (needed only when --z8-extended is used)")
    ap.add_argument("--z8-extended", type=Path, default=None,
                    help="Optional local clone of YCX81/z8-extended (enables Core 2 ELF#2 Slot 36/37)")
    ap.add_argument("--e7-models", type=Path, default=None,
                    help="Optional local directory containing PCNNP740/744/754 .BIN weights")
    ap.add_argument("--bird-variant", default="v2", choices=["v2", "v3", "v4"],
                    help="Bird model variant when using --e7-models (default: v2)")
    ap.add_argument("--bird-v2", type=Path, default=None,
                    help="Optional explicit path to PCNNP744_V2.BIN (overrides 744 slot)")
    ap.add_argument("--z8-arena", type=Path, default=None,
                    help="Optional local Single-Point/Dynamic-Area AF arena_v35.bin")
    ap.add_argument("--emit-zplugin", type=str,
                    default="Z50II-C103-LocalFull-v4.1.2-DO-NOT-REDISTRIBUTE.zplugin",
                    help="Output filename")
    args = ap.parse_args()

    stock_path = args.eg.resolve()
    stock_eg = stock_path.read_bytes()
    if len(stock_eg) != STOCK_SIZE or sha256_bytes(stock_eg) != STOCK_SHA256:
        raise RuntimeError(
            f"Stock Z50II C1.03 EG mismatch (len={len(stock_eg)}, sha={sha256_bytes(stock_eg)})"
        )

    outdir = args.out.resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    # 1. Start from verified CleanRoom-v4.1.2 (all UI, 3-row i-menu, dials, 8-item SNOR persist,
    #    Multi-Log + View Assist, Gyroflow, Bitrate, Orient, EVF Lens HUD, V1.2 Pre-Cap, v19 Batt, PDAF, AF Step1)
    cleanroom_eg = replay_cleanroom(stock_path, args.cleanroom_zplugin.resolve())
    eg = bytearray(cleanroom_eg)

    # 2. Optional Core 2 ELF#2 Slot 36/37 + recompile hotswap cave with HS_CLEANROOM_NO_ELF2=0
    elf2_patched = False
    if args.z8_extended is not None:
        v392.apply_elf2_slot36_37(eg, args.z8_extended.resolve())
        elf2_patched = True

        # Recompile 0x401B0000..0x401C0000 with full Core 2 Slot 36/37 enabled
        hs_bytes, hs_audit = v392.compile_hotswap(outdir, args.wsl_distro, cleanroom_no_elf2=False)
        af_va = (v392.CAVE_START + len(hs_bytes) + 63) & ~63
        af_bytes, af_audit = v392.compile_af_step1(outdir, args.wsl_distro, af_va)
        if af_va + len(af_bytes) > v392.CAVE_END:
            raise RuntimeError("0x401B0000..0x401C0000 cave overflow")
        cave_off = v392.CAVE_START - BASE_VA
        cave_len = v392.CAVE_END - v392.CAVE_START
        eg[cave_off : cave_off + cave_len] = bytes(cave_len)
        pad = af_va - v392.CAVE_START - len(hs_bytes)
        eg[cave_off : cave_off + len(hs_bytes) + pad + len(af_bytes)] = hs_bytes + bytes(pad) + af_bytes

        # Re-link the 11 hotswap hooks + 5 AF hooks to freshly compiled addresses
        for _, va, kind, sym, _, _ in v392.HOTSWAP_HOOKS:
            struct.pack_into("<I", eg, va - BASE_VA, v392.encode_branch(va, hs_audit["symbols"][sym], kind))
        for _, va, kind, sym, _ in v392.AF_STEP1_HOOKS:
            struct.pack_into("<I", eg, va - BASE_VA, v392.encode_branch(va, af_audit["symbols"][sym], kind))

    # 3. Optional local embedded IPU model weights
    embedded_models: list[dict] = []
    if args.e7_models is not None:
        embedded_models.extend(apply_e7_models_dir(eg, args.e7_models.resolve(), args.bird_variant))
    if args.bird_v2 is not None:
        embedded_models = [m for m in embedded_models if m["slot"] != "744"]
        embedded_models.append(embed_model_body(eg, "744", args.bird_v2.resolve()))

    # 4. Optional local Single-Point AF + Dynamic-Area AF (S/M/L) arena (0x401E4000)
    arena_applied = False
    single_point_af_info: dict | None = None
    if args.z8_arena is not None:
        af_map = json.loads(bac.DEFAULT_AF_MAP.read_text(encoding="utf-8"))
        arena_bytes, arena_info = bac.build_relocated_arena(af_map, args.z8_arena.resolve())
        arena_off = int(af_map["memory_layout"]["single_point_arena"]["start"], 16) - BASE_VA
        if any(eg[arena_off : arena_off + len(arena_bytes)]):
            raise RuntimeError("0x401E4000 arena region is not empty — conflict detected!")
        eg[arena_off : arena_off + len(arena_bytes)] = arena_bytes

        # CleanRoom-v4.1.2 baseline: all 16 single_point_patches preimages match 16/16.
        # dynamic_af D4/D5 (0x40ee38ec / 0x40e38e6c) intentionally chain from the
        # single_point mask_5/mask_6 new words, so apply single_point_patches first
        # and the dynamic_af patches in their listed order right after.
        for p in af_map["single_point_patches"]:
            va, old_w, new_w = int(p["va"], 16), int(p["old"], 16), int(p["new"], 16)
            cur = struct.unpack_from("<I", eg, va - BASE_VA)[0]
            if cur != old_w:
                raise RuntimeError(
                    f"single_point_patches preimage mismatch at {hex(va)} ({p.get('note', '')}): "
                    f"got {hex(cur)} != expected {hex(old_w)}"
                )
            struct.pack_into("<I", eg, va - BASE_VA, new_w)

        dyn_dir = outdir / "dynappend"
        dyn_dir.mkdir(parents=True, exist_ok=True)
        dyn_bytes = bac.compile_dynappend(dyn_dir, af_map, args.wsl_distro)
        dyn_off = int(af_map["dynamic_af"]["stub_va"], 16) - BASE_VA
        if any(eg[dyn_off : dyn_off + len(dyn_bytes)]):
            raise RuntimeError("0x401E5DC0 Dynamic-Area AF stub region is not empty — conflict detected!")
        eg[dyn_off : dyn_off + len(dyn_bytes)] = dyn_bytes

        for p in af_map["dynamic_af"]["patches"]:
            va, old_w, new_w = int(p["va"], 16), int(p["old"], 16), int(p["new"], 16)
            cur = struct.unpack_from("<I", eg, va - BASE_VA)[0]
            if cur != old_w:
                raise RuntimeError(
                    f"dynamic_af.patches preimage mismatch at {hex(va)} ({p.get('note', '')}): "
                    f"got {hex(cur)} != expected {hex(old_w)}"
                )
            struct.pack_into("<I", eg, va - BASE_VA, new_w)

        arena_applied = True
        single_point_af_info = {
            "enabled": True,
            "arena_va": arena_info["arena_va"],
            "arena_bytes": arena_info["arena_bytes"],
            "arena_sha256": sha256_bytes(arena_bytes),
            "relocated_branches": arena_info["relocated_branches"],
            "relocated_const64": arena_info["relocated_const64"],
            "struct_offset_patches": arena_info["struct_offset_patches"],
            "patches": len(af_map["single_point_patches"]),
            "dynamic_af": {
                "enabled": True,
                "stub_va": hex(dyn_off + BASE_VA),
                "stub_bytes": len(dyn_bytes),
                "stub_sha256": sha256_bytes(dyn_bytes),
                "patches": len(af_map["dynamic_af"]["patches"]),
            },
        }

    if eg[:0x40000] != cleanroom_eg[:0x40000]:
        raise RuntimeError("Local overlay unexpectedly modified boot prefix!")

    # 5. Emit SAPLUGIN v6 .zplugin and verify apply-sim + revert-sim
    zp_bytes, zp_info = bac.build_zplugin_v6(stock_eg, bytes(eg), coalesce_gap=64)
    zp_path = outdir / args.emit_zplugin
    zp_path.write_bytes(zp_bytes)

    with tempfile.TemporaryDirectory() as tmpd:
        tmp = Path(tmpd)
        applied_p = tmp / "applied.bi"
        reverted_p = tmp / "reverted.bi"
        for subcmd in (
            [sys.executable, str(PROJECT / "tools/zc_sappatch_guard.py"), "apply-sim",
             "--pkg", str(zp_path), "--eg", str(stock_path), "--out", str(applied_p)],
            [sys.executable, str(PROJECT / "tools/zc_sappatch_guard.py"), "revert-sim",
             "--pkg", str(zp_path), "--eg", str(applied_p), "--orig", str(stock_path), "--out", str(reverted_p)],
        ):
            r = subprocess.run(subcmd, capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError(f"zc_sappatch_guard failed:\n{r.stdout}\n{r.stderr}")
        if applied_p.read_bytes() != bytes(eg):
            raise RuntimeError("SAPLUGIN v6 apply-sim output mismatch!")
        if sha256_bytes(reverted_p.read_bytes()) != STOCK_SHA256:
            raise RuntimeError("SAPLUGIN v6 revert-sim failed to restore stock SHA-256!")

    manifest = {
        "schema": "z502-c103-local-full-manifest/1",
        "generated_by": "tools/build_v41_2_full.py",
        "version": "v4.1.2",
        "redistributable": False,
        "notice": "Local self-build only. Do NOT redistribute packages containing third-party model weights or ELF#2.",
        "package": zp_path.name,
        "package_sha256": zp_info["sha256"],
        "file_bytes": zp_info["file_bytes"],
        "records": zp_info["records"],
        "affected_units": zp_info["affected_units"],
        "includes_elf2_core2": elf2_patched,
        "includes_z8_arena": arena_applied,
        "single_point_af": single_point_af_info,
        "embedded_models": embedded_models,
        "apply_sim": "PASS",
        "revert_sim": "PASS",
        "revert_sha256": STOCK_SHA256,
    }
    Path(str(zp_path) + ".json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
