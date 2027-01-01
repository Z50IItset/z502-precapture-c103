#!/usr/bin/env python3
"""Build, statically audit, and emit v43_c_manifest.json for v4.3-C (B1-a)."""
import argparse
import hashlib
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

HERE = Path(__file__).resolve().parent

CAVE_BASE = 0x401CF000
CAVE_END = 0x401D0000
STOCK_CODE_BASE = 0x40160000
STOCK_SHA256 = "824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8"

STOCK_APPC_GETTER_VA = 0x40D54A3C
STOCK_UI_GETTER_VA = 0x403F5150
STOCK_SAVE_REQ_VA = 0x40FE11F8

HOOK_APPC_VA = 0x40D61B14
HOOK_APPC_ORIG = 0x97FFCBCA  # bl 0x40D54A3C
HOOK_UI_VA = 0x4038C794
HOOK_UI_ORIG = 0x9401A26F    # bl 0x403F5150

CACHE_HELPERS = {0x40D305E0, 0x40D305FC, 0x40D306F0, 0x40D3070C}
ALLOWED_EXTERNAL_TARGETS = {STOCK_APPC_GETTER_VA, STOCK_UI_GETTER_VA, STOCK_SAVE_REQ_VA}

CFLAGS = (
    "-std=c11",
    "-Os",
    "-Wall",
    "-Wextra",
    "-Werror",
    "-ffreestanding",
    "-fno-pic",
    "-ffunction-sections",
    "-fdata-sections",
    "-mgeneral-regs-only",
    "-mno-outline-atomics",
    "-ffixed-x18",
    "-fno-stack-protector",
    "-fno-unwind-tables",
    "-fno-asynchronous-unwind-tables",
)


def encode_bl(src_va: int, dst_va: int) -> int:
    delta = dst_va - src_va
    if delta % 4 != 0:
        raise ValueError(f"Unaligned branch delta {delta:#x}")
    imm26 = delta // 4
    if not -(1 << 25) <= imm26 < (1 << 25):
        raise ValueError(f"BL target {dst_va:#x} out of range from {src_va:#x}")
    return 0x94000000 | (imm26 & 0x03FFFFFF)


def decode_bl_target(src_va: int, word: int) -> int:
    if (word >> 26) != 0x25:
        raise ValueError(f"Instruction {word:#010x} at {src_va:#x} is not BL")
    imm26 = word & 0x03FFFFFF
    if imm26 & (1 << 25):
        imm26 -= 1 << 26
    return src_va + imm26 * 4


