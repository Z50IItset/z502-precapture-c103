/*
 * Copyright (C) 2026 Z50IItset
 * SPDX-License-Identifier: AGPL-3.0-or-later
 *
 * C1.03 A2 table-free functional wrappers.
 * A2_ENABLE==0: byte-for-byte passthrough (same as Phase B-1).
 * A2_ENABLE==1: 5-role table-free logic.
 * A2_PRE_COUNT==1: optional experimental V1.2 a2_pre_count wrapper.
 * CALL_THUNK: save x1..x17 + NZCV; -ffixed-x18; ABI x19..x30 by callee.
 */
#include "a2_generated.inc"

.section .text.a2,"ax",%progbits
.balign 4

#if A2_ENABLE == 1

.macro THUNK_ENTER
    sub sp, sp, #0x180
    stp x1, x2, [sp, #0x00]
    stp x3, x4, [sp, #0x10]
    stp x5, x6, [sp, #0x20]
    stp x7, x8, [sp, #0x30]
    stp x9, x10, [sp, #0x40]
    stp x11, x12, [sp, #0x50]
    stp x13, x14, [sp, #0x60]
    stp x15, x16, [sp, #0x70]
    str x17, [sp, #0x80]
    mrs x17, nzcv
    str x17, [sp, #0x88]
    stp x29, x30, [sp, #0x90]
.endm

.macro THUNK_LEAVE
    ldp x29, x30, [sp, #0x90]
    ldr x17, [sp, #0x88]
    msr nzcv, x17
    ldr x17, [sp, #0x80]
    ldp x15, x16, [sp, #0x70]
    ldp x13, x14, [sp, #0x60]
    ldp x11, x12, [sp, #0x50]
    ldp x9, x10, [sp, #0x40]
    ldp x7, x8, [sp, #0x30]
    ldp x5, x6, [sp, #0x20]
    ldp x3, x4, [sp, #0x10]
    ldp x1, x2, [sp, #0x00]
    add sp, sp, #0x180
.endm

#endif

.global a2_mark
.type a2_mark,%function
a2_mark:
#if A2_ENABLE == 0
    .word A2_MARK_BRANCH
#else
    THUNK_ENTER
    bl a2_mark_c
    THUNK_LEAVE
    ret
#endif
.size a2_mark,.-a2_mark

.global a2_keep
.type a2_keep,%function
a2_keep:
#if A2_ENABLE == 0
    .word A2_KEEP_BRANCH
#else
    THUNK_ENTER
    add x2, sp, #0x180
    mov x1, x23
    bl a2_keep_c
    THUNK_LEAVE
    ret
#endif
.size a2_keep,.-a2_keep

.global a2_restore
.type a2_restore,%function
a2_restore:
#if A2_ENABLE == 0
    .word A2_RESTORE_BRANCH
#else
    THUNK_ENTER
    mov x1, x23
    bl a2_restore_c
    THUNK_LEAVE
    ret
#endif
.size a2_restore,.-a2_restore

.global a2_release
.type a2_release,%function
a2_release:
#if A2_ENABLE == 0
    .word A2_RELEASE_BRANCH
#else
    THUNK_ENTER
    mov x1, x19
    bl a2_release_c
    THUNK_LEAVE
    ret
#endif
.size a2_release,.-a2_release

.global a2_fill0
.type a2_fill0,%function
a2_fill0:
    .inst A2_FILL0_WORD
#if A2_ENABLE == 0
    .word A2_FILL0_BRANCH
#else
    /* w0 = stock fill return (writer mode); x20 = R; entry = x24 + x27*0x2d8; S = [R+0x4a0].
     * x0 (member) was clobbered; pass 0 (fill logic does not need the member index). */
    THUNK_ENTER
    mov w9, w0
    str w9, [sp, #0xa0]
    mov x1, x20
    ldr x2, [x20, #0x4a0]
    mov x3, xzr
    smaddl x4, w27, w26, x24
    bl a2_fill_c2
    ldr w9, [sp, #0xa0]
    mov w0, w9
    THUNK_LEAVE
    .word A2_FILL0_CONT_BRANCH
#endif
.size a2_fill0,.-a2_fill0

.global a2_fill1
.type a2_fill1,%function
a2_fill1:
    .inst A2_FILL1_WORD
#if A2_ENABLE == 0
    .word A2_FILL1_BRANCH
#else
    /* site 1: x20 = R; entry = x25 + x28*0x2d8; S = [R+0x4a0]. */
    THUNK_ENTER
    mov w9, w0
    str w9, [sp, #0xa0]
    mov x1, x20
    ldr x2, [x20, #0x4a0]
    mov x3, xzr
    smaddl x4, w28, w27, x25
    bl a2_fill_c2
    ldr w9, [sp, #0xa0]
    mov w0, w9
    THUNK_LEAVE
    .word A2_FILL1_CONT_BRANCH
#endif
.size a2_fill1,.-a2_fill1

#if A2_ENABLE == 1 && A2_PRE_COUNT == 1
.global a2_pre_count
.type a2_pre_count,%function
a2_pre_count:
    THUNK_ENTER
    bl a2_pre_count_c
    THUNK_LEAVE
    ret
.size a2_pre_count,.-a2_pre_count
#endif
