/* Copyright (C) 2026 Z50IItset
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */
/* hotswap_core.c — Z50II C1.03 phase 13 in-camera no-reboot tri-profile hot-swap payload.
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
    /* --- v3.6 B6 probe state (40 -> 51 B, the full 0xC2 TEXT_INIT block) --- */
    u8  b6_diag;      /* 0x28 HS_BD_* -> B6:<hex> text */
    u8  b6_val;       /* 0x29 low byte / success ms (0xFF => B6:OK) */
    u8  b6_done;      /* 0x2A b6_done_cb sets 1 */
    u8  b6_win;       /* 0x2B IOMMU window used for the image-map */
    u32 b6_cb_code;   /* 0x2C b6_done_cb recorded code */
    u8  b6_rt;        /* 0x30 bit0: rt_inited (INIT_RT omitted afterwards) */
    u8  b6_seq;       /* 0x31 last req seq */
    u8  b6_pad;       /* 0x32 */
} hs_state_t;         /* 0x33 = 51 bytes */
typedef char hs_state_size_check[(sizeof(hs_state_t) == HS_STATE_SIZE) ? 1 : -1];

/* v3.6-BIRD576-LIVE forward declarations (defined at bottom of this file) */
int  hs_live_begin(hs_state_t *s);
void hs_live_tick(hs_state_t *s);
void hs_live_stop(hs_state_t *s);
void hs_live_tap_c(u32 route, const void *pkt);
void hs_b1_apply(void *pkt);
int  hs_live_on(void);
static u32 hs_ls_f32_to_q24(u32 bits);
typedef struct hs_ls_state_s hs_ls_state_t;
static hs_ls_state_t *hs_ls(void);
/* v3.7-EXIF-BB control header & forward declarations */
typedef struct __attribute__((packed)) hs_bb_ctrl_s {
    u32 magic;          /* +0x00: HS_BB_MAGIC ('BB37') */
    u32 version;        /* +0x04: 1 */
    u32 wr_idx;         /* +0x08: monotonic write sequence */
    u32 sitea_cnt;      /* +0x0C: SiteA shutter snapshot count */
    u32 sitec_cnt;      /* +0x10: SiteC EXIF write count */
    u32 ring_hit;       /* +0x14: SiteC exact ring hits */
    u32 live_fallback;  /* +0x18: SiteC live fallback count */
    u32 b1_calls;       /* +0x1C: Hook B1 active-frame calls */
    u32 b1_rescue;      /* +0x20: Hook B1 rescue count */
    u32 b1_refine;      /* +0x24: Hook B1 eye refine count */
    u32 last_b1_flags;  /* +0x28: bit0=had_rescue bit1=had_refine */
    u32 reserved0;      /* +0x2C */
    u64 pub_cntvct;     /* +0x30: CNTVCT_EL0 at last hs_ls_decode_finish */
    u64 last_sitea_vct; /* +0x38: CNTVCT_EL0 at last SiteA */
} hs_bb_ctrl_t;
typedef char hs_bb_ctrl_size_check[(sizeof(hs_bb_ctrl_t) <= HS_BB_CTRL_SIZE) ? 1 : -1];
static hs_bb_ctrl_t *hs_bb_ensure(void);
static u16 hs_bb_calc_age_ms(u64 now_vct, u64 pub_vct);
void hs_exif_sitea_c(void *cap_sub);
void hs_exif_sitec_c(void *afinfo2, const void *cap_sub);

static const char hs_path_b6[] = "A:\\BIRD_V4L_576_V1.BIN";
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
        s->active = 3;             /* v3.5 4-slot: first press -> next=0 (E7.5-preview), as v3.3 */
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
        hs_fail_early(s, HS_ERR_FILESRV);
        return;
    }

    path = (next == 0u) ? hs_path_e75 : ((next == 1u) ? hs_path_v2 : hs_path_v0);
    fd = ((int (*)(const char *, u32, u32))HS_SD_OPEN_VA)(path, 0u, 0x20u);
    if (fd < 0) { hs_fail_early(s, HS_ERR_OPEN); return; }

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


/* ============================================================================
 * v3.6: Core 2 Slot 36 BIRD_V4L_576_V1 single-frame inference probe
 *   - SD stream A:\BIRD_V4L_576_V1.BIN -> 0x0A022F0000 (1.5 MiB slot3 free arena)
 *   - BC2U v5 header + header/payload CRC32 verify
 *   - Mode 3 CDNN arena overlay: g_pPrivate = *(s29_in_param+0x38)
 *       arena_va = (gpriv + 0x18 + 63) & ~63; ovl_off = 0x146000
 *   - Z8M1U384ModeBReq @ HS_B6_REQ_VA -> Core 2 Slot 36 (0x42126000)
 *   - success HUD: B6:OK / B6:<2-digit ms>; fail: B6:<2 hex digits>
 * ============================================================================ */
static u64 hs_norm_dram(u64 v)
{
    if (v > 0xC40000000ULL) v -= 0x400000000ULL;
    return v;
}

static void hs_b6_dc_civac(u64 va, u32 len)
{
    u64 p = va & ~63ULL;
    u64 end = va + (u64)len;
    if (len < 0x88000u)
        ((void (*)(void *, u32, u32))HS_FN_DCACHE_CIVAC)((void *)va, len, 0u);
    for (; p < end; p += 64ULL) __asm__ volatile("dc civac, %0" :: "r"(p) : "memory");
    __asm__ volatile("dsb sy" ::: "memory");
}

static int hs_b6_win_span(u32 w, u64 va, u32 len, u32 *out)
{
    u64 wb = ((u64 (*)(u32))HS_FN_IOMMU_WIN_BASE)(w);
    u32 ws = ((u32 (*)(u32))HS_FN_IOMMU_WIN_SIZE)(w);
    u32 d0 = 0u, d1 = 0u;
    if (ws == 0u || va < wb) return 0;
    if ((va - wb) > (u64)ws) return 0;
    if ((u64)ws - (va - wb) < (u64)len) return 0;
    if (((u32 (*)(u32, u64, u32 *))HS_FN_IOMMU_ARM2DSP)(w, va, &d0) != 0u) return 0;
    if (d0 < 0x40000000u || (d0 & 63u) != 0u) return 0;
    if (len > 64u) {
        if (((u32 (*)(u32, u64, u32 *))HS_FN_IOMMU_ARM2DSP)(w, va + (u64)(len - 64u), &d1) != 0u) return 0;
        if (d1 != d0 + (len - 64u)) return 0;
    }
    *out = d0;
    return 1;
}

static int hs_b6_arm2dsp(u64 va, u32 len, u32 *out, u8 *win)
{
    u32 w;
    for (w = 0x48u; w <= 0x4Du; w++) {
        if (hs_b6_win_span(w, va, len, out)) { *win = (u8)w; return 1; }
    }
    if (hs_b6_win_span(0x60u, va, len, out)) { *win = 0x60u; return 1; }
    for (w = 0u; w < 0x48u; w++) {
        if (hs_b6_win_span(w, va, len, out)) { *win = (u8)w; return 1; }
    }
    return 0;
}

static char hs_b6_hex(u32 v)
{
    return (char)((v < 10u) ? ('0' + v) : ('A' + (v - 10u)));
}

static void hs_b6_text(char *t, u32 diag, u32 val)
{
    t[0] = 'B'; t[1] = '6'; t[2] = ':';
    if (diag == 0u) { t[3] = '.'; t[4] = '.'; t[5] = '\0'; return; }
    if (diag == HS_BD_OK) {
        if (val < 100u) {
            t[3] = (char)('0' + (val / 10u) % 10u);
            t[4] = (char)('0' + (val % 10u));
            t[5] = '\0';
        } else if (val == 0xFEu) {
            t[3] = 'O'; t[4] = 'N'; t[5] = '\0';
        } else {
            t[3] = 'O'; t[4] = 'K'; t[5] = '\0';
        }
        return;
    }
    t[3] = hs_b6_hex((diag >> 4) & 15u);
    t[4] = hs_b6_hex(diag & 15u);
    t[5] = '\0';
}

static void hs_b6_finish(hs_state_t *s, u32 diag, u32 val)
{
    s->b6_diag = (u8)diag;
    s->b6_val = (u8)val;
    s->hud_code = HS_HUD_B6;
    s->hud_timer = 300u;
    s->hud_start = hs_cntvct();
    s->swap_status = 0u;
    s->active = 3u;
    s->pending = 3u;
    s->err_code = (diag == HS_BD_OK) ? HS_ERR_OK : diag;
    s->err_stage = val;
}

void b6_done_cb(u32 code, void *req)
{
    hs_state_t *s = (hs_state_t *)HS_STATE_VA;
    (void)req;
    s->b6_cb_code = code;
    s->b6_done = 1u;
}

