/*
 * Copyright (C) 2026 Z50IItset
 * SPDX-License-Identifier: AGPL-3.0-or-later
 *
 * hotswap_core.c — Z50II C1.03 phase 13 in-camera no-reboot tri-profile hot-swap payload.
 *
 * Pure freestanding C (no libc; .data/.bss/.got must be 0; built at 0x401B0000).
 * Entry points used by hotswap_hooks.S:
 *   hs_ensure()   cold-start state init / get state pointer (0x0A0340BF90)
 *   hs_tick()     called from 0x40d29800 bit0 tail (all-mode double-key edge)
 *   hs_hud_try()  called from the 4 v18 BL wrapper sites
 *
 * Flow: AE-L/AF-L + ISO (both held, not half-press) rising, swap_status==0 ->
 *   pending=(active+1)%3, status=1 -> SD RPC file open -> 64B Z8M1 header check ->
 *   status=4 -> 24 x 64KiB SD_READ body to 0x0A0124C0B0 with streaming CRC32 ->
 *   close -> CRC match -> dc cvac -> active=next, hud_code=next, hud_timer=60, status=0.
 * Any failure: B:ER (hud_code=3,hud_timer=60,status=0); if body was touched,
 *   memcpy 0x0A0124C0B0 <- 0x423400B0 (0x178E2E) + dc cvac restores stock.
 */
#include "hotswap_api.h"
#include "crc32_table.inc"

typedef struct __attribute__((packed)) hs_state_s {
    u32 magic;        /* 0x00 */
    u8  active;       /* 0x04 0..2 -> v4 daily / v3 forest / v2 sky */
    u8  pending;      /* 0x05 */
    u8  swap_status;  /* 0x06 0 idle, 1 pending, 4 body streaming */
    u8  hud_code;     /* 0x07 0=B:V4 1=B:V3 2=B:V2 3=B:ER */
    u32 hud_timer;    /* 0x08 max redraws remaining (60 cap) */
    u32 last_combo;   /* 0x0C previous combo_now (edge latch) */
    u32 swap_count;   /* 0x10 successful swaps */
    u32 err_code;     /* 0x14 */
    u32 err_stage;    /* 0x18 */
    u8  last_view;    /* 0x1C bit0..6=view_id(0x15..0x18), bit7=in_draw */
    u8  last_attr;    /* 0x1D cached v18 attr */
    u16 last_icon;    /* 0x1E cached v18 icon_id */
    u64 hud_start;    /* 0x20 CNTVCT_EL0 timestamp for exact 2s timeout */
} hs_state_t;         /* 0x28 bytes used of 49 */

static const char hs_path_e75[] = "A:\\PCNNP744_E75_PREVIEW.BIN";
static const char hs_path_v2[]  = "A:\\PCNNP744_V2.BIN";
static const char hs_path_v0[]  = "A:\\PCNNP744_V0.BIN";
static u64 hs_ld64(u64 va) { return *(volatile u64 *)va; }
static u32 hs_ld32(u64 va) { return *(volatile u32 *)va; }
static u8  hs_ld8 (u64 va) { return *(volatile u8  *)va; }

/* Live readback of DRAM PCNNP744 body+0xbc fingerprint, gated by boot arena init. */
static char hs_dram_fp_char(void)
{
    u32 w;
    if (hs_ld64(HS_ARENA_BASE_PTR) != HS_ARENA_BASE_VAL) return '-';
    if (hs_ld32(HS_ID8_DONE_VA) != 1u) return '-';
    if (hs_ld32(HS_FP_E75_VA) == HS_FP_E75) return '5';
    w = hs_ld32(HS_FP_VA);
    if (w == HS_FP_V4) return '4';
    if (w == HS_FP_V3) return '3';
    if (w == HS_FP_V2) return '2';
    if (w == HS_FP_STOCK) return 'S';
    return '?';
}
static void hs_st8 (u64 va, u8 v)  { *(volatile u8  *)va = v; }
static void hs_st32(u64 va, u32 v) { *(volatile u32 *)va = v; }

