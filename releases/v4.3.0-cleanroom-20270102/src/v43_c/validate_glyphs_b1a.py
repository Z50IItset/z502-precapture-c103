#!/usr/bin/env python3
"""Validate v4.3-C i-Menu R3[4] ZH/EN strings and C1.03 HIF face 2 glyphs.

When --firmware is provided (e.g., on the Windows host with eg2295_0103d0.bi),
directly imports and runs font/validate_c103_glyphs.py against stock face 2.
Without --firmware, validates slot lengths, ASCII/control-char constraints, and
checks every ZH character against the audited C1.03 face 2 glyph set proven in
UI.md and build-imenu-v42/zh-glyph-audit.json.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

PROVEN_FACE2_CHARS = set(
    "不进入待机开关"
    "录制时不能更改拍鸟模型对焦退出快菜单后安全切换标准合联预摄前保留或照片关仅闭双格式长扩展固定秒数上限默认跟随设置张镜头信息显示实距离部视频位角速度据将写入文件嵌另存码率调整的方向按重力指顺针"
    " ()+-./0123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
)


def check_constraints(entry: dict) -> dict[str, str]:
    item = entry["item"]
    zh_map = {}
    count = len(item["en"]["values"])
    if not (2 <= count <= 6) or not isinstance(item["recording_lock"], bool):
        raise ValueError("Invalid option count or recording_lock")
    for loc in ("en", "zh"):
        t = item[loc]
        if len(t["values"]) != count or len(t["details"]) != count:
            raise ValueError(f"Option count mismatch for {loc}")
        strings = {
            "short": t["short"],
            "title": t["title"],
            "help": t["help"],
        }
        strings.update({f"value.{i}": v for i, v in enumerate(t["values"])})
        strings.update({f"detail.{i}": d for i, d in enumerate(t["details"])})
        limit = 48 if loc == "zh" else 50
        enc = "utf-16le" if loc == "zh" else "ascii"
        for k, v in strings.items():
            raw = v.encode(enc)
            if not v or len(raw) > limit or any(ord(c) < 32 for c in v):
                raise ValueError(f"String constraint violation: {loc}.{k}={v!r} ({len(raw)} B > {limit} B)")
            if loc == "zh":
                zh_map[f"{item['id']}.{k}"] = v
    return zh_map


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", type=Path, default=None)
    parser.add_argument("--validator-dir", type=Path, default=None)
    args = parser.parse_args()

    entry = json.loads((HERE / "imenu_entry_r3_4.json").read_text(encoding="utf-8"))
    zh_map = check_constraints(entry)
    catalog_path = HERE / "standby_b1a_zh_catalog.json"
    assert json.loads(catalog_path.read_text(encoding="utf-8")) == zh_map

    if args.firmware is not None and args.firmware.exists():
        vdir = args.validator_dir or (HERE.parent / "c103-v4.2-precap-ext-20261230/font")
        sys.path.insert(0, str(vdir))
        from validate_c103_glyphs import missing_glyphs, read_stock_font

        glyphs = read_stock_font(args.firmware)
        missing = missing_glyphs(zh_map, glyphs)
        if missing:
            raise SystemExit(f"Missing face 2 glyphs: {missing}")
        mode = "direct_firmware_face2"
        glyph_details = {ch: glyphs[ord(ch)].glyph_id for ch in sorted(set("".join(zh_map.values())))}
    else:
        missing = {}
        for k, s in zh_map.items():
            bad = [c for c in s if c not in PROVEN_FACE2_CHARS]
            if bad:
                missing[k] = bad
        if missing:
            raise SystemExit(f"Unproven face 2 characters: {missing}")
        mode = "cross_checked_against_audited_c103_face2_set"
        glyph_details = None

    report = {
        "status": "PASS",
        "mode": mode,
        "zh_strings": zh_map,
        "distinct_zh_chars": len(set("".join(zh_map.values()))),
        "glyph_ids": glyph_details,
    }
    (HERE / "out").mkdir(exist_ok=True)
    (HERE / "out/glyph_audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"GLYPH AUDIT PASS ({mode}): {len(zh_map)} zh strings, {report['distinct_zh_chars']} distinct chars")
    return 0


if __name__ == "__main__":
    sys.exit(main())