/* Stream A:\BIRD_V4L_576_V1.BIN into 0x0A022F0000; 0 or HS_BD_* diag. */
static u32 hs_b6_load_model(void)
{
    int fd;
    u32 got, hcrc, pcrc_expect, c, bcrc, off, want;
    u32 *h = (u32 *)HS_B6_MODEL_VA;

    fd = ((int (*)(const char *, u32, u32))HS_SD_OPEN_VA)(hs_path_b6, 0u, 0x20u);
    if (fd < 0) return HS_BD_SDOPEN;

    got = 0u;
    if (((int (*)(int, void *, u32, u32 *))HS_SD_READ_VA)(fd, (void *)HS_B6_MODEL_VA, HS_B6_HDR_BYTES, &got) != 0
        || got != HS_B6_HDR_BYTES) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd);
        return HS_BD_SDREAD;
    }
    hs_b6_dc_civac(HS_B6_MODEL_VA, HS_B6_HDR_BYTES);
    if (h[0] != HS_B6_BC2U_MAGIC) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd);
        return HS_BD_MAGIC;
    }
    if (h[1] != HS_B6_BC2U_VER) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd);
        return HS_BD_VER;
    }
    if (h[2] != HS_B6_HDR_BYTES || h[3] != HS_B6_MODEL_BYTES || h[6] != HS_B6_NREGS) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd);
        return HS_BD_HLEN;
    }
    hcrc = h[4];
    pcrc_expect = h[5];
    h[4] = 0u;
    if (hs_crc32((const u8 *)HS_B6_MODEL_VA, HS_B6_HDR_BYTES) != hcrc) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd);
        return HS_BD_HCRC;
    }
    h[4] = hcrc;
    if (h[10] != 0x01800240u || h[12] != 0x00210016u || h[13] != 0x00180024u
        || h[14] != 0x000C0012u || h[25] != 0x002F46C0u || h[30] != 0x0002BE80u
        || h[31] != 0x0002F640u) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd);
        return HS_BD_GEOM;
    }

    c = 0xFFFFFFFFu;
    off = HS_B6_HDR_BYTES;
    while (off < HS_B6_MODEL_BYTES) {
        want = HS_B6_MODEL_BYTES - off;
        if (want > 0x10000u) want = 0x10000u;
        got = 0u;
        if (((int (*)(int, void *, u32, u32 *))HS_SD_READ_VA)(fd,
                (void *)(HS_B6_MODEL_VA + off), want, &got) != 0
            || got == 0u || got > want) {
            ((int (*)(int))HS_SD_CLOSE_VA)(fd);
            return HS_BD_SDREAD;
        }
        hs_b6_dc_civac(HS_B6_MODEL_VA + off, got);
        c = hs_crc32_cont(c, (const u8 *)(HS_B6_MODEL_VA + off), got);
        off += got;
    }
    ((int (*)(int))HS_SD_CLOSE_VA)(fd);

    bcrc = ~c;
    if (bcrc != pcrc_expect) return HS_BD_PCRC;

    hs_b6_dc_civac(HS_B6_MODEL_VA, HS_B6_MODEL_BYTES);
    return 0u;
}

static void hs_b6_fill_input(u64 arena_va)
{
    volatile u32 *p = (volatile u32 *)(arena_va + HS_B6_OVL_OFF);
    u32 i, n = HS_B6_IMG_BYTES / 4u;
    for (i = 0u; i < n; i++) p[i] = 0x80808080u;
    hs_b6_dc_civac(arena_va + HS_B6_OVL_OFF, HS_B6_IMG_BYTES);
}

static void hs_b6_start(hs_state_t *s)
{
    u64 raw, s29, graw, gpriv, arena;
    u32 gsz, hdr, d;
    u32 img_dsp = 0u, bun_dsp = 0u, rt_dsp = 0u;
    u32 req_dsp = 0u, resp_dsp = 0u, dq_dsp = 0u;
    u8 win = 0u, wtmp = 0u;
    u32 seq;
    volatile u32 *q;
    u32 i;

    if (hs_ld8(HS_LOADED_FLAG_SLOT2_VA) != 1u) { hs_b6_finish(s, HS_BD_L0, 0u); return; }
    if (hs_ld8(HS_LOADER_FAULT_VA) != 0u)     { hs_b6_finish(s, HS_BD_LF, 0u); return; }

    raw = hs_ld64(HS_CORE2_MGR_GLOBAL_VA);
    if (raw == 0u) { hs_b6_finish(s, HS_BD_MGR, 0u); return; }
    s29 = hs_norm_dram(raw);
    if (s29 < 0x0A00000000ULL || s29 >= 0x0A80000000ULL) { hs_b6_finish(s, HS_BD_MGR, 0u); return; }
    hdr = hs_ld32(s29);
    if (hdr != HS_S29_MAGIC) { hs_b6_finish(s, HS_BD_S29, 0u); return; }
    graw = hs_ld64(s29 + HS_S29_GPRIV_OFF);
    gpriv = hs_norm_dram(graw);
    if (gpriv < 0x0A00000000ULL || gpriv >= 0x0A80000000ULL) { hs_b6_finish(s, HS_BD_GPV, 0u); return; }
    gsz = hs_ld32(s29 + HS_S29_GPRIV_SZ_OFF);
    if (gsz < HS_B6_GPRIVATE_MIN) { hs_b6_finish(s, HS_BD_GPC, 0u); return; }
    arena = (gpriv + 0x18ULL + 63ULL) & ~63ULL;
    if ((u64)HS_B6_OVL_END > (u64)gsz - 0x40ULL) { hs_b6_finish(s, HS_BD_OVL, 0u); return; }
    if ((u64)HS_B6_PEAK_ARENA + 0x40ULL > (u64)gsz) { hs_b6_finish(s, HS_BD_GPC, 0u); return; }
    if (arena < 0x0A00000000ULL || arena + (u64)HS_B6_PEAK_ARENA > 0x0A80000000ULL) {
        hs_b6_finish(s, HS_BD_GPV, 0u); return;
    }
    if (!(arena + (u64)HS_B6_OVL_END <= (u64)HS_B6_MODEL_VA
          || arena >= (u64)HS_B6_MODEL_VA + (u64)HS_B6_MODEL_BYTES)) {
        hs_b6_finish(s, HS_BD_OVL, 1u); return;
    }

    if (s->b6_rt == 0u || hs_ld32(HS_B6_MODEL_VA) != HS_B6_BC2U_MAGIC) {
        s->b6_rt = 0u;
        d = hs_b6_load_model();
        if (d != 0u) { hs_b6_finish(s, d, 0u); return; }
    }

    if (!hs_b6_arm2dsp(arena + HS_B6_OVL_OFF, HS_B6_IMG_BYTES, &img_dsp, &win)) {
        hs_b6_finish(s, HS_BD_IM, 0u); return;
    }
    if (!hs_b6_arm2dsp(HS_B6_MODEL_VA, HS_B6_MODEL_BYTES, &bun_dsp, &wtmp)) {
        hs_b6_finish(s, HS_BD_IM, 1u); return;
    }
    if (!hs_b6_arm2dsp(HS_B6_RT_VA, HS_B6_RT_BYTES, &rt_dsp, &wtmp)) {
        hs_b6_finish(s, HS_BD_RT, 0u); return;
    }
    if (!hs_b6_arm2dsp(HS_B6_REQ_VA, 64u, &req_dsp, &wtmp)) {
        hs_b6_finish(s, HS_BD_IM, 2u); return;
    }
    if (!hs_b6_arm2dsp(HS_B6_RESP_VA, 448u, &resp_dsp, &wtmp)) {
        hs_b6_finish(s, HS_BD_IM, 3u); return;
    }
    if (!hs_b6_arm2dsp(HS_B6_DSPREQ_VA, 64u, &dq_dsp, &wtmp)) {
        hs_b6_finish(s, HS_BD_IM, 4u); return;
    }

    hs_b6_fill_input(arena);
    if (!s->b6_rt) {
        for (i = 0u; i < HS_B6_RT_BYTES / 4u; i++) ((volatile u32 *)HS_B6_RT_VA)[i] = 0u;
    }
    for (i = 0u; i < 16u; i++) ((volatile u32 *)HS_B6_REQ_VA)[i] = 0u;
    for (i = 0u; i < 112u; i++) ((volatile u32 *)HS_B6_RESP_VA)[i] = 0u;
    for (i = 0u; i < 16u; i++) ((volatile u32 *)HS_B6_DSPREQ_VA)[i] = 0u;

    seq = ((u32)s->b6_seq + 1u) & 0xFFu;
    s->b6_seq = (u8)seq;
    q = (volatile u32 *)HS_B6_REQ_VA;
    q[0] = HS_B6_REQ_MAGIC;                   /* +0x00 */
    q[1] = HS_B6_ABI_VERSION;                 /* +0x04 */
    q[2] = HS_B6_FLAG_CHECK_VTABLE | (s->b6_rt ? 0u : HS_B6_FLAG_INIT_RT); /* +0x08 */
    q[3] = seq;                               /* +0x0C */
    q[4] = img_dsp;                           /* +0x10 */
    q[5] = bun_dsp;                           /* +0x14 */
    q[6] = HS_B6_MODEL_BYTES;                 /* +0x18 */
    q[7] = rt_dsp;                            /* +0x1C */
    q[8] = HS_B6_MODEL_ID_BIRD_C2;            /* +0x20 reserved[0] */

    q = (volatile u32 *)HS_B6_DSPREQ_VA;
    q[0] = 2u;                                /* core_id 2 */
    q[2] = 36u;                               /* slot 36 */
    *(volatile u64 *)(HS_B6_DSPREQ_VA + 0x10u) = (u64)req_dsp;
    *(volatile u64 *)(HS_B6_DSPREQ_VA + 0x18u) = (u64)resp_dsp;
    *(volatile u64 *)(HS_B6_DSPREQ_VA + 0x28u) = (u64)(unsigned long)b6_done_cb;
    q[12] = 0xDEADBEEFu;

    hs_b6_dc_civac(HS_B6_REQ_VA, 64u);
    hs_b6_dc_civac(HS_B6_RESP_VA, 448u);
    hs_b6_dc_civac(HS_B6_DSPREQ_VA, 64u);
    if (!s->b6_rt) hs_b6_dc_civac(HS_B6_RT_VA, HS_B6_RT_BYTES);

    s->b6_done = 0u;
    s->b6_cb_code = 0u;
    s->b6_diag = 0u;
    s->b6_val = 0u;
    s->b6_win = win;
    s->hud_timer = 0u;
    s->hud_start = 0u;

    ((void (*)(void *))HS_FN_SUBMIT_ASYNC)((void *)HS_B6_DSPREQ_VA);

    s->hud_code = HS_HUD_B6;
    s->hud_timer = 300u;
    s->hud_start = hs_cntvct();
    s->swap_status = HS_ST_B6_WAIT;
}

