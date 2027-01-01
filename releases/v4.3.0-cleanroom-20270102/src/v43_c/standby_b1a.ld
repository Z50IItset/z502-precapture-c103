ENTRY(z502_standby_b1a_hook_appc)
SECTIONS {
  . = 0x401CF000;
  .text : {
    KEEP(*(.text.z502_standby_b1a_hook_appc))
    KEEP(*(.text.z502_standby_b1a_hook_ui))
    KEEP(*(.text.z502_standby_b1a_menu_get))
    KEEP(*(.text.z502_standby_b1a_menu_set))
    KEEP(*(.text.z502_standby_b1a_is_enabled))
    *(.text*)
  }
  .rodata : { *(.rodata*) }
  .data : { *(.data*) }
  .bss : { *(.bss*) *(COMMON) }
  .got : { *(.got*) }
  /DISCARD/ : { *(.comment*) *(.note*) *(.eh_frame*) }
}