def audit_elf(elf_bytes: bytes, bin_bytes: bytes, firmware: Path | None) -> dict:
    if not bin_bytes or len(bin_bytes) > (CAVE_END - CAVE_BASE):
        raise ValueError(f"Payload size {len(bin_bytes)} exceeds cave window")
    if elf_bytes[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<HH", elf_bytes, 16) != (2, 183):
        raise ValueError("Expected fixed-address AArch64 ELF")

    shoff = struct.unpack_from("<Q", elf_bytes, 40)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", elf_bytes, 58)
    raw_sections = [
        struct.unpack_from("<IIQQQQIIQQ", elf_bytes, shoff + shentsize * i)
        for i in range(shnum)
    ]
    shstr_off = raw_sections[shstrndx][4]
    shstr_size = raw_sections[shstrndx][5]
    shstrtab = elf_bytes[shstr_off : shstr_off + shstr_size]

    def sec_name(off: int) -> str:
        end = shstrtab.find(b"\0", off)
        return shstrtab[off:end].decode("ascii", "replace")

    text_ranges = [
        (va, va + size)
        for _, _, flags, va, _, size, *_ in raw_sections
        if (flags & 4) and size
    ]
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)

    instructions = 0
    dc_civac_count = 0
    dsb_sy_count = 0
    section_summary = {}

    for name_off, sh_type, flags, va, offset, size, *_ in raw_sections:
        name = sec_name(name_off)
        if not size:
            continue
        if sh_type in (4, 9):
            raise ValueError(f"Relocation section forbidden: {name}")
        if not (flags & 2):  # SHF_ALLOC
            continue
        if flags & 1:  # SHF_WRITE (.data/.bss/.got)
            raise ValueError(f"Writable alloc section forbidden: {name} ({size} B)")
        if not (CAVE_BASE <= va and va + size <= CAVE_END):
            raise ValueError(f"Section {name} [{va:#x}, {va+size:#x}) out of cave")
        sec_bytes = elf_bytes[offset : offset + size]
        if bin_bytes[va - CAVE_BASE : va - CAVE_BASE + size] != sec_bytes:
            raise ValueError(f"ELF section {name} mismatch vs raw bin")
        section_summary[name] = {"va": hex(va), "size": size}
        if not (flags & 4):  # SHF_EXECINSTR
            continue

        decoded = list(md.disasm(sec_bytes, va))
        if sum(insn.size for insn in decoded) != size:
            raise ValueError(f"Undecoded executable bytes in {name}")
        instructions += len(decoded)
        for insn in decoded:
            mn, op = insn.mnemonic, insn.op_str
            if mn.startswith("f") or re.search(r"\b[bhsdqvzp][0-9]+\b", op):
                raise ValueError(f"FP/SIMD forbidden at {insn.address:#x}: {mn} {op}")
            if re.match(r"^(ld(?:a)?x[pr]|st(?:l)?x[pr]|clrex)", mn):
                raise ValueError(f"LL/SC forbidden at {insn.address:#x}: {mn} {op}")
            if re.search(r"\b[xw]18\b", op):
                raise ValueError(f"Reserved x18 forbidden at {insn.address:#x}: {mn} {op}")
            if mn == "dc" and op.startswith("civac"):
                dc_civac_count += 1
            if mn == "dsb" and op == "sy":
                dsb_sy_count += 1
            if mn in {"b", "bl"}:
                target = int(op.removeprefix("#"), 0)
                if target in CACHE_HELPERS:
                    raise ValueError(f"Direct ROM cache helper call at {insn.address:#x} -> {target:#x}")
                in_text = any(s <= target < e for s, e in text_ranges)
                if not in_text and target not in ALLOWED_EXTERNAL_TARGETS:
                    raise ValueError(f"Unexpected branch {insn.address:#x} -> {target:#x}")

    if instructions == 0:
        raise ValueError("No executable instructions found")

    stock_preimage_zero = None
    if firmware is not None and firmware.exists():
        stock = firmware.read_bytes()
        if hashlib.sha256(stock).hexdigest() != STOCK_SHA256:
            raise ValueError("Firmware SHA-256 mismatch")
        pre = stock[CAVE_BASE - STOCK_CODE_BASE : CAVE_END - STOCK_CODE_BASE]
        if pre != bytes(CAVE_END - CAVE_BASE):
            raise ValueError("Cave window is not blank zeros in stock firmware")
        for site_va, expected in ((HOOK_APPC_VA, HOOK_APPC_ORIG), (HOOK_UI_VA, HOOK_UI_ORIG)):
            actual = struct.unpack_from("<I", stock, site_va - STOCK_CODE_BASE)[0]
            if actual != expected:
                raise ValueError(f"Stock word mismatch at {site_va:#x}: {actual:#010x} != {expected:#010x}")
        stock_preimage_zero = True

    return {
        "cave_base": hex(CAVE_BASE),
        "cave_end": hex(CAVE_END),
        "payload_bytes": len(bin_bytes),
        "payload_sha256": hashlib.sha256(bin_bytes).hexdigest(),
        "elf_sha256": hashlib.sha256(elf_bytes).hexdigest(),
        "instructions": instructions,
        "sections": section_summary,
        "data_bytes": 0,
        "bss_bytes": 0,
        "got_bytes": 0,
        "relocs": 0,
        "fp_simd": 0,
        "ll_sc": 0,
        "reserved_x18": 0,
        "direct_rom_cache_calls": 0,
        "dc_civac": dc_civac_count,
        "dsb_sy": dsb_sy_count,
        "stock_preimage_zero": stock_preimage_zero,
    }