static void hs_b6_poll(hs_state_t *s)
{
    if (s->b6_done == 0u) {
        u64 freq = hs_cntfrq();
        if (freq >= 1000000ULL && (hs_cntvct() - s->hud_start) >= (freq << 1)) {
            ((void (*)(void *))HS_FN_CANCEL_ASYNC)((void *)HS_B6_DSPREQ_VA);
            hs_b6_finish(s, HS_BD_TO, 0u);
        }
        return;
    }
    {
        u32 dsp_st = *(volatile u32 *)(HS_B6_DSPREQ_VA + 0x30u);
        u32 rmagic, rver, rstatus, rseq;
        u64 freq, dt;
        u32 ms;
        hs_b6_dc_civac(HS_B6_RESP_VA, 448u);
        rmagic = *(volatile u32 *)(HS_B6_RESP_VA + 0x00u);
        rver = *(volatile u32 *)(HS_B6_RESP_VA + 0x04u);
        rstatus = *(volatile u32 *)(HS_B6_RESP_VA + 0x08u);
        rseq = *(volatile u32 *)(HS_B6_RESP_VA + 0x0Cu);
        if (dsp_st != 0u) { hs_b6_finish(s, HS_BD_DSP, dsp_st & 0xFFu); return; }
        if (rmagic != HS_B6_RESP_MAGIC) { hs_b6_finish(s, HS_BD_RMAG, 0u); return; }
        if (rstatus != 0u) { hs_b6_finish(s, HS_BD_RSTAT, rstatus & 0xFFu); return; }
        if (rseq != (u32)s->b6_seq) { hs_b6_finish(s, HS_BD_RSEQ, 0u); return; }
        if (rver != HS_B6_ABI_VERSION) { hs_b6_finish(s, HS_BD_RVER, 0u); return; }
        s->b6_rt = 1u;
        freq = hs_cntfrq();
        dt = hs_cntvct() - s->hud_start;
        ms = 0xFFFFFFFFu;
        if (freq >= 1000000ULL) ms = (u32)((dt * 1000ULL) / freq);
        hs_b6_finish(s, HS_BD_OK, (ms < 100u) ? ms : 0xFFu);
        if (hs_live_begin(s) != 0) s->b6_val = 0xFEu;   /* live: HUD shows B6:ON */
    }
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

    if (s->swap_status == HS_ST_B6_WAIT) {
        hs_b6_poll(s);
        s->last_combo = combo;
        return;
    }

    if (combo != 0u && s->last_combo == 0u && s->swap_status == 0u) {
        u8 a = s->active;
        u8 next = (a >= 3u) ? 0u : (u8)(a + 1u);
        s->last_combo = combo;
        s->pending = next;
        if (hs_live_on())
            hs_live_stop(s);              /* 5th press: graceful stop, then Slot0 swap */
        if (next == 3u) {
            hs_b6_start(s);            /* v3.6 4th slot: S36 BIRD576 probe */
        } else {
            s->swap_status = 1u;
            hs_do_swap(s, next);
        }
        return;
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
    if (code == HS_HUD_B6) {
        hs_b6_text(txt, (u32)s->b6_diag, (u32)s->b6_val);
    } else {
        if (code == 0u)      { txt[0] = 'E'; txt[1] = '5'; }
        else if (code == 1u) { txt[0] = 'V'; txt[1] = '2'; }
        else if (code == 2u) { txt[0] = 'V'; txt[1] = '0'; }
        else                 { txt[0] = 'E'; txt[1] = 'R'; }
        txt[2] = ':';
        txt[3] = hs_dram_fp_char();
        txt[4] = '\0';
    }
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
    if (s->hud_code == HS_HUD_B6 && s->b6_diag == HS_BD_OK && s->b6_val == 0xFEu) {
        if (s->last_combo == 0u) {
            s->hud_timer = 0u;
            s->hud_start = 0ULL;
            return 0;
        }
    } else if (s->hud_start != 0ULL && s->swap_status != HS_ST_B6_WAIT) {
        u64 freq = hs_cntfrq();
        if (freq >= 1000000ULL) {
            u64 elapsed = hs_cntvct() - s->hud_start;
            u64 limit = (s->hud_code == HS_HUD_B6)
                ? ((freq << 1) + (freq >> 1))
                : (freq << 1);
            if (elapsed >= limit) {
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
    code = (u32)s->hud_code;
    if (code == HS_HUD_B6) {
        if (s->b6_diag == HS_BD_OK && s->b6_val == 0xFEu) {
            if (s->last_combo == 0u) {
                s->hud_timer = 0u;
                s->hud_start = 0ULL;
                return orig_txt;
            }
            hs_b6_text(out_buf, (u32)s->b6_diag, (u32)s->b6_val);
            return out_buf;
        }
        if (s->swap_status != HS_ST_B6_WAIT && s->hud_start != 0ULL) {
            u64 freq = hs_cntfrq();
            u64 lim = (freq << 1) + (freq >> 1);
            if (freq >= 1000000ULL && (hs_cntvct() - s->hud_start) >= lim) {
                s->hud_timer = 0u;
                s->hud_start = 0ULL;
                return orig_txt;
            }
        }
        hs_b6_text(out_buf, (u32)s->b6_diag, (u32)s->b6_val);
        return out_buf;
    }
    if (s->last_combo == 0u) {
        s->hud_timer = 0u;
        s->hud_start = 0ULL;
        return orig_txt;
    }

    if (code == 0u)      { out_buf[0] = 'E'; out_buf[1] = '5'; }
    else if (code == 1u) { out_buf[0] = 'V'; out_buf[1] = '2'; }
    else if (code == 2u) { out_buf[0] = 'V'; out_buf[1] = '0'; }
    else                 { out_buf[0] = 'E'; out_buf[1] = 'R'; }
    out_buf[2] = ':';
    out_buf[3] = hs_dram_fp_char();
    out_buf[4] = '\0';
    return out_buf;
}

/* ============================================================================
 * v3.6-BIRD576-LIVE: realtime 576x384 dual-NPU fusion engine (Core 2 Slot 36)
 * + Hook B1 AF-subject-packet fusion
 *
 *   live tap hook   : 0x40E65DE8 (bl 0x40CD9C64, layer0 enqueue)  -> captures NV12 pkt
 *   Hook B1 hook    : 0x410C0848 (bl 0x410DB370, AF subject packet exit) -> fusion
 *   state           : HS_LS_STATE_VA (0x0A02409200, 0x800 B)
 * ============================================================================ */

typedef struct __attribute__((packed)) hs_ls_tap_s {
    u32 seq;        /* +0x00 seqlock: odd=writer, even=stable */
    u32 route;      /* +0x04 0=LCD 3=EVF */
    u64 y_raw;      /* +0x08 */
    u64 uv_raw;     /* +0x10 */
    u16 width;      /* +0x18 */
    u16 height;     /* +0x1a */
    u16 y_stride;   /* +0x1c */
    u16 uv_stride;  /* +0x1e */
} hs_ls_tap_t;      /* 32 B */

typedef struct __attribute__((packed)) hs_ls_det_s {
    s16 cx, cy, w, h;   /* 384x256 canonical (center + size) */
    u16 score;          /* Q16 probability 0..65535 */
    u8  cls;            /* 0=BODY 1=HEAD 2=REYE 3=LEYE 4=FULLBODY 5=BODYAUX */
    u8  src;            /* 1=core2 */
} hs_ls_det_t;          /* 12 B */

struct __attribute__((packed)) hs_ls_state_s {
    u32 magic, version;      /* 0x00,0x04 */
    u32 flags;                /* 0x08 bit0 ON bit1 PAUSED */
    u32 phase;                /* 0x0c */
    u32 last_diag;            /* 0x10 */
    u32 tick_count;           /* 0x14 */
    u32 frame_starts;         /* 0x18 */
    u32 submit_count;         /* 0x1c */
    u32 complete_count;       /* 0x20 */
    u32 decode_count;         /* 0x24 */
    u32 err_count;            /* 0x28 */
    u32 timeout_count;        /* 0x2c */
    u32 tap_seen;             /* 0x30 */
    u32 pause_count;          /* 0x34 */
    u32 sample_row;           /* 0x38 */
    u32 de_stage;             /* 0x3c */
    u32 de_an;                /* 0x40 */
    u32 cand_n;               /* 0x44 */
    u64 wait_start;           /* 0x48 */
    u64 arena_va;             /* 0x50 */
    u64 cur_y;                /* 0x58 */
    u64 cur_uv;               /* 0x60 */
    u32 cur_w;                /* 0x68 */
    u32 cur_h;                /* 0x6c */
    u32 cur_ys;               /* 0x70 */
    u32 cur_uvs;              /* 0x74 */
    u32 cur_seq;              /* 0x78 */
    u32 cur_route;            /* 0x7c */
    u32 pub_seq;              /* 0x80 seqlock */
    u32 pub_n;                /* 0x84 */
    u32 pub_frame;            /* 0x88 */
    u32 pub_total;            /* 0x8c */
    hs_ls_det_t pub[12];      /* 0x90 .. 0x11f (144 B) */
    hs_ls_det_t cand[24];     /* 0x120 .. 0x23f (288 B) */
    hs_ls_tap_t tap;          /* 0x240 .. 0x25f (32 B) */
    u32 fine_scale;           /* 0x260 */
    u32 coarse_scale;         /* 0x264 */
    u32 img_dsp;              /* 0x268 */
    u32 bundle_dsp;           /* 0x26c */
    u32 rt_dsp;               /* 0x270 */
    u32 req_dsp;              /* 0x274 */
    u32 resp_dsp;             /* 0x278 */
    u32 dspreq_dsp;           /* 0x27c */
    u32 win;                  /* 0x280 */
    u32 pad_rest[0x5c];       /* filler to 0x400 (do not use) */
};

typedef char hs_ls_state_size_check[(sizeof(hs_ls_state_t) <= HS_LS_STATE_SIZE) ? 1 : -1];

static hs_ls_state_t *hs_ls(void) { return (hs_ls_state_t *)HS_LS_STATE_VA; }

int hs_live_on(void)
{
    hs_ls_state_t *ls = hs_ls();
    return (ls->magic == HS_LS_MAGIC && (ls->flags & HS_LS_FLAG_ON) != 0u) ? 1 : 0;
}

static void hs_ls_zero(void)
{
    volatile u8 *p = (volatile u8 *)HS_LS_STATE_VA;
    u32 i;
    for (i = 0u; i < HS_LS_STATE_SIZE; i++) p[i] = 0u;
}

static u64 hs_ls_cpu_alias(u64 raw, u32 bytes)
{
    u64 c;
    (void)bytes;
    if (raw < 0x0800000000ULL || raw >= 0x1000000000ULL) return raw;
    c = ((u64 (*)(u64))HS_FN_WS_TO_CPU)(raw);
    if (c == raw + 0x400000000ULL) return c;
    return raw;
}

static int hs_ls_validate_tap(const hs_ls_tap_t *t)
{
    if (t->width < 384u || t->height < 256u) return 0;
    if (t->y_stride < t->width || t->uv_stride < t->width) return 0;
    if (t->y_raw == 0ULL || t->uv_raw == 0ULL) return 0;
    if ((t->y_raw & 63ULL) != 0ULL || (t->uv_raw & 63ULL) != 0ULL) return 0;
    if (t->width > 4096u || t->height > 4096u) return 0;
    return 1;
}

static int hs_ls_tap_snap(hs_ls_state_t *ls, hs_ls_tap_t *out)
{
    u32 i;
    for (i = 0u; i < 4u; i++) {
        u32 s1 = ls->tap.seq;
        if ((s1 & 1u) != 0u) continue;
        *out = ls->tap;
        if (ls->tap.seq == s1) return 1;
    }
    return 0;
}

/* --- live tap: called by hs_live_tap_hook (replaces bl 0x40CD9C64) --- */
void hs_live_tap_c(u32 route, const void *pkt)
{
    hs_ls_state_t *ls = hs_ls();
    const volatile u8 *b = (const volatile u8 *)pkt;
    u16 ys, uvs, w, h;
    u64 yraw, uvraw;
    u32 seq;
    if (ls->magic != HS_LS_MAGIC) return;
    if (b == (const volatile u8 *)0) return;
    if (b[0] != 1u) return;                         /* 1 = NV12 */
    ys = *(const volatile u16 *)(b + 0x10u);
    uvs = *(const volatile u16 *)(b + 0x12u);
    w = *(const volatile u16 *)(b + 0x18u);
    h = *(const volatile u16 *)(b + 0x1au);
    yraw = *(const volatile u64 *)(b + 0x20u);
    uvraw = *(const volatile u64 *)(b + 0x28u);
    if (w == 0u || h == 0u || ys < w || uvs < w || yraw == 0ULL || uvraw == 0ULL) return;
    seq = ls->tap.seq;
    ls->tap.seq = (seq + 1u) | 1u;
    __asm__ volatile("dmb ishst" ::: "memory");
    ls->tap.route = route;
    ls->tap.y_raw = yraw;
    ls->tap.uv_raw = uvraw;
    ls->tap.width = w;
    ls->tap.height = h;
    ls->tap.y_stride = ys;
    ls->tap.uv_stride = uvs;
    __asm__ volatile("dmb ishst" ::: "memory");
    ls->tap.seq = (seq + 2u) & ~1u;
}

/* --- live_begin: called from hs_b6_poll success path (after Slot36 B6 probe OK) --- */
int hs_live_begin(hs_state_t *s)
{
    hs_ls_state_t *ls = hs_ls();
    u64 raw, s29, graw, gpriv, arena;
    u32 gsz, img_dsp = 0u, bun_dsp = 0u, rt_dsp = 0u, req_dsp = 0u, resp_dsp = 0u, dq_dsp = 0u;
    u8 win = 0u, wtmp = 0u;
    (void)s;
    if (hs_ld8(HS_LOADED_FLAG_SLOT2_VA) != 1u) return 0;
    if (hs_ld8(HS_LOADER_FAULT_VA) != 0u) return 0;
    raw = hs_ld64(HS_CORE2_MGR_GLOBAL_VA);
    if (raw == 0ULL) return 0;
    s29 = hs_norm_dram(raw);
    if (s29 < 0x0A00000000ULL || s29 >= 0x0A80000000ULL) return 0;
    if (hs_ld32(s29) != HS_S29_MAGIC) return 0;
    graw = hs_ld64(s29 + HS_S29_GPRIV_OFF);
    gpriv = hs_norm_dram(graw);
    if (gpriv < 0x0A00000000ULL || gpriv >= 0x0A80000000ULL) return 0;
    gsz = hs_ld32(s29 + HS_S29_GPRIV_SZ_OFF);
    if (gsz < HS_B6_GPRIVATE_MIN) return 0;
    arena = (gpriv + 0x18ULL + 63ULL) & ~63ULL;
    if ((u64)HS_B6_OVL_END > (u64)gsz - 0x40ULL) return 0;
    if (!hs_b6_arm2dsp(arena + HS_B6_OVL_OFF, HS_B6_IMG_BYTES, &img_dsp, &win)) return 0;
    if (!hs_b6_arm2dsp(HS_B6_MODEL_VA, HS_B6_MODEL_BYTES, &bun_dsp, &wtmp)) return 0;
    if (!hs_b6_arm2dsp(HS_B6_RT_VA, HS_B6_RT_BYTES, &rt_dsp, &wtmp)) return 0;
    if (!hs_b6_arm2dsp(HS_B6_REQ_VA, 64u, &req_dsp, &wtmp)) return 0;
    if (!hs_b6_arm2dsp(HS_B6_RESP_VA, 448u, &resp_dsp, &wtmp)) return 0;
    if (!hs_b6_arm2dsp(HS_B6_DSPREQ_VA, 64u, &dq_dsp, &wtmp)) return 0;

    hs_ls_zero();
    ls->magic = HS_LS_MAGIC;
    ls->version = HS_LS_VERSION;
    ls->flags = HS_LS_FLAG_ON;
    ls->phase = HS_LS_PH_READY;
    ls->arena_va = arena;
    ls->fine_scale = hs_ls_f32_to_q24(hs_ld32(HS_B6_MODEL_VA + 0x44u));
    ls->coarse_scale = hs_ls_f32_to_q24(hs_ld32(HS_B6_MODEL_VA + 0x48u));
    ls->img_dsp = img_dsp;
    ls->bundle_dsp = bun_dsp;
    ls->rt_dsp = rt_dsp;
    ls->req_dsp = req_dsp;
    ls->resp_dsp = resp_dsp;
    ls->dspreq_dsp = dq_dsp;
    ls->win = (u32)win;
    ls->tap.seq = 0u;
    ls->tap_seen = 0u;
    return 1;
}

void hs_live_stop(hs_state_t *s)
{
    hs_ls_state_t *ls = hs_ls();
    if (ls->magic != HS_LS_MAGIC) return;
    if (ls->phase == HS_LS_PH_WAIT && s->b6_done == 0u) {
        ((void (*)(void *))HS_FN_CANCEL_ASYNC)((void *)HS_B6_DSPREQ_VA);
        ls->timeout_count++;
    }
    ls->flags &= ~(HS_LS_FLAG_ON | HS_LS_FLAG_PAUSED);
    ls->phase = HS_LS_PH_IDLE;
    ls->pub_seq = (ls->pub_seq + 1u) | 1u;
    ls->pub_n = 0u;
    ls->pub_seq = (ls->pub_seq + 1u) & ~1u;
}

/* live failure -> auto fallback: clear ON, show B6:<hex> briefly */
static void hs_live_fail(hs_state_t *s, u32 code)
{
    hs_ls_state_t *ls = hs_ls();
    ls->last_diag = code;
    ls->err_count++;
    ls->flags &= ~HS_LS_FLAG_ON;
    ls->phase = HS_LS_PH_IDLE;
    ls->pub_seq = (ls->pub_seq + 1u) | 1u;
    ls->pub_n = 0u;
    ls->pub_seq = (ls->pub_seq + 1u) & ~1u;
    s->b6_diag = (u8)code;
    s->b6_val = 0u;
    s->hud_code = HS_HUD_B6;
    s->hud_timer = 300u;
    s->hud_start = hs_cntvct();
    s->swap_status = 0u;
    s->active = 3u;
    s->pending = 3u;
}

/* --- cache helpers (inline dc only for large blocks; never the >=0x88000 flush) --- */
static void hs_ls_dc_ivac(u64 va, u32 len)
{
    u64 p = va & ~63ULL;
    u64 end = va + (u64)len;
    for (; p < end; p += 64ULL) __asm__ volatile("dc ivac, %0" :: "r"(p) : "memory");
    __asm__ volatile("dsb sy" ::: "memory");
}

/* --- sampling: 576x384 BGR planar into arena_va + 0x146000, HS_LS_SAMPLE_ROWS rows/tick --- */
static void hs_ls_sample_rows(hs_ls_state_t *ls, u32 row0, u32 nrows)
{
    u32 w = ls->cur_w, h = ls->cur_h, ys = ls->cur_ys, uvs = ls->cur_uvs;
    const volatile u8 *yp = (const volatile u8 *)ls->cur_y;
    const volatile u8 *uvp = (const volatile u8 *)ls->cur_uv;
    u64 dst = ls->arena_va + HS_B6_OVL_OFF;
    u32 stepx = (w << 16) / HS_LS_W;
    u32 stepy = (h << 16) / HS_LS_H;
    u32 yy;

    for (yy = row0; yy < row0 + nrows; yy++) {
        u32 sy = (yy * stepy) >> 16;
        u32 x;
        if (sy >= h) sy = h - 1u;
        if ((yy & 1u) == 0u)
            hs_ls_dc_ivac(ls->cur_y + (u64)sy * ys, w);
        if ((yy & 1u) == 0u)
            hs_ls_dc_ivac(ls->cur_uv + (u64)(sy >> 1) * uvs, (w + 1u) & ~1u);
        for (x = 0u; x < HS_LS_W; x++) {
            u32 sx = (x * stepx) >> 16;
            u32 uvp_i;
            int c, dd, ee, rr, gg, bb;
            u8 uv0, uv1;
            if (sx >= w) sx = w - 1u;
            uvp_i = (sy >> 1) * uvs + (sx & ~1u);
            uv0 = uvp[uvp_i];
            uv1 = uvp[uvp_i + 1u];
            c = (int)yp[sy * ys + sx] - 16;
            dd = (int)uv0 - 128;
            ee = (int)uv1 - 128;
            rr = (298 * c + 409 * ee + 128) >> 8;
            gg = (298 * c - 100 * dd - 208 * ee + 128) >> 8;
            bb = (298 * c + 516 * dd + 128) >> 8;
            if (rr < 0) rr = 0; if (rr > 255) rr = 255;
            if (gg < 0) gg = 0; if (gg > 255) gg = 255;
            if (bb < 0) bb = 0; if (bb > 255) bb = 255;
            ((volatile u8 *)dst)[yy * HS_LS_W + x] = (u8)bb;
            ((volatile u8 *)dst)[HS_LS_W * HS_LS_H + yy * HS_LS_W + x] = (u8)gg;
            ((volatile u8 *)dst)[2u * HS_LS_W * HS_LS_H + yy * HS_LS_W + x] = (u8)rr;
        }
    }
}

/* --- submit step: same as hs_b6_start tail but reuses live state / b6 req/resp --- */
static void hs_ls_submit(hs_state_t *s, hs_ls_state_t *ls)
{
    volatile u32 *q;
    u32 seq;
    u32 i;
    for (i = 0u; i < 16u; i++) ((volatile u32 *)HS_B6_REQ_VA)[i] = 0u;
    for (i = 0u; i < 112u; i++) ((volatile u32 *)HS_B6_RESP_VA)[i] = 0u;
    for (i = 0u; i < 16u; i++) ((volatile u32 *)HS_B6_DSPREQ_VA)[i] = 0u;

    seq = ((u32)s->b6_seq + 1u) & 0xFFu;
    s->b6_seq = (u8)seq;

    q = (volatile u32 *)HS_B6_REQ_VA;
    q[0] = HS_B6_REQ_MAGIC;
    q[1] = HS_B6_ABI_VERSION;
    q[2] = HS_B6_FLAG_CHECK_VTABLE | (s->b6_rt ? 0u : HS_B6_FLAG_INIT_RT);
    q[3] = seq;
    q[4] = ls->img_dsp;
    q[5] = ls->bundle_dsp;
    q[6] = HS_B6_MODEL_BYTES;
    q[7] = ls->rt_dsp;
    q[8] = HS_B6_MODEL_ID_BIRD_C2;

    q = (volatile u32 *)HS_B6_DSPREQ_VA;
    q[0] = 2u;
    q[2] = 36u;
    *(volatile u64 *)(HS_B6_DSPREQ_VA + 0x10u) = (u64)ls->req_dsp;
    *(volatile u64 *)(HS_B6_DSPREQ_VA + 0x18u) = (u64)ls->resp_dsp;
    *(volatile u64 *)(HS_B6_DSPREQ_VA + 0x28u) = (u64)(unsigned long)b6_done_cb;
    q[12] = 0xDEADBEEFu;

    hs_b6_dc_civac(HS_B6_REQ_VA, 64u);
    hs_b6_dc_civac(HS_B6_RESP_VA, 448u);
    hs_b6_dc_civac(HS_B6_DSPREQ_VA, 64u);

    s->b6_done = 0u;
    s->b6_cb_code = 0u;
    ls->wait_start = hs_cntvct();
    ((void (*)(void *))HS_FN_SUBMIT_ASYNC)((void *)HS_B6_DSPREQ_VA);
    ls->submit_count++;
}

/* --- decode: pure-integer Q16 BC2U v5 head decoder (fine 22x36x24 + coarse 33x18x12) --- */
static const u16 hs_sig_q16[129] = {
    22u,25u,28u,32u,36u,41u,47u,53u,60u,68u,77u,87u,
    98u,111u,126u,143u,162u,184u,208u,236u,267u,302u,342u,387u,
    439u,497u,562u,636u,720u,815u,922u,1042u,1179u,1333u,1506u,1701u,
    1921u,2168u,2446u,2758u,3108u,3500u,3938u,4427u,4971u,5577u,6249u,6992u,
    7812u,8714u,9702u,10782u,11955u,13226u,14595u,16062u,17625u,19282u,21025u,22849u,
    24743u,26695u,28693u,30723u,32768u,34813u,36843u,38841u,40793u,42687u,44511u,46254u,
    47911u,49474u,50941u,52310u,53581u,54754u,55834u,56822u,57724u,58544u,59287u,59959u,
    60565u,61109u,61598u,62036u,62428u,62778u,63090u,63368u,63615u,63835u,64030u,64203u,
    64357u,64494u,64614u,64721u,64816u,64900u,64974u,65039u,65097u,65149u,65194u,65234u,
    65269u,65300u,65328u,65352u,65374u,65393u,65410u,65425u,65438u,65449u,65459u,65468u,
    65476u,65483u,65489u,65495u,65500u,65504u,65508u,65511u,65514u
};
static const u16 hs_exp_q10[57] = {
    19u,21u,24u,27u,31u,35u,40u,45u,
    51u,58u,65u,74u,84u,95u,108u,122u,
    139u,157u,178u,202u,229u,259u,294u,333u,
    377u,427u,484u,548u,621u,704u,797u,904u,
    1024u,1160u,1315u,1490u,1688u,1913u,2168u,2456u,
    2783u,3154u,3574u,4050u,4589u,5200u,5892u,6677u,
    7566u,8573u,9715u,11008u,12474u,14135u,16017u,18149u,20568u
};

static u32 hs_ls_f32_to_q24(u32 bits)
{
    u32 exp = (bits >> 23) & 0xFFu;
    u32 man = (bits & 0x7FFFFFu) | 0x800000u;
    int sh;
    if ((bits & 0x80000000u) != 0u) return 0u;
    if (exp == 0u || exp == 0xFFu) return 0u;
    sh = (int)exp - 126;
    if (sh >= 0) { if (sh >= 8) return 0xFFFFFFFFu; return man << (u32)sh; }
    if ((u32)(-sh) >= 31u) return 0u;
    return (man + (1u << ((u32)(-sh) - 1u))) >> (u32)(-sh);
}

static u32 hs_ls_sig_q16(s32 x_q12)
{
    u32 uu, idx, frac, y0, y1;
    if (x_q12 <= -32768) return hs_sig_q16[0];
    if (x_q12 >=  32767) return hs_sig_q16[128];
    uu = (u32)(x_q12 + 32768);
    idx = uu >> 9;
    frac = uu & 511u;
    y0 = hs_sig_q16[idx]; y1 = hs_sig_q16[idx + 1u];
    return y0 + (((y1 - y0) * frac + 256u) >> 9);
}

static u32 hs_ls_exp_q10(s32 x_q12)
{
    u32 uu, idx, frac, y0, y1;
    if (x_q12 <= -16384) return hs_exp_q10[0];
    if (x_q12 >=  12288) return hs_exp_q10[56];
    uu = (u32)(x_q12 + 16384);
    idx = uu >> 9;
    frac = uu & 511u;
    if (idx >= 56u) return hs_exp_q10[56];
    y0 = hs_exp_q10[idx]; y1 = hs_exp_q10[idx + 1u];
    return y0 + (((y1 - y0) * frac + 256u) >> 9);
}

static s32 hs_ls_scale_q12(s16 raw, u32 scale_q24)
{
    long long p = (long long)raw * (long long)scale_q24;
    if (p >= 0) return (s32)((u64)(p + 2048) >> 12);
    return -(s32)((u64)((-p) + 2048) >> 12);
}

static void hs_ls_det_copy(hs_ls_det_t *d, const hs_ls_det_t *s)
{
    d->cx = s->cx; d->cy = s->cy; d->w = s->w; d->h = s->h;
    d->score = s->score; d->cls = s->cls; d->src = s->src;
}

/* one anchor (stage,an) per call - keeps each tick's work bounded.
 * stage 0 = fine (22 ch, grid 36x24, anchors an=0(a=0) & 1(a=1))
 * stage 1 = coarse (33 ch, grid 18x12, anchors an=0(a=2),1(a=3),2(a=4)) */
static void hs_ls_decode_step(hs_ls_state_t *ls)
{
    u32 st = ls->de_stage, an = ls->de_an;
    const volatile s16 *base;
    u32 gw, gh, plane, scale, nanc, aw, ah, c0, c1, ncls, ch_base, cid;
    u32 row, col, k;
    if (st > 1u) return;
    if (st == 0u) { base = (const volatile s16 *)(ls->arena_va + HS_B6_OFF_FINE); gw = HS_LS_W >> 4; gh = HS_LS_H >> 4; scale = ls->fine_scale; nanc = 2u; }
    else { base = (const volatile s16 *)(ls->arena_va + HS_B6_OFF_CRS); gw = HS_LS_W >> 5; gh = HS_LS_H >> 5; scale = ls->coarse_scale; nanc = 3u; }
    if (an >= nanc) { ls->de_an = 0u; ls->de_stage = st + 1u; return; }
    plane = gh * gw;
    if (st == 0u) { aw = (an == 0u) ? 7u : 60u; ah = aw; }
    else { aw = (an == 0u) ? 80u : ((an == 1u) ? 160u : 200u); ah = (an == 0u) ? 80u : ((an == 1u) ? 140u : 200u); }
    if (st == 0u) { if (an == 0u) { c0 = 2u; c1 = 3u; ncls = 2u; } else { c0 = 1u; c1 = 5u; ncls = 2u; } }
    else { if (an == 0u) { c0 = 4u; c1 = 4u; ncls = 1u; } else if (an == 1u) { c0 = 0u; c1 = 0u; ncls = 1u; } else { c0 = 1u; c1 = 5u; ncls = 2u; } }
    ch_base = an * 11u;

    for (row = 0u; row < gh; row++) {
        for (col = 0u; col < gw; col++) {
            u32 idx = row * gw + col;
            s32 oq = hs_ls_scale_q12(base[(ch_base + 4u) * plane + idx], scale);
            u32 op; u32 best = 0u; u32 bcls = 0u;
            if (hs_ls_sig_q16(oq) < 6554u) continue;
            op = hs_ls_sig_q16(oq);
            for (k = 0u; k < ncls; k++) {
                u32 clc = (k == 0u) ? c0 : c1;
                s32 cq = hs_ls_scale_q12(base[(ch_base + 5u + clc) * plane + idx], scale);
                u32 cp = hs_ls_sig_q16(cq);
                u32 comb = (op * cp + 32768u) >> 16;
                if (comb >= 6554u && comb > best) { best = comb; bcls = clc; }
            }
            if (best == 0u) continue;
            if (ls->cand_n < HS_LS_MAX_CAND) {
                hs_ls_det_t *d = &ls->cand[ls->cand_n];
                s32 tx = hs_ls_scale_q12(base[(ch_base + 0u) * plane + idx], scale);
                s32 ty = hs_ls_scale_q12(base[(ch_base + 1u) * plane + idx], scale);
                s32 tw = hs_ls_scale_q12(base[(ch_base + 2u) * plane + idx], scale);
                s32 th = hs_ls_scale_q12(base[(ch_base + 3u) * plane + idx], scale);
                u64 nx = ((u64)hs_ls_sig_q16(tx) + ((u64)col << 16)) * 384u;
                u64 ny = ((u64)hs_ls_sig_q16(ty) + ((u64)row << 16)) * 256u;
                u64 nw = (u64)aw * (u64)hs_ls_exp_q10(tw) * 384u;
                u64 nh = (u64)ah * (u64)hs_ls_exp_q10(th) * 256u;
                u64 gwq = (u64)gw << 16, ghq = (u64)gh << 16;
                u64 iwq = (u64)HS_LS_W << 10, ihq = (u64)HS_LS_H << 10;
                d->cx = (s16)((nx + (gwq >> 1)) / gwq);
                d->cy = (s16)((ny + (ghq >> 1)) / ghq);
                d->w  = (s16)((nw + (iwq >> 1)) / iwq);
                d->h  = (s16)((nh + (ihq >> 1)) / ihq);
                d->score = (u16)best;
                d->cls = (u8)bcls;
                d->src = 1u;
                ls->cand_n++;
            }
        }
    }
    ls->de_an++;
    if (ls->de_an >= nanc) { ls->de_an = 0u; ls->de_stage = st + 1u; }
}

/* NMS+sort+clip at end of decode (called once; small: n<=24) */
static void hs_ls_decode_finish(hs_ls_state_t *ls)
{
    u32 i, j, n = ls->cand_n, out = 0u;
    for (i = 0u; i < n; i++) {
        if (ls->cand[i].score == 0u) continue;
        for (j = i + 1u; j < n; j++) {
            u32 ca = ls->cand[i].cls, cb = ls->cand[j].cls;
            int dx, dy, tx5, ty5;
            if (ls->cand[j].score == 0u) continue;
            if (ca != cb && !((ca == 0u && cb == 4u) || (ca == 4u && cb == 0u))) continue;
            dx = (int)ls->cand[i].cx - (int)ls->cand[j].cx; if (dx < 0) dx = -dx;
            dy = (int)ls->cand[i].cy - (int)ls->cand[j].cy; if (dy < 0) dy = -dy;
            tx5 = 2 * ((int)ls->cand[i].w + (int)ls->cand[j].w);
            ty5 = 2 * ((int)ls->cand[i].h + (int)ls->cand[j].h);
            if (!(tx5 > dx * 5 && ty5 > dy * 5)) continue;
            if ((ca == 0u && cb == 4u) || (ca == cb && ls->cand[j].score > ls->cand[i].score)) {
                ls->cand[i].score = 0u; break;
            }
            ls->cand[j].score = 0u;
        }
    }
    for (i = 0u; i < n; i++) {
        if (ls->cand[i].score > 0u) { if (out != i) hs_ls_det_copy(&ls->cand[out], &ls->cand[i]); out++; }
    }
    ls->cand_n = out;
    for (i = 0u; i < out; i++) {
        u32 best = i;
        for (j = i + 1u; j < out; j++) if (ls->cand[j].score > ls->cand[best].score) best = j;
        if (best != i) { hs_ls_det_t t; hs_ls_det_copy(&t, &ls->cand[i]); hs_ls_det_copy(&ls->cand[i], &ls->cand[best]); hs_ls_det_copy(&ls->cand[best], &t); }
    }
    /* clip to 384x256 (exact Nikon clip) + publish via seqlock */
    ls->pub_seq = (ls->pub_seq + 1u) | 1u;
    __asm__ volatile("dmb ishst" ::: "memory");
    ls->pub_n = 0u;
    for (i = 0u; i < out && ls->pub_n < HS_LS_MAX_DETS; i++) {
        int cx = ls->cand[i].cx, cy = ls->cand[i].cy, bw = ls->cand[i].w, bh = ls->cand[i].h;
        int l = cx - (bw >> 1), t = cy - (bh >> 1), r = l + bw, b2 = t + bh;
        if (r > 383) { bw -= (r - 383); cx = (383 - bw) + (bw >> 1); }
        if (l < 0)   { bw += l; cx = bw >> 1; }
        if (b2 > 255) { bh -= (b2 - 255); cy = (255 - bh) + (bh >> 1); }
        if (t < 0)   { bh += t; cy = bh >> 1; }
        if (cx < 0 || cx > 383 || cy < 0 || cy > 255 || bw < 1 || bw > 384 || bh < 1 || bh > 256) continue;
        ls->pub[ls->pub_n].cx = (s16)cx; ls->pub[ls->pub_n].cy = (s16)cy;
        ls->pub[ls->pub_n].w = (s16)bw; ls->pub[ls->pub_n].h = (s16)bh;
        ls->pub[ls->pub_n].score = ls->cand[i].score;
        ls->pub[ls->pub_n].cls = ls->cand[i].cls;
        ls->pub[ls->pub_n].src = 1u;
        ls->pub_n++;
    }
    ls->pub_total = ls->pub_n;
    ls->pub_frame = ls->cur_seq;
    __asm__ volatile("dmb ishst" ::: "memory");
    ls->pub_seq = (ls->pub_seq + 1u) & ~1u;
    ls->decode_count++;
    /* v3.7-EXIF-BB: record publish timestamp for age_ms */
    hs_bb_ensure()->pub_cntvct = hs_cntvct();
}

void hs_live_tick(hs_state_t *s)
{
    hs_ls_state_t *ls = hs_ls();
    if (ls->magic != HS_LS_MAGIC) return;
    if ((ls->flags & HS_LS_FLAG_ON) == 0u) return;
    ls->tick_count++;
    /* v3.7.1: keep Core 2 576px refreshing during half-press / burst tracking */
    ls->flags &= ~HS_LS_FLAG_PAUSED;

    if (ls->phase == HS_LS_PH_READY) {
        hs_ls_tap_t t;
        if (!hs_ls_tap_snap(ls, &t)) return;
        if ((t.seq & 1u) != 0u || t.seq == ls->tap_seen) return;
        if (!hs_ls_validate_tap(&t)) { ls->last_diag = HS_BD_LV_TAP; return; }
        ls->cur_seq = t.seq; ls->cur_route = t.route;
        ls->cur_w = t.width; ls->cur_h = t.height;
        ls->cur_ys = t.y_stride; ls->cur_uvs = t.uv_stride;
        ls->cur_y = hs_ls_cpu_alias(t.y_raw, (u32)t.height * (u32)t.y_stride);
        ls->cur_uv = hs_ls_cpu_alias(t.uv_raw, (u32)(t.height >> 1) * (u32)t.uv_stride);
        ls->sample_row = 0u; ls->cand_n = 0u; ls->de_stage = 0u; ls->de_an = 0u;
        ls->phase = HS_LS_PH_SAMPLE; ls->frame_starts++;
        return;
    }
    if (ls->phase == HS_LS_PH_SAMPLE) {
        u32 n = HS_LS_SAMPLE_ROWS;
        if (ls->sample_row + n > HS_LS_H) n = HS_LS_H - ls->sample_row;
        hs_ls_sample_rows(ls, ls->sample_row, n);
        ls->sample_row += n;
        if (ls->sample_row >= HS_LS_H) {
            hs_b6_dc_civac(ls->arena_va + HS_B6_OVL_OFF, HS_B6_IMG_BYTES);
            ls->phase = HS_LS_PH_SUBMIT;
        }
        return;
    }
    if (ls->phase == HS_LS_PH_SUBMIT) {
        hs_ls_submit(s, ls);
        ls->phase = HS_LS_PH_WAIT;
        return;
    }
    if (ls->phase == HS_LS_PH_WAIT) {
        u32 dsp_st;
        if (s->b6_done == 0u) {
            if (hs_cntvct() - ls->wait_start >= (hs_cntfrq() / 5u)) {
                ((void (*)(void *))HS_FN_CANCEL_ASYNC)((void *)HS_B6_DSPREQ_VA);
                ls->timeout_count++;
                hs_live_fail(s, HS_BD_LV_TO);
            }
            return;
        }
        dsp_st = *(volatile u32 *)(HS_B6_DSPREQ_VA + 0x30u);
        hs_b6_dc_civac(HS_B6_RESP_VA, 448u);
        if (dsp_st != 0u) { hs_live_fail(s, HS_BD_LV_DSP); return; }
        if (*(volatile u32 *)(HS_B6_RESP_VA + 0x00u) != HS_B6_RESP_MAGIC) { hs_live_fail(s, HS_BD_LV_RMAG); return; }
        if (*(volatile u32 *)(HS_B6_RESP_VA + 0x08u) != 0u) { hs_live_fail(s, HS_BD_LV_RSTAT); return; }
        if (*(volatile u32 *)(HS_B6_RESP_VA + 0x0Cu) != (u32)s->b6_seq) { hs_live_fail(s, HS_BD_LV_RSEQ); return; }
        ls->complete_count++;
        ls->phase = HS_LS_PH_DECODE;
        return;
    }
    if (ls->phase == HS_LS_PH_DECODE) {
        hs_ls_decode_step(ls);
        if (ls->de_stage > 1u) {
            hs_ls_decode_finish(ls);
            ls->tap_seen = ls->cur_seq;
            ls->phase = HS_LS_PH_READY;
        }
        return;
    }
}

/* ============================================================================
 * Hook B1 fusion: 0x410C0848 (x0 = z8_af_subject_packet_t* 0x1D28 at 0x410c0848)
 * The packet layout is the Z8 z8_af_subject_packet_t isoform (0x1D28):
 *   +0x18 entry_count; entries[32] @ +0x1C stride 0xE8
 *   entry: group_id+0, priority_inv+4, subject_type+8, aux_code+0xC
 *          face+0x10, head+0x34, eye_left+0x58, eye_right+0x7c, body_alt+0xa0, body+0xc4
 *   part: detect_status u32 @0, cx s16 @4, cy @6, w @8, h @0xa, conf s32 @0xc (0x24 B)
 * ============================================================================ */
static void hs_b1_part_set(volatile u8 *p, const hs_ls_det_t *d, int fw, int fh)
{
    s32 cx = ((s32)d->cx * fw + 192) / 384;
    s32 cy = ((s32)d->cy * fh + 128) / 256;
    s32 w = ((s32)d->w * fw + 192) / 384;
    s32 h = ((s32)d->h * fh + 128) / 256;
    if (w < 12) w = 12; if (h < 12) h = 12;
    *(volatile u32 *)(p + 0) = 1u;
    *(volatile s16 *)(p + 4) = (s16)cx;
    *(volatile s16 *)(p + 6) = (s16)cy;
    *(volatile s16 *)(p + 8) = (s16)w;
    *(volatile s16 *)(p + 0xa) = (s16)h;
    *(volatile s32 *)(p + 0xc) = (s32)d->score;
}

void hs_b1_apply(void *pkt)
{
    hs_state_t *s = (hs_state_t *)HS_STATE_VA;
    hs_ls_state_t *ls = hs_ls();
    volatile u8 *p = (volatile u8 *)pkt;
    u32 i, n, pick_body = 0xFFFFFFFFu, pick_head = 0xFFFFFFFFu, pick_eye = 0xFFFFFFFFu;
    u32 seq1;
    if (ls->magic != HS_LS_MAGIC) return;
    if ((ls->flags & HS_LS_FLAG_ON) == 0u) return;
    if (s->magic == HS_MAGIC && s->swap_status == 0u)
        hs_live_tick(s);
    if ((ls->flags & HS_LS_FLAG_ON) == 0u) return;
    if (p == (volatile u8 *)0) return;
    seq1 = ls->pub_seq;
    if ((seq1 & 1u) != 0u) return;
    n = ls->pub_n;
    if (n == 0u) return;                                  /* no det -> leave stock packet untouched */
    /* v3.7.1 freshness gate: never overwrite live IPU0 box with stale (>250ms) Core 2 box */
    {
        hs_bb_ctrl_t *bb_age = hs_bb_ensure();
        if (hs_bb_calc_age_ms(hs_cntvct(), bb_age->pub_cntvct) > 250u) return;
    }
    for (i = 0u; i < n && i < HS_LS_MAX_DETS; i++) {
        u8 cls = ls->pub[i].cls;
        if (cls == 0u && pick_body == 0xFFFFFFFFu) pick_body = i;
        if (cls == 1u && pick_head == 0xFFFFFFFFu) pick_head = i;
        if ((cls == 2u || cls == 3u) && pick_eye == 0xFFFFFFFFu) pick_eye = i;
    }
    if (ls->pub_seq != seq1) return;                     /* torn snapshot: skip this frame */

    /* if IPU0 had no entry at all -> rescue: write entries[0] as synthetic bird */
    if (*(volatile u32 *)(p + 0x18u) == 0u) {
        *(volatile u32 *)(p + 0x18u) = 1u;
        *(volatile s32 *)(p + 0x1c + 0x00u) = 31;          /* group_id */
        *(volatile u32 *)(p + 0x1c + 0x04u) = 0u;          /* priority_inv = PRIMARY */
        *(volatile u32 *)(p + 0x1c + 0x08u) = 2u;          /* subject_type = bird */
        *(volatile u32 *)(p + 0x1c + 0x0cu) = 0u;          /* aux_code = ANIMAL_ENTIRE */
        *(volatile u32 *)(p + 0x1c + 0x10u) = 8u;          /* face unused */
        *(volatile u32 *)(p + 0x1c + 0x34u) = 8u;          /* head unused */
        *(volatile u32 *)(p + 0x1c + 0x58u) = 8u;          /* eye_left unused */
        *(volatile u32 *)(p + 0x1c + 0x7cu) = 8u;          /* eye_right unused */
        *(volatile u32 *)(p + 0x1c + 0xa0u) = 8u;          /* body_alt unused */
        *(volatile u32 *)(p + 0x1c + 0xc4u) = 8u;          /* body unused */
        if (pick_body != 0xFFFFFFFFu) hs_b1_part_set(p + 0x1c + 0xc4, &ls->pub[pick_body], 384, 256);
        if (pick_head != 0xFFFFFFFFu) {
            hs_b1_part_set(p + 0x1c + 0x34, &ls->pub[pick_head], 384, 256);
            *(volatile u32 *)(p + 0x1c + 0x0cu) = 1u;      /* aux_code = ANIMAL_HEAD */
        }
        if (pick_eye != 0xFFFFFFFFu) {
            u32 ep = (ls->pub[pick_eye].cls == 2u) ? 0x7c : 0x58;
            hs_b1_part_set(p + 0x1c + ep, &ls->pub[pick_eye], 384, 256);
        }
        {
            hs_bb_ctrl_t *bb = hs_bb_ensure();
            bb->b1_calls++;
            bb->b1_rescue++;
            bb->last_b1_flags |= 1u;
        }
        return;
    }
    /* IPU0 bird present -> refine eye box unconditionally when we have a confident eye */
    if (pick_eye != 0xFFFFFFFFu) {
        u32 ep = (ls->pub[pick_eye].cls == 2u) ? 0x7c : 0x58;
        hs_b1_part_set(p + 0x1c + ep, &ls->pub[pick_eye], 384, 256);
        {
            hs_bb_ctrl_t *bb = hs_bb_ensure();
            bb->b1_calls++;
            bb->b1_refine++;
            bb->last_b1_flags |= 2u;
        }
    } else {
        hs_bb_ensure()->b1_calls++;
    }
}

/* ============================================================================
 * v3.7-EXIF-BB: SiteA + SiteC + DRAM 64-slot burst-safe EXIF blackbox
 *   100% read-only telemetry; zero AF/PDAF/motor control modification.
 *   - HS_BB_CTRL_VA (0x0A02409A00, 256 B): control header + counters
 *   - HS_BB_RING_VA (0x0A0240A000, 4096 B = 64 x 64 B): shutter snapshot ring
 *   - SiteA (0x40E98E74): writes 48 B rec to ring & 8 B token at [x19+0x1C]
 *   - SiteC (0x406F5948): writes 48 B rec to AFInfo2[12..59] (ring or live)
 * ============================================================================ */
typedef struct __attribute__((packed)) hs_bb_rec_s {
    u16 magic;          /* +0x00: 0x4237 ("7B" LE) */
    u8  version;        /* +0x02: 1 */
    u8  flags;          /* +0x03: b0=ring_hit b1=live_on b2=paused b3=rescue b4=refine b5=b6_rt b6..7=slot */
    u8  dram_fp;        /* +0x04: '5'/'4'/'3'/'2'/'S'/'?'/'-' */
    u8  live_phase;     /* +0x05: 0..5 */
    u8  pub_n;          /* +0x06: 0..12 */
    u8  last_diag;      /* +0x07: 0 or HS_BD_* */
    u16 ring_seq;       /* +0x08: shutter snapshot seq low 16 */
    u16 complete_cnt;   /* +0x0A: ls->complete_count low 16 */
    u16 b1_rescue_cnt;  /* +0x0C: bb->b1_rescue low 16 */
    u16 b1_refine_cnt;  /* +0x0E: bb->b1_refine low 16 */
    s16 eye_cx;         /* +0x10 */
    s16 eye_cy;         /* +0x12 */
    s16 eye_w;          /* +0x14 */
    s16 eye_h;          /* +0x16 */
    u16 eye_score;      /* +0x18 */
    u8  eye_cls;        /* +0x1A: 2=R / 3=L / 0=none */
    u8  tap_route;      /* +0x1B: 0=LCD / 3=EVF */
    s16 head_cx;        /* +0x1C */
    s16 head_cy;        /* +0x1E */
    s16 head_w;         /* +0x20 */
    s16 head_h;         /* +0x22 */
    u16 head_score;     /* +0x24 */
    s16 body_cx;        /* +0x26 */
    s16 body_cy;        /* +0x28 */
    u16 body_score;     /* +0x2A */
    u16 age_ms;         /* +0x2C: ms since pub_cntvct (cap 65535; 0xFFFF if no valid box) */
    u16 crc16;          /* +0x2E: CRC-16/CCITT-FALSE over bytes 0..45 */
} hs_bb_rec_t;
typedef char hs_bb_rec_size_check[(sizeof(hs_bb_rec_t) == 48u) ? 1 : -1];

typedef struct __attribute__((packed)) hs_bb_slot_s {
    u32 magic;          /* +0x00: HS_BB_MAGIC ('BB37') */
    u32 seq;            /* +0x04: full 32-bit monotonic seq */
    u64 cntvct;         /* +0x08: shutter snapshot CNTVCT_EL0 */
    hs_bb_rec_t rec;    /* +0x10..+0x3F: 48 B telemetry payload */
} hs_bb_slot_t;
typedef char hs_bb_slot_size_check[(sizeof(hs_bb_slot_t) == 64u) ? 1 : -1];

/* hs_bb_ctrl_t defined near top of file */

/* Volatile byte loops prevent GCC -O2 from emitting SIMD/NEON or libc memcpy/memset */
static void hs_bb_zero_bytes(void *dst, u32 n)
{
    volatile u8 *p = (volatile u8 *)dst;
    u32 i;
    for (i = 0u; i < n; i++) p[i] = 0u;
}

static void hs_bb_copy_bytes(void *dst, const void *src, u32 n)
{
    volatile u8 *d = (volatile u8 *)dst;
    const volatile u8 *s = (const volatile u8 *)src;
    u32 i;
    for (i = 0u; i < n; i++) d[i] = s[i];
}

static u16 hs_crc16_ccitt_false(const u8 *p, u32 n)
{
    u32 crc = 0xFFFFu;
    u32 i, b;
    for (i = 0u; i < n; i++) {
        crc ^= ((u32)p[i]) << 8;
        for (b = 0u; b < 8u; b++) {
            if ((crc & 0x8000u) != 0u) crc = ((crc << 1) ^ 0x1021u) & 0xFFFFu;
            else crc = (crc << 1) & 0xFFFFu;
        }
    }
    return (u16)crc;
}

static hs_bb_ctrl_t *hs_bb_ensure(void)
{
    hs_bb_ctrl_t *bb = (hs_bb_ctrl_t *)HS_BB_CTRL_VA;
    if (bb->magic != HS_BB_MAGIC) {
        hs_bb_zero_bytes((void *)HS_BB_CTRL_VA, HS_BB_CTRL_SIZE);
        bb->magic = HS_BB_MAGIC;
        bb->version = HS_BB_VERSION;
    }
    return bb;
}

static u16 hs_bb_calc_age_ms(u64 now_vct, u64 pub_vct)
{
    u64 frq, dt, secs, rem, ms;
    if (pub_vct == 0ULL) return 0xFFFFu;
    if (now_vct < pub_vct) return 0u;
    frq = hs_cntfrq();
    if (frq == 0ULL) return 0xFFFFu;
    dt = now_vct - pub_vct;
    secs = dt / frq;
    if (secs >= 66ULL) return 0xFFFFu;
    rem = dt - secs * frq;
    ms = secs * 1000ULL + (rem * 1000ULL) / frq;
    if (ms > 65535ULL) return 65535u;
    return (u16)ms;
}

static void hs_bb_build_rec(hs_bb_rec_t *rec, const hs_bb_ctrl_t *bb, u32 seq, u8 ring_hit, u64 now_vct)
{
    const hs_state_t *s = (const hs_state_t *)HS_STATE_VA;
    const hs_ls_state_t *ls = hs_ls();
    u8 active_slot = 0u, b6_rt = 0u, flags = 0u;
    u8 live_on = 0u, live_paused = 0u;
    u32 s_valid = (s->magic == HS_MAGIC) ? 1u : 0u;
    u32 ls_valid = (ls->magic == HS_LS_MAGIC) ? 1u : 0u;

    hs_bb_zero_bytes(rec, sizeof(hs_bb_rec_t));
    rec->magic = HS_BB_REC_MAGIC;
    rec->version = HS_BB_REC_VERSION;

    if (s_valid) {
        active_slot = s->active & 3u;
        b6_rt = (s->b6_rt & 1u) ? 1u : 0u;
    }
    if (ls_valid) {
        live_on = (ls->flags & HS_LS_FLAG_ON) ? 1u : 0u;
        live_paused = (ls->flags & HS_LS_FLAG_PAUSED) ? 1u : 0u;
        rec->live_phase = (u8)(ls->phase & 0xFFu);
        rec->last_diag = (u8)(ls->last_diag & 0xFFu);
        rec->complete_cnt = (u16)(ls->complete_count & 0xFFFFu);
        rec->tap_route = (u8)(ls->cur_route & 0xFFu);
    } else if (s_valid) {
        rec->last_diag = s->b6_diag;
    }

    if (ring_hit) flags |= 0x01u;
    if (live_on) flags |= 0x02u;
    if (live_paused) flags |= 0x04u;
    if ((bb->last_b1_flags & 1u) != 0u) flags |= 0x08u;
    if ((bb->last_b1_flags & 2u) != 0u) flags |= 0x10u;
    if (b6_rt) flags |= 0x20u;
    flags |= (u8)((active_slot & 3u) << 6);
    rec->flags = flags;

    rec->dram_fp = (u8)hs_dram_fp_char();
    rec->ring_seq = (u16)(seq & 0xFFFFu);
    rec->b1_rescue_cnt = (u16)(bb->b1_rescue & 0xFFFFu);
    rec->b1_refine_cnt = (u16)(bb->b1_refine & 0xFFFFu);
    rec->age_ms = 0xFFFFu;

    if (ls_valid && live_on) {
        u32 tries;
        for (tries = 0u; tries < 4u; tries++) {
            u32 seq1 = ls->pub_seq;
            u32 n, i;
            u32 pe = 0xFFFFFFFFu, ph = 0xFFFFFFFFu, pb = 0xFFFFFFFFu;
            volatile hs_bb_rec_t *vrec = (volatile hs_bb_rec_t *)rec;
            if ((seq1 & 1u) != 0u) continue;
            n = ls->pub_n;
            if (n > HS_LS_MAX_DETS) n = HS_LS_MAX_DETS;
            for (i = 0u; i < n; i++) {
                u8 cls = ls->pub[i].cls;
                if ((cls == 2u || cls == 3u) && pe == 0xFFFFFFFFu) pe = i;
                else if (cls == 1u && ph == 0xFFFFFFFFu) ph = i;
                else if ((cls == 0u || cls == 4u) && pb == 0xFFFFFFFFu) pb = i;
            }
            vrec->pub_n = (u8)n;
            if (pe != 0xFFFFFFFFu) {
                const volatile hs_ls_det_t *de = &ls->pub[pe];
                vrec->eye_cx = de->cx; vrec->eye_cy = de->cy; vrec->eye_w = de->w; vrec->eye_h = de->h;
                vrec->eye_score = de->score; vrec->eye_cls = de->cls;
            } else {
                vrec->eye_cx = 0; vrec->eye_cy = 0; vrec->eye_w = 0; vrec->eye_h = 0;
                vrec->eye_score = 0u; vrec->eye_cls = 0u;
            }
            if (ph != 0xFFFFFFFFu) {
                const volatile hs_ls_det_t *dh = &ls->pub[ph];
                vrec->head_cx = dh->cx; vrec->head_cy = dh->cy; vrec->head_w = dh->w; vrec->head_h = dh->h;
                vrec->head_score = dh->score;
            } else {
                vrec->head_cx = 0; vrec->head_cy = 0; vrec->head_w = 0; vrec->head_h = 0;
                vrec->head_score = 0u;
            }
            if (pb != 0xFFFFFFFFu) {
                const volatile hs_ls_det_t *db = &ls->pub[pb];
                vrec->body_cx = db->cx; vrec->body_cy = db->cy; vrec->body_score = db->score;
            } else {
                vrec->body_cx = 0; vrec->body_cy = 0; vrec->body_score = 0u;
            }
            if (ls->pub_seq != seq1) {
                vrec->pub_n = 0u;
                continue;
            }
            if (n > 0u) {
                vrec->age_ms = hs_bb_calc_age_ms(now_vct, bb->pub_cntvct);
            }
            break;
        }
    }

    rec->crc16 = hs_crc16_ccitt_false((const u8 *)rec, 46u);
}

void hs_exif_sitea_c(void *cap_sub)
{
    hs_bb_ctrl_t *bb;
    hs_bb_slot_t *slot;
    hs_bb_rec_t rec;
    u32 seq;
    u64 now;
    volatile u32 *tok;
    if (cap_sub == (void *)0) return;
    bb = hs_bb_ensure();
    seq = bb->wr_idx + 1u;
    if (seq == 0u) seq = 1u;
    bb->wr_idx = seq;
    bb->sitea_cnt++;
    now = hs_cntvct();
    bb->last_sitea_vct = now;

    hs_bb_build_rec(&rec, bb, seq, 1u, now);
    slot = &((hs_bb_slot_t *)HS_BB_RING_VA)[seq & HS_BB_RING_MASK];
    slot->magic = 0u;
    __asm__ volatile("dmb ishst" ::: "memory");
    slot->seq = seq;
    slot->cntvct = now;
    hs_bb_copy_bytes(&slot->rec, &rec, sizeof(hs_bb_rec_t));
    __asm__ volatile("dmb ishst" ::: "memory");
    slot->magic = HS_BB_MAGIC;

    /* Write ONLY 8 bytes at [x19 + 0x1C..+0x23], strictly inside the 36 B safe window */
    tok = (volatile u32 *)((u8 *)cap_sub + HS_BB_SITEA_TOK_OFF);
    tok[0] = HS_BB_MAGIC;
    tok[1] = seq;
}

void hs_exif_sitec_c(void *afinfo2, const void *cap_sub)
{
    hs_bb_ctrl_t *bb;
    hs_bb_rec_t rec;
    u32 hit = 0u;
    if (afinfo2 == (void *)0) return;
    bb = hs_bb_ensure();
    bb->sitec_cnt++;

    if (cap_sub != (const void *)0) {
        const volatile u32 *tok = (const volatile u32 *)((const u8 *)cap_sub + HS_BB_SITEA_TOK_OFF);
        u32 t_magic = tok[0];
        u32 t_seq = tok[1];
        if (t_magic == HS_BB_MAGIC && t_seq != 0u) {
            const hs_bb_slot_t *slot = &((const hs_bb_slot_t *)HS_BB_RING_VA)[t_seq & HS_BB_RING_MASK];
            if (slot->magic == HS_BB_MAGIC && slot->seq == t_seq && slot->rec.magic == HS_BB_REC_MAGIC) {
                hs_bb_copy_bytes(&rec, &slot->rec, sizeof(hs_bb_rec_t));
                if (hs_crc16_ccitt_false((const u8 *)&rec, 46u) == rec.crc16) {
                    hit = 1u;
                    bb->ring_hit++;
                }
            }
        }
    }

    if (!hit) {
        bb->live_fallback++;
        hs_bb_build_rec(&rec, bb, bb->wr_idx, 0u, hs_cntvct());
    }

    /* Write ONLY 48 bytes into AFInfo2[12..59] SAFE_ZERO_WINDOW */
    hs_bb_copy_bytes((u8 *)afinfo2 + HS_BB_AFINFO2_OFF, &rec, HS_BB_REC_BYTES);
}
