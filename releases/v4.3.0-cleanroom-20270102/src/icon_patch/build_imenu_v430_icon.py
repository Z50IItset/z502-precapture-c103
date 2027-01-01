#!/usr/bin/env python3
"""Copy v4.3-A src into icon_patch/src, apply R3[4] custom icon 0x7028 + widget 0x2559, and link in WSL."""
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SESSION = HERE.parent
SESSIONS = SESSION.parent
ORIG_A = SESSIONS / "c103-v4.3-birdaf-v2-imenu-20270101"
V42 = SESSIONS / "c103-v4.2-precap-ext-20261230"
C = SESSIONS / "c103-v4.3-standby-b1a-20270101"

SRC = HERE / "src"
OUT = HERE / "out"
CORE = 0x401E0000
ADAPTER = 0x401E2000
ARENA_SIZE = 0x2000
PREFIX = "aarch64-linux-gnu-"
FLAGS = (
    "-std=c11", "-Os", "-Wall", "-Wextra", "-ffreestanding", "-fno-pic",
    "-mgeneral-regs-only", "-mno-outline-atomics", "-ffixed-x18", "-nostdlib",
    "-fno-stack-protector", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prepare_patched_src():
    if SRC.exists():
        shutil.rmtree(SRC)
    shutil.copytree(ORIG_A / "src", SRC)

    # 1. standby_b1a_imenu_ext.h: icon 0x7023u -> 0x7028u, widget 0x2558u -> 0x2559u
    p_ext = SRC / "standby_b1a_imenu_ext.h"
    txt = p_ext.read_text(encoding="utf-8")
    assert "#define STANDBY_B1A_IMENU_ICON_ID          0x7023u" in txt
    assert "#define STANDBY_B1A_IMENU_WIDGET_ID        0x2558u" in txt
    txt = txt.replace(
        "#define STANDBY_B1A_IMENU_ICON_ID          0x7023u",
        "#define STANDBY_B1A_IMENU_ICON_ID          0x7028u",
        1,
    )
    txt = txt.replace(
        "#define STANDBY_B1A_IMENU_WIDGET_ID        0x2558u",
        "#define STANDBY_B1A_IMENU_WIDGET_ID        0x2559u",
        1,
    )
    p_ext.write_text(txt, encoding="utf-8")

    # 2. imenu_catalog.h: standby_b1a icon_id 0x7023u -> 0x7028u
    p_cat = SRC / "imenu_catalog.h"
    txt = p_cat.read_text(encoding="utf-8")
    old_line = "{ z502_standby_queued_get, z502_standby_queued_set, 2u, 0u, 0x7023u,"
    new_line = "{ z502_standby_queued_get, z502_standby_queued_set, 2u, 0u, 0x7028u,"
    assert old_line in txt
    txt = txt.replace(old_line, new_line, 1)
    p_cat.write_text(txt, encoding="utf-8")

    # 3. probe_photo.c: hide all 10 icon widgets 0x2550..0x2559
    p_probe = SRC / "probe_photo.c"
    txt = p_probe.read_text(encoding="utf-8")
    old_loop = "for (uint32_t i = 0; i < 9u; ++i) {\n        show_widget(list, 0x2550u + i, 0u);"
    new_loop = "for (uint32_t i = 0; i < 10u; ++i) {\n        show_widget(list, 0x2550u + i, 0u);"
    assert old_loop in txt
    txt = txt.replace(old_loop, new_loop, 1)
    p_probe.write_text(txt, encoding="utf-8")

    # 4. probe_photo_entry.S: accept 9 icons (0x7020..0x7028) in all 3 hooks
    p_asm = SRC / "probe_photo_entry.S"
    txt = p_asm.read_text(encoding="utf-8")
    count = txt.count("cmp w8, #8")
    assert count == 3, f"Expected 3 occurrences of cmp w8, #8, got {count}"
    txt = txt.replace("cmp w8, #8", "cmp w8, #9")
    p_asm.write_text(txt, encoding="utf-8")


def defs(symbols):
    return [f"-Wl,--defsym,{name}={va:#x}" for name, va in sorted(symbols.items())]


def run_tool(program, *args):
    return subprocess.check_output([PREFIX + program, *map(str, args)], cwd=HERE)


def link(name, va, entry, inputs, symbols, extra=()):
    ld = OUT / f"{name}.ld"
    ld.write_text(
        f"""
ENTRY({entry})
SECTIONS {{
  . = {va:#x};
  .text : {{ KEEP(*(.text)) *(.text.*) }}
  .rodata : {{ *(.rodata*) }}
  .data : {{ *(.data*) }}
  .bss : {{ *(.bss*) *(COMMON) }}
  .got : {{ *(.got*) }}
  /DISCARD/ : {{ *(.comment*) *(.note*) *(.eh_frame*) }}
  ASSERT(. <= {va + ARENA_SIZE:#x}, "A cave overflow")
}}
""",
        encoding="ascii",
    )
    elf = OUT / f"{name}.elf"
    run_tool(
        "gcc", *FLAGS, "-Werror", "-static", "-no-pie", "-T", ld,
        "-Wl,--build-id=none", *extra, *defs(symbols), *inputs, "-o", elf,
    )
    run_tool("objcopy", "-O", "binary", elf, OUT / f"{name}.bin")
    for suffix, program, options in (
        ("symbols.txt", "nm", ("-n",)),
        ("sections.txt", "readelf", ("-SW", "-r")),
        ("disasm", "objdump", ("-d",)),
    ):
        (OUT / f"{name}.{suffix}").write_bytes(run_tool(program, *options, elf))
    return {
        fields[2]: int(fields[0], 16)
        for line in (OUT / f"{name}.symbols.txt").read_text().splitlines()
        if len(fields := line.split()) == 3
    }


def main():
    prepare_patched_src()
    OUT.mkdir(exist_ok=True)
    required = set(
        re.findall(
            r"^extern (?:uint32_t|void) (\w+)\(",
            (SRC / "imenu_catalog.h").read_text(encoding="utf-8"),
            re.M,
        )
    )
    c_symbols = read_json(C / "v43_c_manifest.json")["symbols"]
    old = {}
    for subdir in ("build-ui", "build-video"):
        old.update(read_json(V42 / subdir / "audit.json")["symbols"])
    core_symbols = {
        name: int(old[name], 0) if isinstance(old[name], str) else old[name]
        for name in required
    }
    core_symbols["z502_standby_b1a_menu_get"] = int(c_symbols["z502_standby_b1a_menu_get"], 0)
    core = link("imenu", CORE, "imenu_update", [SRC / "imenu.c"], core_symbols)

    adapter_symbols = {
        name: core[name]
        for name in (
            "imenu_reset", "imenu_update", "imenu_tile", "imenu_count",
            "z502_bird_model_saved", "v43_word4_save",
        )
    }
    adapter_symbols.update(
        z502_standby_b1a_menu_set=int(c_symbols["z502_standby_b1a_menu_set"], 0),
        a1_stock_periodic=0x401C0000,
        stock_nav_after_prologue=0x404D6164,
        stock_event_after_prologue=0x4045AFE0,
        stock_touch_after_prologue=0x4044B5B8,
        stock_icon_idx_cont=0x40337074,
        stock_icon_val_masked_cont=0x403370DC,
        stock_icon_val_cont=0x40337144,
        v42_hotkey_exit=0x401B30E0,
        v42_birdnp_veto_continue=0x401B5C6C,
        v42_birdnp_veto_skip=0x401B5A40,
    )
    gate = OUT / "hotswap_core.o"
    run_tool(
        "gcc", *FLAGS, "-Werror", "-DV43_A_GATE_ONLY",
        "-ffunction-sections", "-fdata-sections", "-c",
        SRC / "hotswap_core.c", "-o", gate,
    )
    adapter = link(
        "native-adapter",
        ADAPTER,
        "geometry_title_probe",
        [SRC / "probe_photo.c", SRC / "probe_photo_entry.S", SRC / "v43_a_entry.S", gate],
        adapter_symbols,
        ("-Wl,--gc-sections",),
    )

    orig_m = read_json(ORIG_A / "v43_a_manifest.json")
    orig_syms = orig_m["symbols"]["adapter"]
    shifts = {}
    for k, v in orig_syms.items():
        orig_va = int(v, 0) if isinstance(v, str) else v
        new_va = adapter.get(k)
        if new_va != orig_va:
            shifts[k] = {"orig": hex(orig_va), "new": hex(new_va) if new_va is not None else None}

    imenu_bytes = (OUT / "imenu.bin").read_bytes()
    adapter_bytes = (OUT / "native-adapter.bin").read_bytes()
    summary = {
        "imenu_size": len(imenu_bytes),
        "imenu_sha256": sha256_bytes(imenu_bytes),
        "adapter_size": len(adapter_bytes),
        "adapter_sha256": sha256_bytes(adapter_bytes),
        "adapter_symbol_shifts": shifts,
        "adapter_symbols": {k: hex(v) for k, v in sorted(adapter.items())},
    }
    (OUT / "imenu_icon_manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("imenu_size", "imenu_sha256", "adapter_size", "adapter_sha256", "adapter_symbol_shifts")}, indent=2))


if __name__ == "__main__":
    main()
