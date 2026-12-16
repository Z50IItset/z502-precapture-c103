#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fail-closed wrapper around ZFlashCore's mksappatch for the Z50II C1.03 EG.

Why this exists
---------------
`host/mksappatch.py` has no `("z50ii","nor-eg")` catalog entry: `resolve_extent`
then falls back to a 128 KiB NOR unit size for unknown models, while the device
side (`payload/patch_regions.c`) still carries a provisional 64 KiB unit. Any
package built that way reports affected erase units from a guessed geometry.

This wrapper therefore

  1. injects the Z50II C1.03 extent from an explicit, auditable geometry file
     instead of ever letting the unknown-model fallback run;
  2. refuses to emit an installable `.zplugin` until the geometry file is a
     device-evidence record (unit size observed on hardware, SAPP boot verified,
     evidence digest recorded);
  3. allows a clearly-labelled rehearsal package (`.zplugin.dryrun`) whose
     sidecar manifest says `installable: false`;
  4. provides `apply-sim` / `revert-sim`, which replay the v6 records against a
     byte copy and re-check the full-region SHA-256 in both directions;
  5. never overwrites an existing output.

Exit codes: 0 ok, 2 refused by a gate, 1 usage/IO/verification error.
"""
import argparse
import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
ZC_HOST = PROJECT.parent / "ZFlashCore-main/host"
VERSION = 1  # no key material is read or written by this tool

NOR_EG_BASE = 0x160000
Z50II_FW_VERSION = 0x00010003  # C1.03


def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def die(code, msg):
    print(f"REFUSED: {msg}" if code == 2 else f"ERROR: {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_mksappatch():
    src = ZC_HOST / "mksappatch.py"
    if not src.is_file():
        die(1, f"mksappatch.py not found at {src}")
    spec = importlib.util.spec_from_file_location("zc_mksappatch", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_geometry(path):
    """Read and structurally validate a geometry record. No defaults are assumed."""
    data = json.loads(path.read_text(encoding="utf-8"))
    required = ("schema", "model", "firmware", "region", "extent_base", "extent_length",
                "unit_size", "unit_size_class", "evidence")
    missing = [k for k in required if k not in data]
    if missing:
        die(2, f"geometry file missing fields: {', '.join(missing)}")
    if data["model"] != "Z50II":
        die(2, f"geometry model {data['model']!r} != 'Z50II'")
    if data["firmware"] != "C1.03":
        die(2, f"geometry firmware {data['firmware']!r} != 'C1.03'")
    if data["region"] != "nor-eg":
        die(2, "this wrapper only supports region 'nor-eg'")
    if not isinstance(data["unit_size"], int) or data["unit_size"] not in (0x10000, 0x20000):
        die(2, f"unit_size {data['unit_size']!r} must be 0x10000 or 0x20000 (integers only)")
    klass = data["unit_size_class"]
    if klass not in ("device-evidence", "synthetic-dryrun"):
        die(2, f"unit_size_class {klass!r} must be 'device-evidence' or 'synthetic-dryrun'")
    ev = data["evidence"]
    if not isinstance(ev, dict):
        die(2, "geometry.evidence must be an object")
    if klass == "device-evidence":
        for k in ("captured_at", "sapp_boot_verified", "nor_id_read", "transcript_sha256"):
            if k not in ev:
                die(2, f"device-evidence geometry missing evidence.{k}")
        if ev["sapp_boot_verified"] is not True:
            die(2, "geometry.evidence.sapp_boot_verified is not true")
        if ev["nor_id_read"] is not True:
            die(2, "geometry.evidence.nor_id_read is not true")
        if not (isinstance(ev["transcript_sha256"], str) and len(ev["transcript_sha256"]) == 64):
            die(2, "geometry.evidence.transcript_sha256 must be a 64-hex digest")
    else:
        if ev.get("synthetic") is not True:
            die(2, "synthetic-dryrun geometry must set evidence.synthetic = true")
    return data


def install_extent(mod, geo, length):
    """Replace the unknown-model fallback with the explicit extent, and pin C1.03."""
    from types import SimpleNamespace
    if (geo["extent_base"], geo["extent_length"]) != (NOR_EG_BASE, length):
        die(2, f"geometry extent {geo['extent_base']:#x}/{geo['extent_length']:,} does not match "
               f"the supplied region ({NOR_EG_BASE:#x}/{length:,})")
    extent = mod.Extent(geo["extent_base"], geo["extent_length"], geo["unit_size"], "NOR units")
    mod.EXTENTS[("z50ii", "nor-eg")] = extent
    mod.FW_VERSIONS["z50ii"] = Z50II_FW_VERSION
    return extent


def cmd_check_geometry(args):
    geo = load_geometry(args.geometry)
    length = Path(args.eg).stat().st_size
    digest = sha256_file(Path(args.eg))
    if args.eg_sha256 and digest != args.eg_sha256.lower():
        die(1, "EG digest mismatch")
    mod = load_mksappatch()
    pre = mod.resolve_extent("z50ii", "nor-eg", length)   # documented hazard: 0x20000 fallback
    extent = install_extent(mod, geo, length)
    post = mod.resolve_extent("z50ii", "nor-eg", length)
    print(json.dumps({
        "geometry": args.geometry.name,
        "geometry_sha256": sha256_file(Path(args.geometry)),
        "eg_sha256": digest,
        "unit_size": extent.unit_size,
        "unit_size_class": geo["unit_size_class"],
        "resolved_extent": [hex(extent.base), extent.length, hex(extent.unit_size)],
        "stock_tool_extent_before_injection": [hex(pre.base), pre.length, hex(pre.unit_size)],
        "extent_after_injection": [hex(post.base), post.length, hex(post.unit_size)],
        "installable_allowed": geo["unit_size_class"] == "device-evidence",
    }, indent=1))
    return 0


def cmd_package(args):
    geo = load_geometry(args.geometry)
    orig_path, patched_path = Path(args.orig), Path(args.patched)
    original = orig_path.read_bytes()
    patched = patched_path.read_bytes()
    if len(original) != len(patched):
        die(2, "original and patched region differ in length")
    orig_sha = hashlib.sha256(original).hexdigest()
    if args.eg_sha256 and orig_sha != args.eg_sha256.lower():
        die(1, "original EG digest mismatch")
    if args.patched_sha256:
        if hashlib.sha256(patched).hexdigest() != args.patched_sha256.lower():
            die(1, "patched region digest mismatch")
    changed = sum(1 for a, b in zip(original, patched) if a != b)
    if changed == 0:
        die(2, "no changed bytes: refusing to build an empty patch")

    dryrun = geo["unit_size_class"] == "synthetic-dryrun" or args.dryrun
    if geo["unit_size_class"] != "device-evidence" and not args.dryrun:
        die(2, "geometry is not device-evidence; pass --dryrun to produce a rehearsal package only")
    out = Path(args.out)
    if dryrun and not out.name.endswith(".zplugin.dryrun"):
        die(2, f"rehearsal output must end with '.zplugin.dryrun' (got {out.name!r})")
    if not dryrun and out.name.endswith(".dryrun"):
        die(2, "device-evidence geometry must not produce a rehearsal-named output")
    if out.exists():
        die(2, f"refusing to overwrite existing output {out}")

    mod = load_mksappatch()
    extent = install_extent(mod, geo, len(original))
    summary = mod.build_verified(out, "z50ii", "nor-eg", bytes(32), original, patched,
                                 fw_version=Z50II_FW_VERSION)
    manifest = {
        "schema": "z502-c103-package-manifest/1",
        "generated_by": "tools/zc_sappatch_guard.py",
        "version": VERSION,
        "package": out.name,
        "package_sha256": sha256_file(out),
        "installable": not dryrun,
        "dryrun": dryrun,
        "geometry": {
            "file": str(args.geometry),
            "sha256": sha256_file(args.geometry),
            "unit_size": geo["unit_size"],
            "unit_size_class": geo["unit_size_class"],
        },
        "region": {"file": str(orig_path), "bytes": len(original), "sha256": orig_sha},
        "patched": {"file": str(patched_path), "bytes": len(patched),
                    "sha256": hashlib.sha256(patched).hexdigest(), "changed_bytes": changed},
        "records": summary.records,
        "literal_bytes": summary.literal_bytes,
        "file_bytes": summary.file_size,
        "affected_units": sorted(summary.units),
        "expected_region_sha256": summary.expected_hash.hex(),
        "warnings": ([] if not dryrun else
                     ["rehearsal only: unit size was NOT read from hardware",
                      "do not install: this file exists to exercise apply/revert only"]),
    }
    side = Path(str(out) + ".json")
    if side.exists():
        die(2, f"refusing to overwrite existing manifest {side}")
    side.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(json.dumps(manifest, indent=1))
    return 0


def _read_records(pkg):
    header = pkg.read_bytes()
    HEADER_SIZE, RECORD_SIZE = 256, 32
    import struct
    (magic, version, hs, rs, reserved, count, region_id, fw, flags,
     vendor_raw, model_raw, length, rec_off, data_off, file_len, _pkg,
     old_hash, exp_hash, body_hash) = struct.unpack_from("<8s4H4I32s32s4Q32s32s32s32s", header)
    if magic != b"ZPLUGIN\0" or version != 6 or hs != HEADER_SIZE or rs != RECORD_SIZE:
        die(1, "not a v6 .zplugin")
    if hashlib.sha256(header[HEADER_SIZE:]).digest() != body_hash:
        die(1, "package body digest mismatch")
    records = []
    for i in range(count):
        target, size, start, data_at, pre, post = struct.unpack_from("<IIQQII", header, rec_off + i * RECORD_SIZE)
        if target != region_id or size == 0:
            die(1, f"record {i}: bad target/size")
        records.append({"start": start, "size": size, "data_at": data_at, "pre": pre, "post": post})
    return header, records, {"firmware": fw, "region": region_id, "length": length,
                             "old_sha256": old_hash, "expected_sha256": exp_hash}


def _apply(buf, blob, records, direction):
    import zlib
    order = records if direction == "apply" else list(reversed(records))
    for i, r in enumerate(order):
        s, e = r["start"], r["start"] + r["size"]
        if e > len(buf):
            die(1, f"record at {s:#x}: outside region")
        current = zlib.crc32(buf[s:e]) & 0xFFFFFFFF
        want = r["pre"] if direction == "apply" else r["post"]
        if current != want:
            die(1, f"{direction} record at {s:#x}: CRC32 mismatch (region is not in the expected state)")
        buf[s:e] = blob[r["data_at"]:r["data_at"] + r["size"]]
    return buf


def cmd_apply_sim(args):
    pkg = Path(args.pkg)
    blob = pkg.read_bytes()
    _h, records, meta = _read_records(pkg)
    if meta["firmware"] != Z50II_FW_VERSION:
        die(2, f"package firmware {meta['firmware']:#010x} != {Z50II_FW_VERSION:#010x}")
    base = Path(args.eg).read_bytes()
    if len(base) != meta["length"]:
        die(2, "region length differs from package header")
    if hashlib.sha256(base).digest() != meta["old_sha256"]:
        die(2, "supplied region SHA-256 differs from package preimage digest")
    out = Path(args.out)
    if out.exists():
        die(2, f"refusing to overwrite {out}")
    buf = bytearray(base)
    _apply(buf, blob, records, "apply")
    got = hashlib.sha256(bytes(buf)).hexdigest()
    if hashlib.sha256(bytes(buf)).digest() != meta["expected_sha256"]:
        die(1, "applied region SHA-256 != package expected digest")
    out.write_bytes(bytes(buf))
    print(json.dumps({"applied": out.name, "sha256": got, "records": len(records),
                      "matches_header_expected": True}, indent=1))
    return 0


def cmd_revert_sim(args):
    """Restore from the trusted original region and prove the preimage CRCs.

    A v6 file stores only replacement literals plus the preimage CRC32, so a
    revert cannot be replayed from the package alone: the original installed
    region is required and is verified against every record's preimage CRC.
    """
    import zlib
    pkg = Path(args.pkg)
    _h, records, meta = _read_records(pkg)
    original = Path(args.orig).read_bytes()
    current = Path(args.eg).read_bytes()
    out = Path(args.out)
    if out.exists():
        die(2, f"refusing to overwrite {out}")
    if len(original) != len(current) or len(original) != meta["length"]:
        die(2, "region length mismatch")
    if hashlib.sha256(current).digest() != meta["expected_sha256"]:
        die(2, "supplied region SHA-256 differs from the patched-state digest")
    if hashlib.sha256(original).digest() != meta["old_sha256"]:
        die(2, "supplied original region SHA-256 differs from the package preimage digest")
    buf = bytearray(current)
    for i, r in enumerate(records):
        s0, e0 = r["start"], r["start"] + r["size"]
        if (zlib.crc32(bytes(buf[s0:e0])) & 0xFFFFFFFF) != r["post"]:
            die(1, f"revert record {i} at {s0:#x}: patched-state CRC32 mismatch")
        if (zlib.crc32(original[s0:e0]) & 0xFFFFFFFF) != r["pre"]:
            die(1, f"revert record {i} at {s0:#x}: original preimage CRC32 mismatch")
        buf[s0:e0] = original[s0:e0]
    got = hashlib.sha256(bytes(buf)).hexdigest()
    if hashlib.sha256(bytes(buf)).digest() != meta["old_sha256"]:
        die(1, "restored region SHA-256 != original region digest")
    out.write_bytes(bytes(buf))
    print(json.dumps({"restored": out.name, "records": len(records),
                      "matches_original": True, "sha256": got}, indent=1))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("check-geometry", help="validate a geometry record and show injected extent")
    g.add_argument("--geometry", type=Path, required=True)
    g.add_argument("--eg", type=Path, required=True)
    g.add_argument("--eg-sha256")
    g.set_defaults(func=cmd_check_geometry)

    p = sub.add_parser("package", help="build a v6 file (refuses without device geometry)")
    p.add_argument("--geometry", type=Path, required=True)
    p.add_argument("--orig", type=Path, required=True)
    p.add_argument("--patched", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--eg-sha256")
    p.add_argument("--patched-sha256")
    p.add_argument("--dryrun", action="store_true", help="rehearsal package (.zplugin.dryrun)")
    p.set_defaults(func=cmd_package)

    a = sub.add_parser("apply-sim", help="replay records onto a copy and check the full SHA-256")
    a.add_argument("--pkg", type=Path, required=True)
    a.add_argument("--eg", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.set_defaults(func=cmd_apply_sim)

    r = sub.add_parser("revert-sim", help="replay preimages in reverse order and check the full SHA-256")
    r.add_argument("--pkg", type=Path, required=True)
    r.add_argument("--eg", type=Path, required=True, help="currently installed (patched) region")
    r.add_argument("--orig", type=Path, required=True, help="trusted original installed region")
    r.add_argument("--out", type=Path, required=True)
    r.set_defaults(func=cmd_revert_sim)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