static u64 hs_cntvct(void)
{
    u64 v;
    __asm__ volatile("mrs %0, cntvct_el0" : "=r"(v));
    return v;
}

static u64 hs_cntfrq(void)
{
    u64 v;
    __asm__ volatile("mrs %0, cntfrq_el0" : "=r"(v));
    return v;
}

/* ---------- cold-start state init ---------- */
hs_state_t *hs_ensure(void)
{
    hs_state_t *s = (hs_state_t *)HS_STATE_VA;
    if (s->magic != HS_MAGIC) {
        volatile u8 *p = (volatile u8 *)HS_STATE_VA;
        u32 i;
        for (i = 0; i < HS_STATE_SIZE; i++) p[i] = 0;
        s->magic = HS_MAGIC;       /* rest is 0: active=0,status=0,hud_timer=0,last_combo=0 */
        s->active = 2;             /* first press -> next=0 (E7.5-preview) */
        s->pending = 0;
        s->swap_status = 0;
        s->hud_code = 0;
        s->hud_timer = 0;
        s->last_combo = 0;
        s->swap_count = 0;
        s->err_code = 0;
        s->err_stage = 0;
    }
    return s;
}

/* ---------- CRC32 IEEE (same as zlib.crc32) ---------- */
static u32 hs_crc32(const u8 *p, u32 n)
{
    u32 c = 0xFFFFFFFFu;
    u32 i;
    for (i = 0; i < n; i++) c = (c >> 8) ^ crc32_tab[(c ^ (u32)p[i]) & 0xFFu];
    return ~c;
}
static u32 hs_crc32_cont(u32 c, const u8 *p, u32 n)
{
    u32 i;
    for (i = 0; i < n; i++) c = (c >> 8) ^ crc32_tab[(c ^ (u32)p[i]) & 0xFFu];
    return c;
}

static void hs_fail_early(hs_state_t *s, u32 code)
{
    s->err_code = code;
    s->err_stage = 0u;
    s->hud_code = 3u;
    s->hud_start = 0ULL;
    s->hud_timer = 60u;
    s->swap_status = 0u;
}

static void hs_fail_rollback(hs_state_t *s, u32 code)
{
    ((void (*)(void *, const void *, u32))HS_MEMCPY_VA)((void *)HS_BODY_VA,
                                                         (const void *)HS_STOCK_BODY_VA, HS_BODY_LEN);
    ((void (*)(void *, u32, u32))HS_DC_CLEAN_VA)((void *)HS_BODY_VA, HS_DC_LEN, 0u);
    s->err_code = code;
    s->err_stage = 1u;
    s->hud_code = 3u;
    s->hud_start = 0ULL;
    s->hud_timer = 60u;
    s->swap_status = 0u;
}

static void hs_restore_nor(hs_state_t *s)
{
    s->swap_status = 4u;   /* gate blocks new submissions while copying */
    ((void (*)(void *, const void *, u32))HS_MEMCPY_VA)((void *)HS_BODY_VA,
                                                         (const void *)HS_STOCK_BODY_VA, HS_BODY_LEN);
    ((void (*)(void *, u32, u32))HS_DC_CLEAN_VA)((void *)HS_BODY_VA, HS_DC_LEN, 0u);
    s->active = 2u;
    s->hud_code = 2u;
    s->hud_start = 0ULL;
    s->hud_timer = 60u;
    s->swap_status = 0u;
    s->err_code = HS_ERR_OK;
    s->err_stage = 2u;
    s->swap_count = s->swap_count + 1u;
}

