ENTRY(z502_v43_va_matrix_trampoline)

/* Stock C1.03 return & direct-reload targets */
PROVIDE(z502_v43_va_matrix_ret      = 0x402D9438);
PROVIDE(z502_v43_va_curveb_ret      = 0x402D95E0);
PROVIDE(z502_v43_va_dirty_a_clean   = 0x402D5A94);
PROVIDE(z502_v43_va_dirty_a_reload  = 0x402D5AB0);
PROVIDE(z502_v43_va_dirty_b_clean   = 0x402DD134);
PROVIDE(z502_v43_va_dirty_b_reload  = 0x402DD150);

SECTIONS
{
    . = 0x401D5000;

    .text : ALIGN(16) {
        *(.text.trampolines)
        *(.text .text.*)
    }

    .rodata : ALIGN(16) {
        *(.rodata .rodata.*)
    }

    _v43_b_end = .;
    ASSERT(_v43_b_end <= 0x401D8000, "v4.3-B payload exceeds 12 KiB cave 0x401D5000..0x401D7FFF")

    .data : { *(.data .data.*) }
    ASSERT(SIZEOF(.data) == 0, "v4.3-B .data must be empty")

    .bss : { *(.bss .bss.* COMMON) }
    ASSERT(SIZEOF(.bss) == 0, "v4.3-B .bss must be empty")

    .got : { *(.got .got.plt) }
    ASSERT(SIZEOF(.got) == 0, "v4.3-B .got must be empty")

    .plt : { *(.plt .plt.*) }
    ASSERT(SIZEOF(.plt) == 0, "v4.3-B .plt must be empty")

    /DISCARD/ : {
        *(.comment)
        *(.note*)
        *(.eh_frame*)
        *(.ARM.*)
    }
}
