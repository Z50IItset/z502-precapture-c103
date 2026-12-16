/*
 * Copyright (C) 2026 Z50IItset
 * SPDX-License-Identifier: AGPL-3.0-or-later
 *
 * dynappend.S — C1.03 dynamic-area AF (S/M/L) subject-detection display-append stub.
 * Located at 0x401E5DC0 (immediately after SinglePointAF arena 0x401E4000..0x401E5DB0).
 * Replaces 0x40384490 (`ldr w8, [x20, #4]` in dynamic prim handler) with `b 0x401E5DC0`.
 * Input regs: x20=R, x19=out record, x21=group header, w22=current record count.
 * - If R+0x324 (detection count) == 0: replay displaced instruction -> b 0x40384494.
 * - Else: save R+0x14, set R+0x14 = 5, call list builder 0x403845DC(R, count, 7, out),
 *   restore R+0x14, set [x21]=7 (group kind), [x21+0x244]=state-derived subtype
 *   (state 2->1, 3->2, 4->3), and jump common tail 0x40384594.
 */
#include "dynappend_generated.inc"

    .text
    .arch armv8-a
    .global dyn_append_entry
    .type dyn_append_entry, %function
dyn_append_entry:
    ldr w16, [x20, #0x324]
    cbz w16, dyn_orig
    sub sp, sp, #16
    ldr w16, [x20, #0x14]
    str w16, [sp]
    mov w16, #5
    str w16, [x20, #0x14]
    mov x0, x20
    mov w1, w22
    mov w2, #7
    mov x3, x19
    mov w23, #7
    .word DYN_BL_BUILDER
    mov w22, w0
    ldr w16, [sp]
    str w16, [x20, #0x14]
    add sp, sp, #16
    str w23, [x21]
    ldr w16, [x20, #4]
    cmp w16, #3
    b.eq dyn_s2
    cmp w16, #2
    b.eq dyn_s1
    cmp w16, #4
    b.eq dyn_s3
    mov w16, #0
    b dyn_st
dyn_s2:
    mov w16, #2
    b dyn_st
dyn_s1:
    mov w16, #1
    b dyn_st
dyn_s3:
    mov w16, #3
dyn_st:
    str w16, [x21, #0x244]
    .word DYN_B_COMMON_TAIL
dyn_orig:
    ldr w8, [x20, #4]
    .word DYN_B_ORIG_CONT
    .size dyn_append_entry, .-dyn_append_entry
