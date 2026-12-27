#include "af_step1.h"

    .text
    .macro SAVE save_lr=1, keep_x0=1
    .if \keep_x0
    stp x0,  x1,  [sp, #0x00]
    .else
    stp x18, x1,  [sp, #0x00]
    .endif
    stp x2,  x3,  [sp, #0x10]
    stp x4,  x5,  [sp, #0x20]
    stp x6,  x7,  [sp, #0x30]
    stp x8,  x9,  [sp, #0x40]
    stp x10, x11, [sp, #0x50]
    stp x12, x13, [sp, #0x60]
    stp x14, x15, [sp, #0x70]
    stp x16, x17, [sp, #0x80]
    .if \keep_x0
    str x18, [sp, #0x90]
    .if \save_lr
    str x30, [sp, #0x98]
    .endif
    mrs x9, nzcv
    str x9, [sp, #0xa0]
    .else
    mrs x9, nzcv
    stp x30, x9, [sp, #0x90]
    .endif
    .endm

    .macro RESTORE frame=0xb0, keep_x0=1
    .if \keep_x0
    ldr x9, [sp, #0xa0]
    ldr x30, [sp, #0x98]
    ldr x18, [sp, #0x90]
    .else
    ldp x30, x9, [sp, #0x90]
    .endif
    msr nzcv, x9
    ldp x16, x17, [sp, #0x80]
    ldp x14, x15, [sp, #0x70]
    ldp x12, x13, [sp, #0x60]
    ldp x10, x11, [sp, #0x50]
    ldp x8,  x9,  [sp, #0x40]
    ldp x6,  x7,  [sp, #0x30]
    ldp x4,  x5,  [sp, #0x20]
    ldp x2,  x3,  [sp, #0x10]
    .if \keep_x0
    ldp x0,  x1,  [sp, #0x00]
    .else
    ldp x18, x1,  [sp, #0x00]
    .endif
    add sp, sp, #\frame
    .endm

    .macro FUNC name
    .balign 4
    .global \name
    .type \name, %function
\name:
    .endm

    .macro END name
    .size \name, .-\name
    .endm

    FUNC af4_hook
    sub sp, sp, #0xb0
    SAVE
    mov w0, w8
    ldr w1, [sp, #0xb8]        // C1.03 signed error, entry SP+8.
    ldr w2, [sp, #0x48]       // Saved w9; SAVE used x9 to capture NZCV.
    mov x3, x23                // C1.03 servo context.
    mov x4, x19
    mov x5, x20
    mov x6, x22
    bl af4_static
    cmp w0, #AF_HOLD
    b.eq .Lhold
    cmp w0, #AF_PASS
    b.eq .Lpass
    cmp w0, #AF_DAMPED
    b.eq .Ldamped
    RESTORE
    cmp w9, #0x2d4             // Displaced instruction sets NZCV.
    b fw4_next
.Lhold:
    RESTORE
    b fw4_hold
.Lpass:
    RESTORE
    b fw4_pass
.Ldamped:
    RESTORE
    b fw4_damped
    END af4_hook

    FUNC af5_hook
    sub sp, sp, #0xb0
    SAVE
    mov x0, x20
    bl af5_mode_tap
    cbz w0, .L5_invalid
    RESTORE
    ldr w8, [x20]
    b fw5_next
.L5_invalid:
    RESTORE
    mov w8, wzr
    b fw5_next
    END af5_hook

    // The installed instruction is BL. Keep its stock return address, run
    // the original leaf sorter once, then preserve its volatile results and
    // NZCV while evaluating an optional replacement for the low 32-bit rank.
    FUNC af7_hook
    sub sp, sp, #0xb0
    SAVE
    add x2, sp, #0xb0
    bl af7_replay_ok
    cbz w0, .L7_invalid
    RESTORE
    sub sp, sp, #0xc0
    stp x0, x1, [sp, #0xb0]
    str x30, [sp, #0x98]
    bl fw7_sort
    SAVE 0
    mov w2, w0
    ldp x0, x1, [sp, #0xb0]    // Entry w0 from w21, x1 = entry SP+0x360.
    mov x3, x19
    add x4, sp, #0xc0
    bl af7_vote
    str w0, [sp]
    RESTORE 0xc0
    ret
.L7_invalid:
    RESTORE
    mov w0, wzr
    ret
    END af7_hook

    FUNC af8_hook
    sub sp, sp, #0xb0
    SAVE
    mov x1, x26
    bl af8_coast
    tbz x0, #32, .L8_invalid
    str w0, [sp]
    RESTORE
    str w0, [x26, #0x10]
    b fw8_next
.L8_invalid:
    RESTORE
    b fw8_next
    END af8_hook

    FUNC af16_hook
    // Stock overwrites w0 unconditionally. Reuse its save slot for x18.
    sub sp, sp, #0xa0
    SAVE 1, 0
    mov x0, x19
    mov x1, x21
    mov x2, x24
    ldr w3, [sp, #0xac]        // C1.03 lead, entry SP+0x0c.
    bl af16_fuse
    RESTORE 0xa0, 0
    mov w0, #1
    b fw16_next
    END af16_hook

    .section .note.GNU-stack,"",%progbits
