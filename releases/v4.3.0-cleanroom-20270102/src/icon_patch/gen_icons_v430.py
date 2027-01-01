#!/usr/bin/env python3
"""Generate 9 Nikon camera-style anti-aliased 8-bit grayscale PNG icons (64x38) and binary table."""
import importlib.util
import math
import struct
import zlib
from pathlib import Path
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "icons"
ORIG_GEN = Path(r"F:\qwen3.8\nikonea\z50ii_af_upgrade\sessions\c103-v4.1.4-imenu-ui-20261230\gen_icons.py")

ICONS_VA = 0x401DA000
ICON_BASE_ID = 0x7020
ICON_NAMES = ("bird", "raw", "burst", "lens", "log", "gyro", "bitrate", "orient", "standby")

W, H = 64, 38
S = 4
SW, SH = W * S, H * S
WHITE = 255
GRAY = 185


def load_orig():
    spec = importlib.util.spec_from_file_location("orig_gen_icons", ORIG_GEN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def finish(img: Image.Image, name: str) -> bytes:
    small = img.resize((W, H), Image.Resampling.LANCZOS)
    small.save(OUT_DIR / f"{name}.png", optimize=True)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw_rows = bytearray()
    px = small.tobytes()
    for y in range(H):
        raw_rows.append(0)
        raw_rows.extend(px[y * W : (y + 1) * W])
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 0, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def draw_standby():
    """No Standby (Keep Awake): crisp crescent moon inside a bold prohibition circle-slash."""
    im = Image.new("L", (SW, SH), 0)
    d = ImageDraw.Draw(im)
    cx, cy = SW // 2, SH // 2
    r_out = 62
    # Crescent moon centered inside the circle
    mr = 36
    mcx, mcy = cx - 2, cy
    d.ellipse([mcx - mr, mcy - mr, mcx + mr, mcy + mr], fill=GRAY)
    # Carve out inner offset circle to form a bold crescent moon
    d.ellipse([mcx - mr + 22, mcy - mr - 10, mcx + mr + 22, mcy + mr - 10], fill=0)
    # Bold outer prohibition ring
    d.ellipse([cx - r_out, cy - r_out, cx + r_out, cy + r_out], outline=WHITE, width=13)
    # Diagonal slash from top-left to bottom-right with a clean dark halo for contrast over moon
    dx = int(r_out * 0.68)
    dy = int(r_out * 0.68)
    d.line([(cx - dx, cy - dy), (cx + dx, cy + dy)], fill=0, width=26)
    d.line([(cx - dx, cy - dy), (cx + dx, cy + dy)], fill=WHITE, width=13)
    # Re-stroke outer ring so slash joins cleanly
    d.ellipse([cx - r_out, cy - r_out, cx + r_out, cy + r_out], outline=WHITE, width=13)
    return im


def main():
    orig = load_orig()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    drawers = dict(orig.DRAWERS)
    drawers["standby"] = draw_standby
    blob = bytearray(len(ICON_NAMES) * 16)
    for idx, name in enumerate(ICON_NAMES):
        raw = finish(drawers[name](), name)
        assert raw[:8] == b"\x89PNG\r\n\x1a\n"
        va = ICONS_VA + len(blob)
        struct.pack_into("<HHIQ", blob, idx * 16, 0x0100, 0, len(raw), va)
        blob.extend(raw)
        while len(blob) % 8:
            blob.append(0)
        print(f"  [{idx}] {ICON_BASE_ID + idx:#x} {name:8s}: {len(raw):4d} B @ {va:#x}")
    out_bin = OUT_DIR / "icons_blob_v430.bin"
    out_bin.write_bytes(blob)
    print(f"TOTAL icons_blob_v430.bin: {len(blob)} B (budget 8192 B)")
    assert len(blob) <= 0x2000, f"icons_blob_v430.bin too large: {len(blob)}"
    strip = Image.new("L", (len(ICON_NAMES) * 80, 54), 24)
    for idx, name in enumerate(ICON_NAMES):
        ic = Image.open(OUT_DIR / f"{name}.png")
        strip.paste(ic, (idx * 80 + 8, 8))
    strip.save(OUT_DIR / "preview_strip_v430.png")


if __name__ == "__main__":
    main()