/* ---------- SD RPC streaming hot swap ---------- */
static void hs_do_swap(hs_state_t *s, u8 next)
{
    const char *path;
    int fd;
    u32 got;
    u32 hcrc, bcrc, c;
    u32 off;
    u32 i;
    u8 hdr[64];

    if (hs_ld32(HS_FILESRV_Q_VA + 0x48u) != HS_FILESRV_DISPATCH) {
        if (next == 2u) { hs_restore_nor(s); return; }
        hs_fail_early(s, HS_ERR_FILESRV);
        return;
    }

    path = (next == 0u) ? hs_path_e75 : ((next == 1u) ? hs_path_v2 : hs_path_v0);
    fd = ((int (*)(const char *, u32, u32))HS_SD_OPEN_VA)(path, 0u, 0x20u);
    if (fd < 0) {
        if (next == 2u) { hs_restore_nor(s); return; }
        hs_fail_early(s, HS_ERR_OPEN);
        return;
    }

    got = 0u;
    if (((int (*)(int, void *, u32, u32 *))HS_SD_READ_VA)(fd, (void *)hdr, 64u, &got) != 0
        || got != 64u) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd);
        hs_fail_early(s, HS_ERR_READ);
        return;
    }

    if (hs_ld32((u64)(unsigned long)hdr) != 0x314D385Au) {                 /* "Z8M1" */
        ((int (*)(int))HS_SD_CLOSE_VA)(fd); hs_fail_early(s, HS_ERR_MAGIC); return;
    }
    if (hs_ld32((u64)(unsigned long)(hdr + 0x10)) != HS_BODY_LEN
        || hs_ld32((u64)(unsigned long)(hdr + 0x18)) != 0u
        || hs_ld32((u64)(unsigned long)(hdr + 0x1C)) != 0xB0u) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd); hs_fail_early(s, HS_ERR_LEN); return;
    }
    if (hs_ld32((u64)(unsigned long)(hdr + 0x20)) != ((next == 0u) ? 8u : ((next == 1u) ? 2u : 0u))) { /* variant 8/2/0 */
        ((int (*)(int))HS_SD_CLOSE_VA)(fd); hs_fail_early(s, HS_ERR_VARIANT); return;
    }
    hcrc = hs_crc32(hdr, 0x3Cu);
    if (hcrc != hs_ld32((u64)(unsigned long)(hdr + 0x3Cu))) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd); hs_fail_early(s, HS_ERR_HDRCRC); return;
    }

    s->swap_status = 4u;   /* gate blocks new submissions while streaming */
    c = 0xFFFFFFFFu;
    off = 0u;
    while (off < HS_BODY_LEN) {
        u32 want = HS_BODY_LEN - off;
        if (want > 0x10000u) want = 0x10000u;
        got = 0u;
        if (((int (*)(int, void *, u32, u32 *))HS_SD_READ_VA)(fd,
                (void *)(HS_BODY_VA + off), want, &got) != 0 || got == 0u || got > want) {
            ((int (*)(int))HS_SD_CLOSE_VA)(fd);
            hs_fail_rollback(s, HS_ERR_READ);
            return;
        }
        c = hs_crc32_cont(c, (const u8 *)(HS_BODY_VA + off), got);
        off += got;
    }
    ((int (*)(int))HS_SD_CLOSE_VA)(fd);

    bcrc = ~c;
    if (bcrc != hs_ld32((u64)(unsigned long)(hdr + 0x14))) { hs_fail_rollback(s, HS_ERR_BODYCRC); return; }

    ((void (*)(void *, u32, u32))HS_DC_CLEAN_VA)((void *)HS_BODY_VA, HS_DC_LEN, 0u);
    s->active = next;
    s->hud_code = next;
    s->hud_start = 0ULL;
    s->hud_timer = 60u;
    s->swap_status = 0u;
    s->err_code = HS_ERR_OK;
    s->err_stage = 2u;
    s->swap_count = s->swap_count + 1u;
    (void)i;
}

/* ---------- 0x40d29800 bit0-tail tick: all-mode combo edge ---------- */
void hs_tick(void)
{
    hs_state_t *s = hs_ensure();
    u32 sw0 = hs_ld32(HS_SW0_VA);
    u32 sw1 = hs_ld32(HS_SW1_VA);
    u32 combo;

    combo = ((sw0 & HS_AEAF_LOCK_MASK) != 0u)
         && ((sw1 & HS_ISO_MASK) != 0u)
         && ((sw0 & HS_RELEASE_HALF_MASK) == 0u);

    if (combo != 0u && s->last_combo == 0u && s->swap_status == 0u) {
        u8 a = s->active;
        u8 next = (a >= 2u) ? 0u : (u8)(a + 1u);
        s->pending = next;
        s->swap_status = 1u;
        hs_do_swap(s, next);
    }
    s->last_combo = combo;
}

