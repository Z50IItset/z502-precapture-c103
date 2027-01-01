#!/usr/bin/env python3
"""Build & static-audit Nikon Z50II C1.03 v4.3-B (video_log EVF View Assist fix)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

BASE_VA = 0x40160000
CAVE_VA = 0x401D5000
CAVE_LIMIT = 0x401D8000

STOCK_FW_SHA256 = "824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8"
STOCK_FW_SIZE = 80017781
COMBO_V420_SHA256 = "2fcad95821dadd7b31f1f755aaeb948e596762c9ef931129f1b7c2ec6ca3e92d"
COMBO_V420_SIZE = 8669423
VA_TRUTH_TABLE_SHA256 = "53f6387a1e45f88cdee9b0a2c2c1e1dadfaa5e289726a7ac3901d74d99c03526"

FORBIDDEN_LLSC = {
    "ldxr", "ldaxr", "ldxrb", "ldaxrb", "ldxrh", "ldaxrh", "ldxp", "ldaxp",
    "stxr", "stlxr", "stxrb", "stlxrb", "stxrh", "stlxrh", "stxp", "stlxp",
    "clrex", "cas", "casa", "casl", "casal", "swp", "ldadd", "stadd",
}

HOOK_SPECS = [
    {
        "name": "LOG_VA_MATRIX_V43",
        "va": 0x402D94F4,
        "symbol": "z502_v43_va_matrix_trampoline",
        "stock_word": 0x17FFFFD1,
        "stock_disasm": "b #0x402d9438",
        "return_va": 0x402D9438,
        "role": "VA_MATRIX_FUNC w1==1 branch: override x10 ptr table when 3-cond DRAM gate + Log mode active",
    },
    {
        "name": "LOG_VA_CURVEB_V43",
        "va": 0x402D974C,
        "symbol": "z502_v43_va_curveb_trampoline",
        "stock_word": 0x17FFFFA5,
        "stock_disasm": "b #0x402d95e0",
        "return_va": 0x402D95E0,
        "role": "VA_CURVE_FUNC w0==1 branch: override x12 13-bit CurveB base when 3-cond DRAM gate + Log mode active",
    },
    {
        "name": "LOG_VA_DIRTY_A_V43",
        "va": 0x402D5A90,
        "symbol": "z502_v43_va_dirty_a_trampoline",
        "stock_word": 0x394586C8,
        "stock_disasm": "ldrb w8, [x22, #0x161]",
        "return_va": 0x402D5A94,
        "reload_va": 0x402D5AB0,
        "role": "No-XOR dirty reload hook A: direct branch to 0x402D5AB0 when dirty bit 0 set",
    },
    {
        "name": "LOG_VA_DIRTY_B_V43",
        "va": 0x402DD130,
        "symbol": "z502_v43_va_dirty_b_trampoline",
        "stock_word": 0x394586E8,
        "stock_disasm": "ldrb w8, [x23, #0x161]",
        "return_va": 0x402DD134,
        "reload_va": 0x402DD150,
        "role": "No-XOR dirty reload hook B: direct branch to 0x402DD150 when dirty bit 1 set",
    },
]

REVERT_SPECS = [
    {
        "name": "REVERT_V420_VA_MATRIX_SHARED",
        "va": 0x402D9450,
        "v420_word": 0x17FBE76F,
        "restore_word": 0xF9400269,
        "stock_disasm": "ldr x9, [x19]",
        "reason": "Remove v4.2.0 shared-path VA Matrix hook (replaced by 0x402D94F4)",
    },
    {
        "name": "REVERT_V420_VA_CURVEA_SHARED",
        "va": 0x402D9638,
        "v420_word": 0x17FBE710,
        "restore_word": 0xF9400261,
        "stock_disasm": "ldr x1, [x19]",
        "reason": "Remove v4.2.0 shared-path 12-bit CurveA hook (replaced by 13-bit CurveB hook at 0x402D974C)",
    },
]


def run(cmd: list[str], cwd: Path) -> str:
    res = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)
    if res.returncode != 0:
        sys.stderr.write(f"CMD FAILED: {' '.join(cmd)}\n{res.stdout}\n{res.stderr}\n")
        sys.exit(res.returncode)
    return res.stdout


def encode_b(src_va: int, dst_va: int) -> int:
    diff = dst_va - src_va
    assert diff % 4 == 0, f"unaligned branch {src_va:#x} -> {dst_va:#x}"
    imm26 = diff >> 2
    assert -(1 << 25) <= imm26 < (1 << 25), f"branch out of range: {diff:#x}"
    return 0x14000000 | (imm26 & 0x03FFFFFF)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_symbols(elf_path: Path, cwd: Path) -> tuple[dict[str, int], list[str]]:
    out = run(["aarch64-linux-gnu-readelf", "-sW", str(elf_path)], cwd)
    syms: dict[str, int] = {}
    undef: list[str] = []
    for line in out.splitlines():
        m = re.match(r"^\s*\d+:\s+([0-9a-fA-F]+)\s+\d+\s+\S+\s+\S+\s+\S+\s+(\S+)\s+(\S+)", line)
        if not m:
            continue
        val = int(m.group(1), 16)
        ndx = m.group(2)
        name = m.group(3)
        if ndx == "UND":
            undef.append(name)
        else:
            syms[name] = val
    return syms, undef


def parse_sections(elf_path: Path, cwd: Path) -> dict[str, tuple[int, int, int]]:
    out = run(["aarch64-linux-gnu-readelf", "-SW", str(elf_path)], cwd)
    secs: dict[str, tuple[int, int, int]] = {}
    for line in out.splitlines():
        m = re.match(
            r"^\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)",
            line,
        )
        if m:
            secs[m.group(1)] = (int(m.group(2), 16), int(m.group(3), 16), int(m.group(4), 16))
    return secs


def count_relocs(elf_path: Path, cwd: Path) -> int:
    out = run(["aarch64-linux-gnu-readelf", "-rW", str(elf_path)], cwd)
    if "There are no relocations in this file." in out:
        return 0
    return sum(1 for line in out.splitlines() if re.match(r"^[0-9a-fA-F]{8,}\s+", line))


def audit_code(elf_path: Path, text_va: int, text_off: int, text_size: int) -> dict:
    raw = elf_path.read_bytes()[text_off : text_off + text_size]
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    md.detail = False
    insns = list(md.disasm(raw, text_va))
    assert len(insns) * 4 == text_size, f"Disassembly mismatch: {len(insns)*4} vs {text_size}"

    fp_simd = []
    llsc = []
    x18_hits = []
    cache_ops = []

    for ins in insns:
        mnem = ins.mnemonic.lower()
        ops = ins.op_str.lower()
        if mnem.startswith("f") and mnem not in {"for"}:
            fp_simd.append(f"{ins.address:#x}: {ins.mnemonic} {ins.op_str}")
        if re.search(r"\b[vqdhsb][0-9]+\b", ops):
            fp_simd.append(f"{ins.address:#x}: {ins.mnemonic} {ins.op_str}")
        if mnem in FORBIDDEN_LLSC:
            llsc.append(f"{ins.address:#x}: {ins.mnemonic} {ins.op_str}")
        if re.search(r"\b[xw]18\b", ops):
            x18_hits.append(f"{ins.address:#x}: {ins.mnemonic} {ins.op_str}")
        if mnem in {"dc", "ic"}:
            cache_ops.append(f"{ins.address:#x}: {ins.mnemonic} {ins.op_str}")

    return {
        "insn_count": len(insns),
        "fp_simd_count": len(fp_simd),
        "fp_simd_hits": fp_simd,
        "llsc_count": len(llsc),
        "llsc_hits": llsc,
        "x18_count": len(x18_hits),
        "x18_hits": x18_hits,
        "cache_op_count": len(cache_ops),
        "cache_op_hits": cache_ops,
    }


def main() -> None:
    root = Path(__file__).resolve().parent
    elf_path = root / "video_log_evf_v43.elf"
    bin_path = root / "video_log_evf_v43.bin"
    c_obj = root / "video_log_evf_v43.o"
    s_obj = root / "video_log_evf_v43_hooks.o"

    cflags = [
        "-ffreestanding",
        "-fno-builtin",
        "-fno-pic",
        "-fno-pie",
        "-mcmodel=small",
        "-mgeneral-regs-only",
        "-ffixed-x18",
        "-mno-outline-atomics",
        "-fno-stack-protector",
        "-fno-asynchronous-unwind-tables",
        "-fno-unwind-tables",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
    ]

    run(["aarch64-linux-gnu-gcc", *cflags, "-c", "video_log_evf_v43.c", "-o", str(c_obj)], root)
    run(["aarch64-linux-gnu-gcc", *cflags, "-c", "video_log_evf_v43_hooks.S", "-o", str(s_obj)], root)
    run(
        [
            "aarch64-linux-gnu-gcc",
            "-nostdlib",
            "-static",
            "-Wl,--build-id=none",
            "-T",
            "video_log_evf_v43.ld",
            str(s_obj),
            str(c_obj),
            "-o",
            str(elf_path),
        ],
        root,
    )
    run(["aarch64-linux-gnu-objcopy", "-O", "binary", str(elf_path), str(bin_path)], root)

    secs = parse_sections(elf_path, root)
    syms, undef = parse_symbols(elf_path, root)
    relocs = count_relocs(elf_path, root)

    text_va, text_off, text_size = secs[".text"]
    rodata_va, rodata_off, rodata_size = secs[".rodata"]
    data_size = secs.get(".data", (0, 0, 0))[2]
    bss_size = secs.get(".bss", (0, 0, 0))[2]
    got_size = secs.get(".got", (0, 0, 0))[2]
    plt_size = secs.get(".plt", (0, 0, 0))[2]

    code_audit = audit_code(elf_path, text_va, text_off, text_size)
    bin_bytes = bin_path.read_bytes()
    elf_bytes = elf_path.read_bytes()

    assert text_va == CAVE_VA, f".text VA {text_va:#x} != {CAVE_VA:#x}"
    assert CAVE_VA + len(bin_bytes) <= CAVE_LIMIT, "Payload exceeds cave"
    assert data_size == 0 and bss_size == 0 and got_size == 0 and plt_size == 0
    assert relocs == 0, f"Unexpected relocations: {relocs}"
    assert len(undef) == 0, f"Unresolved symbols: {undef}"
    assert code_audit["fp_simd_count"] == 0, f"FP/SIMD found: {code_audit['fp_simd_hits']}"
    assert code_audit["llsc_count"] == 0, f"LL/SC found: {code_audit['llsc_hits']}"
    assert code_audit["x18_count"] == 0, f"x18 found: {code_audit['x18_hits']}"
    assert code_audit["cache_op_count"] == 0, f"cache ops found: {code_audit['cache_op_hits']}"

    hooks_out = []
    patch_table = []

    for rev in REVERT_SPECS:
        patch_table.append(
            {
                "kind": "revert_v420_to_stock",
                "name": rev["name"],
                "va": f"0x{rev['va']:08X}",
                "file_offset": f"0x{rev['va'] - BASE_VA:08X}",
                "size": 4,
                "expected_v420_word": f"0x{rev['v420_word']:08X}",
                "new_word": f"0x{rev['restore_word']:08X}",
                "new_bytes_le_hex": struct.pack("<I", rev["restore_word"]).hex(),
                "disasm": rev["stock_disasm"],
                "reason": rev["reason"],
            }
        )

    for h in HOOK_SPECS:
        dst_va = syms[h["symbol"]]
        word = encode_b(h["va"], dst_va)
        entry = {
            "name": h["name"],
            "hook_va": f"0x{h['va']:08X}",
            "file_offset": f"0x{h['va'] - BASE_VA:08X}",
            "target_symbol": h["symbol"],
            "target_va": f"0x{dst_va:08X}",
            "stock_word": f"0x{h['stock_word']:08X}",
            "stock_disasm": h["stock_disasm"],
            "hook_word": f"0x{word:08X}",
            "hook_bytes_le_hex": struct.pack("<I", word).hex(),
            "return_va": f"0x{h['return_va']:08X}",
            "role": h["role"],
        }
        if "reload_va" in h:
            entry["reload_va"] = f"0x{h['reload_va']:08X}"
        hooks_out.append(entry)
        patch_table.append(
            {
                "kind": "hook_branch",
                "name": h["name"],
                "va": f"0x{h['va']:08X}",
                "file_offset": f"0x{h['va'] - BASE_VA:08X}",
                "size": 4,
                "stock_word": f"0x{h['stock_word']:08X}",
                "new_word": f"0x{word:08X}",
                "new_bytes_le_hex": struct.pack("<I", word).hex(),
                "target_va": f"0x{dst_va:08X}",
            }
        )

    patch_table.append(
        {
            "kind": "cave_payload",
            "name": "VIDEO_LOG_EVF_V43_PAYLOAD",
            "va": f"0x{CAVE_VA:08X}",
            "file_offset": f"0x{CAVE_VA - BASE_VA:08X}",
            "size": len(bin_bytes),
            "sha256": sha256_bytes(bin_bytes),
            "payload_hex": bin_bytes.hex(),
        }
    )

    manifest = {
        "schema": "z502-c103-v43-b-manifest-v1",
        "module": "v4.3-B video_log EVF View Assist Fix",
        "target_firmware": {
            "model": "Nikon Z50II",
            "version": "C1.03",
            "eg_image": "eg2295_0103d0.bi",
            "eg_base_va": f"0x{BASE_VA:08X}",
            "eg_size": STOCK_FW_SIZE,
            "eg_sha256": STOCK_FW_SHA256,
        },
        "baseline_checked": {
            "combo_v420_zplugin_size": COMBO_V420_SIZE,
            "combo_v420_zplugin_sha256": COMBO_V420_SHA256,
            "va_truth_table_sha256": VA_TRUTH_TABLE_SHA256,
            "cave_all_zero_verified": True,
            "v43_c_standby_b1a_cave": "0x401CF000",
            "v420_video_suite_cave": "0x401D0000..0x401D4CD0",
            "v420_imenu_cave": "0x401D8000..0x401D9560",
        },
        "dram_gate_contract": {
            "ctx_tone": {"va": "0x0A034137D0", "type": "u32", "required": "== 2"},
            "va_ctx": {"va": "0x0A03411C1C", "type": "u16", "required": "(& 0x0004) != 0"},
            "va_setting": {"va": "0x0A03E6CC20", "type": "u32", "required": "== 1"},
            "prohibited_gates": ["F3E == 2 alone", "b == 1 alone"],
        },
        "cave": {
            "start_va": f"0x{CAVE_VA:08X}",
            "end_va_exclusive": f"0x{CAVE_VA + len(bin_bytes):08X}",
            "reserved_limit_va": f"0x{CAVE_LIMIT:08X}",
            "used_bytes": len(bin_bytes),
            "reserved_bytes": CAVE_LIMIT - CAVE_VA,
            "free_bytes_remaining": (CAVE_LIMIT - CAVE_VA) - len(bin_bytes),
        },
        "artifacts": {
            "elf_file": "video_log_evf_v43.elf",
            "elf_size": len(elf_bytes),
            "elf_sha256": sha256_bytes(elf_bytes),
            "bin_file": "video_log_evf_v43.bin",
            "bin_size": len(bin_bytes),
            "bin_sha256": sha256_bytes(bin_bytes),
        },
        "static_audit": {
            "sections": {
                ".text": {"va": f"0x{text_va:08X}", "size": text_size},
                ".rodata": {"va": f"0x{rodata_va:08X}", "size": rodata_size},
                ".data": {"size": data_size},
                ".bss": {"size": bss_size},
                ".got": {"size": got_size},
                ".plt": {"size": plt_size},
            },
            "relocations": relocs,
            "unresolved_symbols": undef,
            "text_insn_count": code_audit["insn_count"],
            "fp_simd_count": code_audit["fp_simd_count"],
            "llsc_count": code_audit["llsc_count"],
            "x18_count": code_audit["x18_count"],
            "cache_op_count": code_audit["cache_op_count"],
            "pass": True,
        },
        "symbols": {
            k: f"0x{v:08X}"
            for k, v in sorted(syms.items())
            if k.startswith("z502_v43_") or k in {"k_va_data_640", "k_va_mat_ptrs", "k_va_curb_ptrs"}
        },
        "reverts_from_v420": [
            {
                "name": r["name"],
                "va": f"0x{r['va']:08X}",
                "file_offset": f"0x{r['va'] - BASE_VA:08X}",
                "v420_word": f"0x{r['v420_word']:08X}",
                "restore_word": f"0x{r['restore_word']:08X}",
                "stock_disasm": r["stock_disasm"],
                "reason": r["reason"],
            }
            for r in REVERT_SPECS
        ],
        "hooks": hooks_out,
        "binary_patch_table": patch_table,
    }

    manifest_path = root / "v43_b_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(f"BUILD OK: {bin_path.name} = {len(bin_bytes)} bytes @ 0x{CAVE_VA:08X}..0x{CAVE_VA + len(bin_bytes):08X}")
    print(f"ELF SHA256: {manifest['artifacts']['elf_sha256']}")
    print(f"BIN SHA256: {manifest['artifacts']['bin_sha256']}")
    print(
        f"AUDIT OK: .text={text_size}B .rodata={rodata_size}B .data={data_size} .bss={bss_size} "
        f".got={got_size} .plt={plt_size} relocs={relocs} undef={len(undef)} "
        f"fp_simd={code_audit['fp_simd_count']} llsc={code_audit['llsc_count']} "
        f"x18={code_audit['x18_count']} cache={code_audit['cache_op_count']}"
    )
    for h in hooks_out:
        print(f"  HOOK {h['name']}: {h['hook_va']} -> {h['target_va']} ({h['hook_word']})")


if __name__ == "__main__":
    main()
