.text
.p2align 2
.global imenu_photo_nav
.type imenu_photo_nav, %function
imenu_photo_nav:
    stp x0, x30, [sp, #-16]!
    bl imenu_photo_input
    cbnz w0, .Lnav_handled
    ldp x0, x30, [sp], #16
    str x22, [sp, #-48]!
    b stock_nav_after_prologue
.Lnav_handled:
    ldr x30, [sp, #8]
    add sp, sp, #16
    ret
.size imenu_photo_nav, . - imenu_photo_nav

.global imenu_photo_event
.type imenu_photo_event, %function
imenu_photo_event:
    stp x0, x1, [sp, #-32]!
    stp x2, x30, [sp, #16]
    bl imenu_photo_key_event
    cbnz w0, .Levent_handled
    ldp x2, x30, [sp, #16]
    ldp x0, x1, [sp], #32
    str x20, [sp, #-32]!
    b stock_event_after_prologue
.Levent_handled:
    ldr x30, [sp, #24]
    add sp, sp, #32
    ret
.size imenu_photo_event, . - imenu_photo_event

.global imenu_photo_touch
.type imenu_photo_touch, %function
imenu_photo_touch:
    stp x0, x30, [sp, #-16]!
    bl imenu_touch_sample
    ldp x0, x30, [sp], #16
    sub sp, sp, #0xb0
    b stock_touch_after_prologue
.size imenu_photo_touch, . - imenu_photo_touch

.global c103_icon_idx_hook
.type c103_icon_idx_hook, %function
c103_icon_idx_hook:
    ldr w8, [x0]
    movz w9, #0x7020
    sub w8, w8, w9
    cmp w8, #9
    b.hs 1f
    movz x9, #0xa000
    movk x9, #0x401d, lsl #16
    add x9, x9, x8, lsl #4
    ldrh w8, [x9]
    strh w8, [x1]
    ldr w8, [x9, #4]
    str w8, [x1, #4]
    ldr x8, [x9, #8]
    str x8, [x1, #16]
    ret
1:
    mov x9, #0x2268
    b stock_icon_idx_cont
.size c103_icon_idx_hook, . - c103_icon_idx_hook

.global c103_icon_val_masked_hook
.type c103_icon_val_masked_hook, %function
c103_icon_val_masked_hook:
    movz w9, #0x7020
    sub w8, w0, w9
    cmp w8, #9
    b.hs 1f
    movz x9, #0xa000
    movk x9, #0x401d, lsl #16
    add x9, x9, x8, lsl #4
    ldr w8, [x9, #4]
    str w8, [x1]
    ldr x8, [x9, #8]
    str x8, [x2]
    ret
1:
    mov x8, #0x6de8
    b stock_icon_val_masked_cont
.size c103_icon_val_masked_hook, . - c103_icon_val_masked_hook

.global c103_icon_val_hook
.type c103_icon_val_hook, %function
c103_icon_val_hook:
    movz w9, #0x7020
    sub w8, w0, w9
    cmp w8, #9
    b.hs 1f
    movz x9, #0xa000
    movk x9, #0x401d, lsl #16
    add x9, x9, x8, lsl #4
    ldr w8, [x9, #4]
    str w8, [x1]
    ldr x8, [x9, #8]
    str x8, [x2]
    ret
1:
    mov x8, #0x2268
    b stock_icon_val_cont
.size c103_icon_val_hook, . - c103_icon_val_hook

.section .note.GNU-stack,"",%progbits