/* ---------- HUD wrapper helper: 1=displayed, 0=call v18 original ---------- */
static void hs_hud_paint(hs_state_t *s, u32 view_id)
{
    u32 t = s->hud_timer;
    u32 code;
    char txt[8];
    u32 attr;
    u8 saved_lv = (u8)(s->last_view & HS_VIEW_MASK);

    if (t == 0u) return;
    if (s->hud_start == 0ULL) s->hud_start = hs_cntvct();
    s->hud_timer = t - 1u;
    if (s->hud_timer == 0u) s->hud_start = 0ULL;

    code = (u32)s->hud_code;
    if (code == 0u)      { txt[0] = 'E'; txt[1] = '5'; }
    else if (code == 1u) { txt[0] = 'V'; txt[1] = '2'; }
    else if (code == 2u) { txt[0] = 'V'; txt[1] = '0'; }
    else                 { txt[0] = 'E'; txt[1] = 'R'; }
    txt[2] = ':';
    txt[3] = hs_dram_fp_char();
    txt[4] = '\0';
    attr = (hs_ld8(HS_DISPLAY_MODE_VA) == 2u) ? 0x1Bu : 0x3Au;

    s->last_view = (u8)(saved_lv | HS_INDRAW_BIT);
    ((void (*)(u32, u32, u32, const char *, u32))HS_DRAW_TEXT_VA)(0xCu, view_id, 2u, txt, attr);
    s->last_view = saved_lv;
}

int hs_hud_try(u32 view_id, u32 slot, u32 icon_id, u32 attr_in)
{
    hs_state_t *s = hs_ensure();
    u32 t = s->hud_timer;
    (void)slot;

    if (view_id >= 0x15u && view_id <= 0x18u) {
        s->last_view = (u8)((s->last_view & HS_INDRAW_BIT) | (view_id & HS_VIEW_MASK));
        s->last_attr = (u8)(attr_in & 0xFFu);
        s->last_icon = (u16)(icon_id & 0xFFFFu);
    }
    if (t == 0u) return 0;
    if (s->hud_start != 0ULL) {
        u64 freq = hs_cntfrq();
        if (freq >= 1000000ULL) {
            u64 elapsed = hs_cntvct() - s->hud_start;
            if (elapsed >= (freq << 1)) {
                s->hud_timer = 0u;
                s->hud_start = 0ULL;
                return 0;
            }
        }
    }
    hs_hud_paint(s, view_id);
    return 1;
}

/* ---------- 0x4042B620 pre-hook: show V4:4/V3:3/V2:2 in-place while held, auto-clear on release ---------- */
const char *hs_draw_pre(const char *orig_txt, char *out_buf)
{
    hs_state_t *s = (hs_state_t *)HS_STATE_VA;
    u32 code;

    if (s->magic != HS_MAGIC) return orig_txt;
    if (s->hud_timer == 0u) return orig_txt;
    if (s->last_combo == 0u) {
        s->hud_timer = 0u;
        s->hud_start = 0ULL;
        return orig_txt;
    }

    code = (u32)s->hud_code;
    if (code == 0u)      { out_buf[0] = 'E'; out_buf[1] = '5'; }
    else if (code == 1u) { out_buf[0] = 'V'; out_buf[1] = '2'; }
    else if (code == 2u) { out_buf[0] = 'V'; out_buf[1] = '0'; }
    else                 { out_buf[0] = 'E'; out_buf[1] = 'R'; }
    out_buf[2] = ':';
    out_buf[3] = hs_dram_fp_char();
    out_buf[4] = '\0';
    return out_buf;
}
