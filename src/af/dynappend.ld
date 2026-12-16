/*
 * Copyright (C) 2026 Z50IItset
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */
OUTPUT_ARCH(aarch64)
ENTRY(dyn_append_entry)
SECTIONS {
  . = DYN_BASE;
  .text : ALIGN(4) { KEEP(*(.text.dyn)) *(.text*) }
  .rodata : ALIGN(8) { *(.rodata*) }
  .data : ALIGN(8) { *(.data*) }
  .bss (NOLOAD) : ALIGN(8) { *(.bss*) *(COMMON) }
  .got : ALIGN(8) { *(.got*) *(.got.plt*) }
  /DISCARD/ : { *(.comment*) *(.note*) *(.eh_frame*) *(.eh_frame_hdr*) }
}
