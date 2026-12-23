/* Copyright (C) 2026 Z50IItset
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */
/* hotswap_hooks.S — Z50II C1.03 phase 13 hook-entry stubs (0x401B0000 cave).
 *
 *  hs_key_hook   : replaces 0x40d29c2c (mov w8,#1) at the tail of 0x40d29800 bit0 branch
 *                  after snapshot + diff were updated. Calls hs_tick(); then replays
 *                  the replaced instruction and branches back to 0x40d29c30.
 *  hs_gate_hook  : replaces 0x40c90e40 (stp x19,x30,[sp,#-0x10]!) at the AF submit gate.
 *                  swap_status!=0 -> exact original failure path:
 *                  [x19,#0x30]=0x10000000; w0=0x42170003; x1=x19; br [x19,#0x28]
 *                  else replays original stp/mov x19,x0 and continues at 0x40c90e44.
 *  hs_hud_wrap   : target of the 4 v18 BL sites (0x404241B0/0x404243A8/0x40424594/0x40424740).
 *                  hs_hud_try(view)=1 -> text drawn and return; else tail-bug to 0x401A0000.
 */
    .text
    .arch armv8-a

    .global hs_key_hook
    .type hs_key_hook, %function
hs_key_hook:
    sub sp, sp, #0xb0
    stp x0, x1, [sp, #0x00]
    stp x2, x3, [sp, #0x10]
    stp x4, x5, [sp, #0x20]
    stp x6, x7, [sp, #0x30]
    stp x8, x9, [sp, #0x40]
    stp x10, x11, [sp, #0x50]
    stp x12, x13, [sp, #0x60]
    stp x14, x15, [sp, #0x70]
    stp x16, x17, [sp, #0x80]
    stp x18, x30, [sp, #0x90]
    str x29, [sp, #0xa0]
    bl hs_tick
    ldr x29, [sp, #0xa0]
    ldp x18, x30, [sp, #0x90]
    ldp x16, x17, [sp, #0x80]
    ldp x14, x15, [sp, #0x70]
    ldp x12, x13, [sp, #0x60]
    ldp x10, x11, [sp, #0x50]
    ldp x8, x9, [sp, #0x40]
    ldp x6, x7, [sp, #0x30]
    ldp x4, x5, [sp, #0x20]
    ldp x2, x3, [sp, #0x10]
    ldp x0, x1, [sp, #0x00]
    add sp, sp, #0xb0
    mov w8, #1
    ldr x16, .Lhs_ret_40d29c30
    br x16

    .global hs_gate_hook
    .type hs_gate_hook, %function
hs_gate_hook:
    stp x19, x30, [sp, #-0x10]!
    mov x19, x0
    movz x8, #0xBF90
    movk x8, #0x0340, lsl #16
    movk x8, #0x000A, lsl #32
    ldr w9, [x8, #0]
    movz w16, #0x5348
    movk w16, #0x3437, lsl #16
    cmp w9, w16
    b.ne .Lgate_pass
    ldrb w9, [x8, #6]
    cbnz w9, .Lgate_block
.Lgate_pass:
    ldr x16, .Lhs_ret_40c90e44
    br x16
.Lgate_block:
    mov w8, #0x10000000
    str w8, [x19, #0x30]
    ldr x2, [x19, #0x28]
    mov w0, #3
    movk w0, #0x4217, lsl #16
    mov x1, x19
    ldp x19, x30, [sp], #0x10
    br x2

    .global hs_hud_wrap
    .type hs_hud_wrap, %function
hs_hud_wrap:
    sub sp, sp, #0xb0
    stp x0, x1, [sp, #0x00]
    stp x2, x3, [sp, #0x10]
    stp x4, x5, [sp, #0x20]
    stp x6, x7, [sp, #0x30]
    stp x8, x9, [sp, #0x40]
    stp x10, x11, [sp, #0x50]
    stp x12, x13, [sp, #0x60]
    stp x14, x15, [sp, #0x70]
    stp x16, x17, [sp, #0x80]
    stp x18, x30, [sp, #0x90]
    str x29, [sp, #0xa0]
    bl hs_hud_try
    cbnz w0, .Lhud_handled
    ldr x29, [sp, #0xa0]
    ldp x18, x30, [sp, #0x90]
    ldp x16, x17, [sp, #0x80]
    ldp x14, x15, [sp, #0x70]
    ldp x12, x13, [sp, #0x60]
    ldp x10, x11, [sp, #0x50]
    ldp x8, x9, [sp, #0x40]
    ldp x6, x7, [sp, #0x30]
    ldp x4, x5, [sp, #0x20]
    ldp x2, x3, [sp, #0x10]
    ldp x0, x1, [sp, #0x00]
    add sp, sp, #0xb0
    ldr x16, .Lhs_ret_401a0000
    br x16
.Lhud_handled:
    ldr x29, [sp, #0xa0]
    ldp x18, x30, [sp, #0x90]
    ldp x16, x17, [sp, #0x80]
    ldp x14, x15, [sp, #0x70]
    ldp x12, x13, [sp, #0x60]
    ldp x10, x11, [sp, #0x50]
    ldp x8, x9, [sp, #0x40]
    ldp x6, x7, [sp, #0x30]
    ldp x4, x5, [sp, #0x20]
    ldp x2, x3, [sp, #0x10]
    ldp x0, x1, [sp, #0x00]
    add sp, sp, #0xb0
    ret


    .global hs_draw_text_orig
    .type hs_draw_text_orig, %function
hs_draw_text_orig:
    str x26, [sp, #-0x50]!
    ldr x16, .Lhs_ret_4042b624
    br x16

    .global hs_draw_text_hook
    .type hs_draw_text_hook, %function
hs_draw_text_hook:
    stp x29, x30, [sp, #-0x50]!
    mov x29, sp
    stp x0, x1, [sp, #0x10]
    stp x2, x3, [sp, #0x20]
    str x4, [sp, #0x30]
    mov x0, x3
    add x1, sp, #0x38
    bl hs_draw_pre
    mov x3, x0
    ldp x0, x1, [sp, #0x10]
    ldr x2, [sp, #0x20]
    ldr x4, [sp, #0x30]
    bl hs_draw_text_orig
    ldp x29, x30, [sp], #0x50
    ret

/* ----------------------------------------------------------------------------
 * v3.6-BIRD576-LIVE trampolines (both replace an existing BL; x30 = site+4)
 *   hs_live_tap_hook : site 0x40E65DE8 -> bl 0x40CD9C64 (layer0 enqueue)
 *   hs_b1_hook       : site 0x410C0848 -> bl 0x410DB370 (AF subject packet exit)
 * -------------------------------------------------------------------------- */
    .global hs_live_tap_hook
    .type hs_live_tap_hook, %function
hs_live_tap_hook:
    stp x29, x30, [sp, #-0x50]!
    mov x29, sp
    stp x0, x1, [sp, #0x10]
    stp x2, x3, [sp, #0x20]
    stp x4, x5, [sp, #0x30]
    stp x6, x7, [sp, #0x40]
    bl hs_live_tap_c
    ldp x6, x7, [sp, #0x40]
    ldp x4, x5, [sp, #0x30]
    ldp x2, x3, [sp, #0x20]
    ldp x0, x1, [sp, #0x10]
    ldp x29, x30, [sp], #0x50
    movz x16, #0x9c64
    movk x16, #0x40cd, lsl #16
    br x16

    .global hs_b1_hook
    .type hs_b1_hook, %function
hs_b1_hook:
    stp x29, x30, [sp, #-0x50]!
    mov x29, sp
    stp x0, x1, [sp, #0x10]
    stp x2, x3, [sp, #0x20]
    stp x4, x5, [sp, #0x30]
    stp x6, x7, [sp, #0x40]
    bl hs_b1_apply
    ldp x6, x7, [sp, #0x40]
    ldp x4, x5, [sp, #0x30]
    ldp x2, x3, [sp, #0x20]
    ldp x0, x1, [sp, #0x10]
    ldp x29, x30, [sp], #0x50
    movz x16, #0xb370
    movk x16, #0x410d, lsl #16
    br x16

/* ----------------------------------------------------------------------------
 * v3.7-EXIF-BB trampolines (entered via BL; x30 = site+4)
 *   hs_exif_sitea_hook : site 0x40E98E74 (orig: str w8, [x19, #0x4c])
 *   hs_exif_sitec_hook : site 0x406F5948 (orig: strb w9, [x21, #0x4a])
 * Strictly replays original instruction first, preserves x0..x18, x29, x30 & NZCV.
 * -------------------------------------------------------------------------- */
    .global hs_exif_sitea_hook
    .type hs_exif_sitea_hook, %function
hs_exif_sitea_hook:
    str w8, [x19, #0x4c]
    sub sp, sp, #0xc0
    stp x0, x1, [sp, #0x00]
    stp x2, x3, [sp, #0x10]
    stp x4, x5, [sp, #0x20]
    stp x6, x7, [sp, #0x30]
    stp x8, x9, [sp, #0x40]
    stp x10, x11, [sp, #0x50]
    stp x12, x13, [sp, #0x60]
    stp x14, x15, [sp, #0x70]
    stp x16, x17, [sp, #0x80]
    stp x18, x30, [sp, #0x90]
    mrs x9, nzcv
    stp x29, x9, [sp, #0xa0]
    mov x0, x19
    bl hs_exif_sitea_c
    ldp x29, x9, [sp, #0xa0]
    msr nzcv, x9
    ldp x18, x30, [sp, #0x90]
    ldp x16, x17, [sp, #0x80]
    ldp x14, x15, [sp, #0x70]
    ldp x12, x13, [sp, #0x60]
    ldp x10, x11, [sp, #0x50]
    ldp x8, x9, [sp, #0x40]
    ldp x6, x7, [sp, #0x30]
    ldp x4, x5, [sp, #0x20]
    ldp x2, x3, [sp, #0x10]
    ldp x0, x1, [sp, #0x00]
    add sp, sp, #0xc0
    ret

    .global hs_exif_sitec_hook
    .type hs_exif_sitec_hook, %function
hs_exif_sitec_hook:
    strb w9, [x21, #0x4a]
    sub sp, sp, #0xc0
    stp x0, x1, [sp, #0x00]
    stp x2, x3, [sp, #0x10]
    stp x4, x5, [sp, #0x20]
    stp x6, x7, [sp, #0x30]
    stp x8, x9, [sp, #0x40]
    stp x10, x11, [sp, #0x50]
    stp x12, x13, [sp, #0x60]
    stp x14, x15, [sp, #0x70]
    stp x16, x17, [sp, #0x80]
    stp x18, x30, [sp, #0x90]
    mrs x9, nzcv
    stp x29, x9, [sp, #0xa0]
    mov x0, x21
    mov x1, x22
    bl hs_exif_sitec_c
    ldp x29, x9, [sp, #0xa0]
    msr nzcv, x9
    ldp x18, x30, [sp, #0x90]
    ldp x16, x17, [sp, #0x80]
    ldp x14, x15, [sp, #0x70]
    ldp x12, x13, [sp, #0x60]
    ldp x10, x11, [sp, #0x50]
    ldp x8, x9, [sp, #0x40]
    ldp x6, x7, [sp, #0x30]
    ldp x4, x5, [sp, #0x20]
    ldp x2, x3, [sp, #0x10]
    ldp x0, x1, [sp, #0x00]
    add sp, sp, #0xc0
    ret


    .section .rodata
    .p2align 3
.Lhs_ret_40d29c30: .quad 0x40d29c30
.Lhs_ret_40c90e44: .quad 0x40c90e44
.Lhs_ret_401a0000: .quad 0x401a0000
.Lhs_ret_4042b624: .quad 0x4042b624
