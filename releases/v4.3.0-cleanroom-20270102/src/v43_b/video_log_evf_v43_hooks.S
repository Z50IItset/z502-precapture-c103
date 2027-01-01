    .section .text.trampolines, "ax", %progbits
    .align 4

/*
 * Stack frame saves all caller-saved GPRs x0..x17 plus x29, x30 (160 bytes).
 * Callee-saved x19..x28 and platform register x18 are untouched by trampolines
 * and preserved by C (-ffixed-x18).
 *
 * Frame layout:
 *   [sp + 0x00] = x0,  x1
 *   [sp + 0x10] = x2,  x3
 *   [sp + 0x20] = x4,  x5
 *   [sp + 0x30] = x6,  x7
 *   [sp + 0x40] = x8,  x9
 *   [sp + 0x50] = x10, x11
 *   [sp + 0x60] = x12, x13
 *   [sp + 0x70] = x14, x15
 *   [sp + 0x80] = x16, x17
 *   [sp + 0x90] = x29, x30
 */

.macro SAVE_CALLER_REGS
    sub     sp, sp, #160
    stp     x0,  x1,  [sp, #0x00]
    stp     x2,  x3,  [sp, #0x10]
    stp     x4,  x5,  [sp, #0x20]
    stp     x6,  x7,  [sp, #0x30]
    stp     x8,  x9,  [sp, #0x40]
    stp     x10, x11, [sp, #0x50]
    stp     x12, x13, [sp, #0x60]
    stp     x14, x15, [sp, #0x70]
    stp     x16, x17, [sp, #0x80]
    stp     x29, x30, [sp, #0x90]
.endm

.macro RESTORE_CALLER_REGS
    ldp     x0,  x1,  [sp, #0x00]
    ldp     x2,  x3,  [sp, #0x10]
    ldp     x4,  x5,  [sp, #0x20]
    ldp     x6,  x7,  [sp, #0x30]
    ldp     x8,  x9,  [sp, #0x40]
    ldp     x10, x11, [sp, #0x50]
    ldp     x12, x13, [sp, #0x60]
    ldp     x14, x15, [sp, #0x70]
    ldp     x16, x17, [sp, #0x80]
    ldp     x29, x30, [sp, #0x90]
    add     sp, sp, #160
.endm

/* ============================================================================
 * Hook 1: LOG_VA_MATRIX_V43 @ 0x402D94F4 (stock: b 0x402D9438)
 * Live inputs: x8 = ix, w9 = v, x10 = orig matrix ptr table (0x4167C180)
 * Replaces x10 when 3-condition DRAM gate + Log mode active, then b 0x402D9438.
 * ============================================================================ */
    .global z502_v43_va_matrix_trampoline
    .type   z502_v43_va_matrix_trampoline, %function
z502_v43_va_matrix_trampoline:
    SAVE_CALLER_REGS
    mov     x0, x8
    mov     w1, w9
    mov     x2, x10
    bl      z502_v43_va_get_matrix_table
    str     x0, [sp, #0x50]         /* overwrite saved x10 */
    RESTORE_CALLER_REGS
    b       z502_v43_va_matrix_ret
    .size   z502_v43_va_matrix_trampoline, .-z502_v43_va_matrix_trampoline

/* ============================================================================
 * Hook 2: LOG_VA_CURVEB_V43 @ 0x402D974C (stock: b 0x402D95E0)
 * Live inputs: x8 = ix, w13 = v, x10 = mat_en row, x11 = CurveA row,
 *              x12 = orig 13-bit CurveB base (0x4167C2A0)
 * Replaces x12 when 3-condition DRAM gate + Log mode active, then b 0x402D95E0.
 * ============================================================================ */
    .global z502_v43_va_curveb_trampoline
    .type   z502_v43_va_curveb_trampoline, %function
z502_v43_va_curveb_trampoline:
    SAVE_CALLER_REGS
    mov     x0, x8
    mov     w1, w13
    mov     x2, x12
    bl      z502_v43_va_get_curveb_table
    str     x0, [sp, #0x60]         /* overwrite saved x12 */
    RESTORE_CALLER_REGS
    b       z502_v43_va_curveb_ret
    .size   z502_v43_va_curveb_trampoline, .-z502_v43_va_curveb_trampoline

/* ============================================================================
 * Hook 3: LOG_VA_DIRTY_A_V43 @ 0x402D5A90 (stock: ldrb w8, [x22, #0x161])
 * No-XOR direct reload branch:
 *   dirty != 0 -> load w8, w9 cleanly and branch directly to 0x402D5AB0
 *   dirty == 0 -> execute original ldrb w8, [x22, #0x161] and b 0x402D5A94
 * ============================================================================ */
    .global z502_v43_va_dirty_a_trampoline
    .type   z502_v43_va_dirty_a_trampoline, %function
z502_v43_va_dirty_a_trampoline:
    SAVE_CALLER_REGS
    mov     w0, #1
    bl      z502_v43_va_consume_dirty
    cbnz    w0, .Ldirty_a_reload
    RESTORE_CALLER_REGS
    ldrb    w8, [x22, #0x161]
    b       z502_v43_va_dirty_a_clean
.Ldirty_a_reload:
    RESTORE_CALLER_REGS
    ldrb    w8, [x22, #0x161]
    ldrb    w9, [x22, #0x15e]
    b       z502_v43_va_dirty_a_reload
    .size   z502_v43_va_dirty_a_trampoline, .-z502_v43_va_dirty_a_trampoline

/* ============================================================================
 * Hook 4: LOG_VA_DIRTY_B_V43 @ 0x402DD130 (stock: ldrb w8, [x23, #0x161])
 * No-XOR direct reload branch:
 *   dirty != 0 -> load w8, w9 cleanly and branch directly to 0x402DD150
 *   dirty == 0 -> execute original ldrb w8, [x23, #0x161] and b 0x402DD134
 * ============================================================================ */
    .global z502_v43_va_dirty_b_trampoline
    .type   z502_v43_va_dirty_b_trampoline, %function
z502_v43_va_dirty_b_trampoline:
    SAVE_CALLER_REGS
    mov     w0, #2
    bl      z502_v43_va_consume_dirty
    cbnz    w0, .Ldirty_b_reload
    RESTORE_CALLER_REGS
    ldrb    w8, [x23, #0x161]
    b       z502_v43_va_dirty_b_clean
.Ldirty_b_reload:
    RESTORE_CALLER_REGS
    ldrb    w8, [x23, #0x161]
    ldrb    w9, [x23, #0x15e]
    b       z502_v43_va_dirty_b_reload
    .size   z502_v43_va_dirty_b_trampoline, .-z502_v43_va_dirty_b_trampoline