def parse_symbols(nm_text: str) -> dict[str, int]:
    syms = {}
    for line in nm_text.splitlines():
        parts = line.split()
        if len(parts) == 3:
            addr, kind, name = parts
            if kind in ("T", "t", "A"):
                syms[name] = int(addr, 16)
    return syms


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "out")
    parser.add_argument("--firmware", type=Path, default=None)
    args = parser.parse_args()

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    assert decode_bl_target(HOOK_APPC_VA, HOOK_APPC_ORIG) == STOCK_APPC_GETTER_VA
    assert decode_bl_target(HOOK_UI_VA, HOOK_UI_ORIG) == STOCK_UI_GETTER_VA

    elf = out / "standby_b1a.elf"
    raw = out / "standby_b1a.bin"
    defsyms = [
        f"-Wl,--defsym,stock_appc_get_setting={STOCK_APPC_GETTER_VA:#x}",
        f"-Wl,--defsym,stock_ui_get_setting={STOCK_UI_GETTER_VA:#x}",
        f"-Wl,--defsym,stock_request_settings_save={STOCK_SAVE_REQ_VA:#x}",
    ]
    cmd = [
        "aarch64-linux-gnu-gcc",
        *CFLAGS,
        "-nostdlib",
        "-static",
        "-no-pie",
        "-Wl,--build-id=none,--gc-sections",
        "-T",
        str(HERE / "standby_b1a.ld"),
        *defsyms,
        str(HERE / "standby_b1a.c"),
        "-o",
        str(elf),
    ]
    subprocess.run(cmd, check=True)
    subprocess.run(["aarch64-linux-gnu-objcopy", "-O", "binary", str(elf), str(raw)], check=True)

    nm_out = subprocess.check_output(["aarch64-linux-gnu-nm", "-n", str(elf)], text=True)
    objdump_out = subprocess.check_output(["aarch64-linux-gnu-objdump", "-d", str(elf)], text=True)
    readelf_out = subprocess.check_output(["aarch64-linux-gnu-readelf", "-SW", "-r", str(elf)], text=True)

    (out / "symbols.txt").write_text(nm_out, encoding="utf-8")
    (out / "disassembly.txt").write_text(objdump_out, encoding="utf-8")
    (out / "sections.txt").write_text(readelf_out, encoding="utf-8")

    syms = parse_symbols(nm_out)
    required_syms = [
        "z502_standby_b1a_hook_appc",
        "z502_standby_b1a_hook_ui",
        "z502_standby_b1a_menu_get",
        "z502_standby_b1a_menu_set",
        "z502_standby_b1a_is_enabled",
    ]
    for s in required_syms:
        if s not in syms:
            raise ValueError(f"Missing required exported symbol: {s}")

    audit = audit_elf(elf.read_bytes(), raw.read_bytes(), args.firmware)
    (out / "static_audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")

    patch_appc_word = encode_bl(HOOK_APPC_VA, syms["z502_standby_b1a_hook_appc"])
    patch_ui_word = encode_bl(HOOK_UI_VA, syms["z502_standby_b1a_hook_ui"])

    imenu_entry = json.loads((HERE / "imenu_entry_r3_4.json").read_text(encoding="utf-8"))
    manifest = {
        "schema": "z50ii-c103-v4.3-c-manifest/1",
        "module": "v4.3-C",
        "feature": "W4-D Phase 2 B1-a Standby Timer Local Read Override",
        "b2_lens_keepawake_included": False,
        "firmware_baseline": {
            "model": "Nikon Z50II",
            "version": "C1.03",
            "binary": "eg2295_0103d0.bi",
            "size_bytes": 80017781,
            "sha256": STOCK_SHA256,
        },
        "cave": {
            "base_va": hex(CAVE_BASE),
            "end_va": hex(CAVE_END),
            "window_bytes": CAVE_END - CAVE_BASE,
            "used_bytes": audit["payload_bytes"],
            "nor_unit_offset": "0x60000",
            "payload_file": "out/standby_b1a.bin",
            "payload_sha256": audit["payload_sha256"],
            "conflict_check_vs_combo_v420_full": {
                "a1_ui_used_range": ["0x401c0000", "0x401c92d8"],
                "headroom_below_cave_bytes": CAVE_BASE - 0x401C92D8,
                "imenu_core_range": ["0x401d8000", "0x401e0000"],
                "fxcore_reserved_range": ["0x408d4000", "0x40ac0000"],
                "overlap_bytes": 0,
            },
        },
        "hooks": [
            {
                "id": "B1A_APPC_TIM_READ",
                "path": "AppC_Tim (0x40D61AC0)",
                "site_va": hex(HOOK_APPC_VA),
                "orig_word": f"0x{HOOK_APPC_ORIG:08X}",
                "orig_disasm": "bl 0x40d54a3c",
                "stock_target_va": hex(STOCK_APPC_GETTER_VA),
                "hook_symbol": "z502_standby_b1a_hook_appc",
                "hook_target_va": hex(syms["z502_standby_b1a_hook_appc"]),
                "patch_word": f"0x{patch_appc_word:08X}",
                "conflict_vs_combo_v420_full": "0/0",
                "conflict_vs_fxcore_58_sites": False,
                "behavior": "Calls stock 0x40D54A3C(w0); returns 12 iff w0 == 0x02001521 and Word4 bit 11 valid & set.",
            },
            {
                "id": "B1A_UI_LENS_READ",
                "path": "UI / Lens-Service Timer (0x4038C790)",
                "site_va": hex(HOOK_UI_VA),
                "orig_word": f"0x{HOOK_UI_ORIG:08X}",
                "orig_disasm": "bl 0x403f5150",
                "stock_target_va": hex(STOCK_UI_GETTER_VA),
                "hook_symbol": "z502_standby_b1a_hook_ui",
                "hook_target_va": hex(syms["z502_standby_b1a_hook_ui"]),
                "patch_word": f"0x{patch_ui_word:08X}",
                "conflict_vs_combo_v420_full": "0/0",
                "conflict_vs_fxcore_58_sites": False,
                "behavior": "Calls stock 0x403F5150(w0); returns 12 iff w0 == 0x02001521 and Word4 bit 11 valid & set.",
            },
        ],
        "persistence": {
            "word_name": "Word4",
            "setting_item_id": "0x0F4B",
            "ram_mirror_va": "0x0A03E6A3D4",
            "stock_save_request_va": hex(STOCK_SAVE_REQ_VA),
            "magic_mask": "0xE000",
            "magic_value": "0xA000",
            "crc8_poly": "0x07",
            "crc8_order": "2-byte payload LE (low byte then high byte)",
            "payload_bit": 3,
            "payload_mask": "0x0008",
            "physical_bit": 11,
            "physical_mask": "0x00000800",
            "default_value": 0,
            "preserved_bits": {
                "stock_byte": "bits [7:0]",
                "bird_af_model": "payload bits [1:0] (physical bits [9:8])",
                "legacy_unused_bit2": "payload bit 2 (physical bit 10)",
            },
        },
        "symbols": {k: hex(syms[k]) for k in required_syms},
        "imenu_wiring": {
            "decoupled_header": "standby_b1a_imenu_ext.h",
            "catalog_fragment": "imenu_entry_r3_4.json",
            "target_mode": "photo",
            "target_slot": "R3[4]",
            "photo_column": 4,
            "explicit_widget_id": "0x2558",
            "icon_id": "0x7023",
            "rects": imenu_entry["rects"],
            "callbacks": {
                "get": {
                    "symbol": "z502_standby_b1a_menu_get",
                    "va": hex(syms["z502_standby_b1a_menu_get"]),
                },
                "set": {
                    "symbol": "z502_standby_b1a_menu_set",
                    "va": hex(syms["z502_standby_b1a_menu_set"]),
                },
            },
            "integration_steps_for_v43_merger": [
                "Append 'standby_b1a' to layouts.photo in v4.3-A imenu/catalog.json (photo count 4 -> 5) and merge item from imenu_entry_r3_4.json.",
                "Update v4.3-A imenu/build_core.py photo tile count assertion from 4 to 5 and pass --defsym for z502_standby_b1a_menu_get / z502_standby_b1a_menu_set from symbols above.",
                "In v4.3-A imenu/probe_photo.c redraw(), use standby_b1a_resolve_icon_widget(mode == IMENU_VIDEO, col) so photo col 4 binds to widget 0x2558 (NOT 0x2554 Video Log).",
                "Do NOT modify video layout (remains 5 tiles: log, gyro, bitrate, orient, lens).",
            ],
        },
        "static_audit": audit,
    }
    (HERE / "v43_c_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"BUILT standby_b1a OK: {audit['payload_bytes']} B, "
        f"{audit['instructions']} insns, "
        f"appc_bl=0x{patch_appc_word:08X}, ui_bl=0x{patch_ui_word:08X}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
