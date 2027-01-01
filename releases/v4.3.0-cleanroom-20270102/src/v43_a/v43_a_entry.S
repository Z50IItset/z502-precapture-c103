/* Detours into the relocated v4.3-A adapter. All continuations are checked
 * against the published Full v4.2.0 replay during manifest generation.
 */
.text
.p2align 2
.global v43_hotkey_detour
.type v43_hotkey_detour, %function
v43_hotkey_detour:
    mov w0, w20
    bl v43_bird_hotkey_post
    b v42_hotkey_exit
.size v43_hotkey_detour, . - v43_hotkey_detour

.global v43_birdnp_veto_detour
.type v43_birdnp_veto_detour, %function
v43_birdnp_veto_detour:
    /* The predecessor is inside hs_b1_apply, not a call boundary. W1 is
     * killed by the skipped block's continuation and by the original MOV.
     */
    sub sp, sp, #144
    stp x0, x30, [sp]
    stp x2, x3, [sp, #16]
    stp x4, x5, [sp, #32]
    stp x6, x7, [sp, #48]
    stp x8, x9, [sp, #64]
    stp x10, x11, [sp, #80]
    stp x12, x13, [sp, #96]
    stp x14, x15, [sp, #112]
    stp x16, x17, [sp, #128]
    bl v43_birdnp_veto_enabled
    mov w1, w0
    ldp x16, x17, [sp, #128]
    ldp x14, x15, [sp, #112]
    ldp x12, x13, [sp, #96]
    ldp x10, x11, [sp, #80]
    ldp x8, x9, [sp, #64]
    ldp x6, x7, [sp, #48]
    ldp x4, x5, [sp, #32]
    ldp x2, x3, [sp, #16]
    ldp x0, x30, [sp]
    add sp, sp, #144
    cbz w1, .Lwithout_veto
    mov w1, #255
    b v42_birdnp_veto_continue
.Lwithout_veto:
    b v42_birdnp_veto_skip
.size v43_birdnp_veto_detour, . - v43_birdnp_veto_detour
