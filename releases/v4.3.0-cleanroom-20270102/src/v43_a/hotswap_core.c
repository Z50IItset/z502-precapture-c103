#include "v43_a_word4.h"
/* Used by the inline-veto detour in the installed v4.2 Full hotswap.
 * The untouched compiled positive fusion branches still run in their original context.
 */
uint32_t v43_birdnp_veto_enabled(void)
{
    uint32_t word = *(const volatile uint32_t *)(uintptr_t)V43_WORD4_VA;
    return v43_word4_valid(word) && (word & V43_WORD4_VETO) != 0u;
}

#ifndef V43_A_GATE_ONLY

/* hotswap_core.c — Z50II C1.03 COMBO-v3.9 hot-swap + Core 2 Slot 36 (576x384)
 * + Core 2 Slot 37 (BIRDNP_V2.BIN 96x96 ROI verifier) + v3.7 EXIF Blackbox.
 *
 * Pure freestanding C (no libc; .data/.bss/.got must be 0; 0 FP/SIMD; 0 LL/SC; built at 0x401B0000).
 */
#include "hotswap_api.h"
#include "crc32_table.inc"

typedef struct __attribute__((packed)) hs_state_s {
    u32 magic;        /* 0x00 */
    u8  active;       /* 0x04 0..2 -> E5 / V0 / V2, 3 -> B6 */
    u8  pending;      /* 0x05 */
    u8  swap_status;  /* 0x06 0 idle, 1 pending, 4 body streaming, 5 B6 wait */
    u8  hud_code;     /* 0x07 0=E5 1=V0 2=V2 3=ER 4=B6 */
    u32 hud_timer;    /* 0x08 max redraws remaining */
    u32 last_combo;   /* 0x0C previous combo_now (edge latch) */
    u32 swap_count;   /* 0x10 successful swaps */
    u32 err_code;     /* 0x14 */
    u32 err_stage;    /* 0x18 */
    u8  last_view;    /* 0x1C bit0..6=view_id(0x15..0x18), bit7=in_draw */
    u8  last_attr;    /* 0x1D cached v18 attr */
    u16 last_icon;    /* 0x1E cached v18 icon_id */
    u64 hud_start;    /* 0x20 CNTVCT_EL0 timestamp */
    /* --- v3.6 B6 probe state (40 -> 51 B, the full 0xC2 TEXT_INIT block) --- */
    u8  b6_diag;      /* 0x28 HS_BD_* -> B6:<hex> text */
    u8  b6_val;       /* 0x29 low byte / success ms (0xFE => B6:V2, 0xFF => B6:OK) */
    u8  b6_done;      /* 0x2A b6_done_cb sets 1 */
    u8  b6_win;       /* 0x2B IOMMU window used for the image-map */
    u32 b6_cb_code;   /* 0x2C b6_done_cb recorded code */
    u8  b6_rt;        /* 0x30 bit0: rt_inited (INIT_RT omitted afterwards) */
    u8  b6_seq;       /* 0x31 last req seq */
    u8  auto_b6;      /* 0x32 0..N boot ready debounce, 0xFF=done/disabled */
} hs_state_t;         /* 0x33 = 51 bytes */
typedef char hs_state_size_check[(sizeof(hs_state_t) == HS_STATE_SIZE) ? 1 : -1];

/* v3.6-BIRD576-LIVE forward declarations */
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
static void hs_bb_zero_bytes(void *dst, u32 n);
static void hs_bb_copy_bytes(void *dst, const void *src, u32 n);
void hs_exif_sitea_c(void *cap_sub);
void hs_exif_sitec_c(void *afinfo2, const void *cap_sub);

/* v3.9-BIRDNP-V2 forward declarations */
typedef struct hs_bn_state_s hs_bn_state_t;
static hs_bn_state_t *hs_bn_ensure(void);
static void hs_bn_begin(hs_state_t *s, hs_ls_state_t *ls);
static void hs_bn_stop(void);
static int  hs_bn_tick_step(hs_ls_state_t *ls);
static void hs_bn_b1_fuse(volatile u8 *pkt);
static void hs_bn_maybe_trigger(hs_ls_state_t *ls, const volatile u8 *pkt);
static void hs_bn_ui_tick(u32 sw0, u32 sw1, u32 combo_held);
static u32  hs_bn_c2_owner_get(void);
static void hs_bn_c2_owner_set(u32 owner);
static void hs_bn_read_bb_snap(u8 *out_action, u8 *out_diag, s16 *out_score, u16 *out_refine, u16 *out_veto);
void bn_done_cb(u32 code, void *req);
int  hs_bn_on(void);

static const char hs_path_b6[]  = "A:\\BIRD_V4L_576_V1.BIN";
static const char hs_path_e75[] = "A:\\PCNNP744_E75_PREVIEW.BIN";
static const char hs_path_v2[]  = "A:\\PCNNP744_V2.BIN";
static const char hs_path_v0[]  = "A:\\PCNNP744_V0.BIN";
static const char hs_path_bn[]  = "A:\\BIRDNP_V2.BIN";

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

static u64 hs_cntpct(void)
{
    u64 v;
    __asm__ volatile("mrs %0, cntpct_el0" : "=r"(v));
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
        s->magic = HS_MAGIC;
        s->active = 3;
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

    path = (next == 0u) ? hs_path_e75 : ((next == 1u) ? hs_path_v0 : hs_path_v2);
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
    if (hs_ld32((u64)(unsigned long)(hdr + 0x20)) != ((next == 0u) ? 8u : ((next == 1u) ? 0u : 2u))) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd); hs_fail_early(s, HS_ERR_VARIANT); return;
    }
    hcrc = hs_crc32(hdr, 0x3Cu);
    if (hcrc != hs_ld32((u64)(unsigned long)(hdr + 0x3Cu))) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd); hs_fail_early(s, HS_ERR_HDRCRC); return;
    }

    s->swap_status = 4u;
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
    if (len < 0x88000u && va >= 0x0A02808000ULL)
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
            t[3] = 'V'; t[4] = '2'; t[5] = '\0';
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
    q[0] = HS_B6_REQ_MAGIC;
    q[1] = HS_B6_ABI_VERSION;
    q[2] = HS_B6_FLAG_CHECK_VTABLE | (s->b6_rt ? 0u : HS_B6_FLAG_INIT_RT);
    q[3] = seq;
    q[4] = img_dsp;
    q[5] = bun_dsp;
    q[6] = HS_B6_MODEL_BYTES;
    q[7] = rt_dsp;
    q[8] = HS_B6_MODEL_ID_BIRD_C2;

    q = (volatile u32 *)HS_B6_DSPREQ_VA;
    q[0] = 2u;
    q[2] = 36u;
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

    hs_bn_c2_owner_set(HS_C2_OWN_S36);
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
            hs_bn_c2_owner_set(HS_C2_OWN_NONE);
            hs_b6_finish(s, HS_BD_TO, 0u);
        }
        return;
    }
    {
        u32 dsp_st = *(volatile u32 *)(HS_B6_DSPREQ_VA + 0x30u);
        u32 rmagic, rver, rstatus, rseq;
        u64 freq, dt;
        u32 ms;
        hs_bn_c2_owner_set(HS_C2_OWN_NONE);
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
        if (hs_live_begin(s) != 0) s->b6_val = 0xFEu;   /* live: HUD shows B6:V2 */
    }
}

/* ---------- boot auto-start readiness gate for Core 2 576x384 live ---------- */
static int hs_auto_b6_ready(u32 sw0)
{
    u64 raw, s29, graw, gpriv;
    u32 gsz;
    if ((sw0 & HS_RELEASE_HALF_MASK) != 0u) return 0;
    if (hs_ld32(HS_LS_PAUSE_SCENE_VA) == 1u) return 0;
    if (hs_ld64(HS_ARENA_BASE_PTR) != HS_ARENA_BASE_VAL) return 0;
    if (hs_ld32(HS_ID8_DONE_VA) != 1u) return 0;
    if (hs_ld32(HS_FILESRV_Q_VA + 0x48u) != HS_FILESRV_DISPATCH) return 0;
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
    return 1;
}

/* ---------- 0x40d29800 bit0-tail tick: all-mode combo edge + boot auto-B6 ---------- */
void hs_tick(void)
{
    hs_state_t *s = hs_ensure();
    u32 sw0 = hs_ld32(HS_SW0_VA);
    u32 sw1 = hs_ld32(HS_SW1_VA);
    u32 combo;

    combo = ((sw0 & HS_AEAF_LOCK_MASK) != 0u)
         && ((sw1 & HS_ISO_MASK) != 0u)
         && ((sw0 & HS_RELEASE_HALF_MASK) == 0u);
    hs_bn_ui_tick(sw0, sw1, s->last_combo | combo);

    if (s->swap_status == HS_ST_B6_WAIT) {
        hs_b6_poll(s);
        s->last_combo = combo;
        return;
    }

    if (combo != 0u && s->last_combo == 0u && s->swap_status == 0u) {
        u8 a = s->active;
        u8 next = (a >= 3u) ? 0u : (u8)(a + 1u);
        s->auto_b6 = HS_AUTO_B6_DONE;
        s->last_combo = combo;
        s->pending = next;
        if (hs_live_on())
            hs_live_stop(s);              /* 5th press: graceful stop (also restores QDATA_VEH) */
        if (next == 3u) {
            hs_b6_start(s);
        } else {
            s->swap_status = 1u;
            hs_do_swap(s, next);
        }
        return;
    }

    if (combo == 0u && s->swap_status == 0u && s->auto_b6 != HS_AUTO_B6_DONE && !hs_live_on()) {
        if (hs_auto_b6_ready(sw0)) {
            u8 cnt = (u8)(s->auto_b6 + 1u);
            if (cnt >= HS_AUTO_B6_TICKS) {
                s->auto_b6 = HS_AUTO_B6_DONE;
                s->last_combo = 0u;
                s->pending = 3u;
                hs_b6_start(s);
                return;
            }
            s->auto_b6 = cnt;
        } else {
            s->auto_b6 = 0u;
        }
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
        else if (code == 1u) { txt[0] = 'V'; txt[1] = '0'; }
        else if (code == 2u) { txt[0] = 'V'; txt[1] = '2'; }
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

/* ---------- 0x4042B620 pre-hook: show E5:5/V0:?/V2:2/B6:V2 while held, auto-clear on release ---------- */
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
    else if (code == 1u) { out_buf[0] = 'V'; out_buf[1] = '0'; }
    else if (code == 2u) { out_buf[0] = 'V'; out_buf[1] = '2'; }
    else                 { out_buf[0] = 'E'; out_buf[1] = 'R'; }
    out_buf[2] = ':';
    out_buf[3] = hs_dram_fp_char();
    out_buf[4] = '\0';
    return out_buf;
}

/* ============================================================================
 * v3.6-BIRD576-LIVE: realtime 576x384 dual-NPU fusion engine (Core 2 Slot 36)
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
    u32 pad_rest[0x5c];       /* filler to 0x400 */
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
    if (b[0] != 1u) return;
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

    /* v3.9: independent Slot 37 BIRDNP_V2 init (never fails Level 2 Slot 36) */
    hs_bn_begin(s, ls);
    return 1;
}

void hs_live_stop(hs_state_t *s)
{
    hs_ls_state_t *ls = hs_ls();
    /* Always stop Slot 37 first & restore QDATA_VEH if dirty */
    hs_bn_stop();
    if (ls->magic != HS_LS_MAGIC) return;
    if (ls->phase == HS_LS_PH_WAIT && s->b6_done == 0u) {
        ((void (*)(void *))HS_FN_CANCEL_ASYNC)((void *)HS_B6_DSPREQ_VA);
        ls->timeout_count++;
    }
    if (hs_bn_c2_owner_get() == HS_C2_OWN_S36) {
        hs_bn_c2_owner_set(HS_C2_OWN_NONE);
    }
    ls->flags &= ~(HS_LS_FLAG_ON | HS_LS_FLAG_PAUSED);
    ls->phase = HS_LS_PH_IDLE;
    ls->pub_seq = (ls->pub_seq + 1u) | 1u;
    ls->pub_n = 0u;
    ls->pub_seq = (ls->pub_seq + 1u) & ~1u;
}

/* live failure -> auto fallback to Level 1 (IPU0 V2): clear ON, show B6:<hex> briefly */
static void hs_live_fail(hs_state_t *s, u32 code)
{
    hs_ls_state_t *ls = hs_ls();
    hs_bn_stop();
    if (hs_bn_c2_owner_get() == HS_C2_OWN_S36) {
        hs_bn_c2_owner_set(HS_C2_OWN_NONE);
    }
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

/* --- cache helpers (pure inline dc; never ROM 0x40D306F0) --- */
static void hs_ls_dc_ivac(u64 va, u32 len)
{
    u64 p = va & ~63ULL;
    u64 end = va + (u64)len;
    for (; p < end; p += 64ULL) __asm__ volatile("dc ivac, %0" :: "r"(p) : "memory");
    __asm__ volatile("dsb sy" ::: "memory");
}

static void hs_bn_dc_civac(u64 va, u32 len)
{
    u64 p = va & ~63ULL;
    u64 end = va + (u64)len;
    for (; p < end; p += 64ULL) __asm__ volatile("dc civac, %0" :: "r"(p) : "memory");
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

/* --- submit step: acquires c2_owner = S36 before SubmitAsync --- */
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
    hs_bn_c2_owner_set(HS_C2_OWN_S36);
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

static void hs_ls_decode_step(hs_ls_state_t *ls)
{
    u32 st = ls->de_stage, an = ls->de_an;
    const volatile s16 *base;
    u32 gw, gh, plane, scale, nanc, aw, ah, c0, c1, ncls, ch_base;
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
    hs_bb_ensure()->pub_cntvct = hs_cntvct();
}

void hs_live_tick(hs_state_t *s)
{
    hs_ls_state_t *ls = hs_ls();
    if (ls->magic != HS_LS_MAGIC) return;
    if ((ls->flags & HS_LS_FLAG_ON) == 0u) return;
    ls->tick_count++;
    ls->flags &= ~HS_LS_FLAG_PAUSED;

    /* v3.9: if Slot 37 owns Core 2 or is executing ROI pipeline, run it exclusively */
    if (hs_bn_tick_step(ls) != 0) return;

    if (ls->phase == HS_LS_PH_READY) {
        hs_ls_tap_t t;
        if (hs_bn_c2_owner_get() != HS_C2_OWN_NONE) return;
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
        if (hs_bn_c2_owner_get() != HS_C2_OWN_NONE) return;
        hs_ls_submit(s, ls);
        ls->phase = HS_LS_PH_WAIT;
        return;
    }
    if (ls->phase == HS_LS_PH_WAIT) {
        u32 dsp_st;
        if (s->b6_done == 0u) {
            if (hs_cntvct() - ls->wait_start >= (hs_cntfrq() / 5u)) {
                ((void (*)(void *))HS_FN_CANCEL_ASYNC)((void *)HS_B6_DSPREQ_VA);
                hs_bn_c2_owner_set(HS_C2_OWN_NONE);
                ls->timeout_count++;
                hs_live_fail(s, HS_BD_LV_TO);
            }
            return;
        }
        hs_bn_c2_owner_set(HS_C2_OWN_NONE);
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
 * Hook B1 fusion: 0x410C0848 (x0 = z8_af_subject_packet_t* 0x1D28)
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
    if ((seq1 & 1u) == 0u) {
        n = ls->pub_n;
        if (n > 0u) {
            hs_bb_ctrl_t *bb_age = hs_bb_ensure();
            if (hs_bb_calc_age_ms(hs_cntvct(), bb_age->pub_cntvct) <= 250u) {
                for (i = 0u; i < n && i < HS_LS_MAX_DETS; i++) {
                    u8 cls = ls->pub[i].cls;
                    if (cls == 0u && pick_body == 0xFFFFFFFFu) pick_body = i;
                    if (cls == 1u && pick_head == 0xFFFFFFFFu) pick_head = i;
                    if ((cls == 2u || cls == 3u) && pick_eye == 0xFFFFFFFFu) pick_eye = i;
                }
                if (ls->pub_seq == seq1) {
                    if (*(volatile u32 *)(p + 0x18u) == 0u) {
                        *(volatile u32 *)(p + 0x18u) = 1u;
                        *(volatile s32 *)(p + 0x1c + 0x00u) = 31;
                        *(volatile u32 *)(p + 0x1c + 0x04u) = 0u;
                        *(volatile u32 *)(p + 0x1c + 0x08u) = 2u;
                        *(volatile u32 *)(p + 0x1c + 0x0cu) = 0u;
                        *(volatile u32 *)(p + 0x1c + 0x10u) = 8u;
                        *(volatile u32 *)(p + 0x1c + 0x34u) = 8u;
                        *(volatile u32 *)(p + 0x1c + 0x58u) = 8u;
                        *(volatile u32 *)(p + 0x1c + 0x7cu) = 8u;
                        *(volatile u32 *)(p + 0x1c + 0xa0u) = 8u;
                        *(volatile u32 *)(p + 0x1c + 0xc4u) = 8u;
                        if (pick_body != 0xFFFFFFFFu) hs_b1_part_set(p + 0x1c + 0xc4, &ls->pub[pick_body], 384, 256);
                        if (pick_head != 0xFFFFFFFFu) {
                            hs_b1_part_set(p + 0x1c + 0x34, &ls->pub[pick_head], 384, 256);
                            *(volatile u32 *)(p + 0x1c + 0x0cu) = 1u;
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
                    } else if (pick_eye != 0xFFFFFFFFu) {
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
            }
        }
    }

    /* v3.9: apply Slot 37 BIRDNP_V2 ROI refinement / conservative twig veto, then schedule next ROI */
    hs_bn_b1_fuse(p);
    hs_bn_maybe_trigger(ls, p);
}

/* ============================================================================
 * v3.9-EXIF-E7AT: SiteA + SiteC + DRAM 64-slot burst-safe EXIF blackbox
 *   Upgraded from v3.7 (version=1) -> v3.9 E7AT (version=2), 48 B AFInfo2[12..59]
 *   Pure read-only telemetry: Hot-swap + Slot 36 + Slot 37 + Hook #16 AF_S1_TELEM_VA
 * ============================================================================ */
typedef struct __attribute__((packed)) hs_af_s1_telem_s {
    s32 t_cell_eye;     /* +0x00: encoder steps (INT32_MAX = unavailable) */
    s32 t_cell_win;     /* +0x04: encoder steps (INT32_MAX = unavailable) */
    s32 t_raw_spatial;  /* +0x08: stock finalizer encoder steps */
    u32 st_cell_eye;    /* +0x0C: selected cell status */
    u32 ipu_subbox_src; /* +0x10: 0=none, 1=eye, 2=head */
    u32 s1_applied;     /* +0x14: 1 if Hook #16 applied both targets */
    u32 frame_seq;      /* +0x18: low 31b seq (!=0 valid), bit31=BUSY */
} hs_af_s1_telem_t;
typedef char hs_af_s1_telem_size_check[(sizeof(hs_af_s1_telem_t) == 28u) ? 1 : -1];

typedef struct __attribute__((packed)) hs_bb_rec_s {
    u16 magic;          /* +0x00: 0x4237 ("7B" LE) */
    u8  version;        /* +0x02: 2 (v3.9 E7AT; v3.7 was 1) */
    u8  flags;          /* +0x03: bit0=ring_hit,1=live_on,2=paused,3=rescue,4=refine,5=b6_rt,6..7=slot */
    u8  dram_fp;        /* +0x04: ASCII DRAM fingerprint */
    u8  live_phase;     /* +0x05: Slot 36 phase */
    u8  pub_n;          /* +0x06: Slot 36 published det count */
    u8  last_diag;      /* +0x07: Slot 36 last_diag */
    u16 ring_seq;       /* +0x08: SiteA monotonic sequence */
    u16 complete_cnt;   /* +0x0A: Slot 36 complete_count (low 16) */
    u16 b1_rescue_cnt;  /* +0x0C: Hook B1 rescue count */
    u16 b1_refine_cnt;  /* +0x0E: Hook B1 refine count */
    s16 eye_cx;         /* +0x10: Slot 36 eye cx */
    s16 eye_cy;         /* +0x12: Slot 36 eye cy */
    u16 eye_score;      /* +0x14: Slot 36 eye score */
    u8  eye_cls;        /* +0x16: Slot 36 eye cls (0=none, 2=R, 3=L) */
    u8  tap_route;      /* +0x17: 0=LCD, 3=EVF */
    u16 age_ms;         /* +0x18: ms since Slot 36 pub (0xFFFF=unavail) */
    u8  s37_action;     /* +0x1A: bits0..1=last_action, bit2=on,3=loaded,4=tripped,5=pub_valid */
    u8  s37_diag;       /* +0x1B: Slot 37 last_diag */
    s16 s37_score;      /* +0x1C: Slot 37 bird_logit_q12 clamped (0x7FFF=unavail) */
    u16 s37_refine_cnt; /* +0x1E: Slot 37 refine_count (low 16) */
    u16 s37_veto_cnt;   /* +0x20: Slot 37 veto_count (low 16) */
    s16 t_cell_eye;     /* +0x22: Hook #16 t_cell_eye (0x7FFF=sentinel) */
    s16 t_cell_win;     /* +0x24: Hook #16 t_cell_win (0x7FFF=sentinel) */
    s16 t_raw_spatial;  /* +0x26: Hook #16 t_raw_spatial (0x7FFF=sentinel) */
    u8  st_cell_eye;    /* +0x28: Hook #16 st_cell_eye (0xFF=sentinel) */
    u8  s1_flags;       /* +0x29: bit0=valid, bit1=s1_applied, bits2..3=subbox_src, bits4..7=seq_lo4 */
    u16 s1_seq;         /* +0x2A: Hook #16 frame_seq low 16 (0=unavail) */
    s16 head_cx;        /* +0x2C: Slot 36 head cx */
    u16 crc16;          /* +0x2E: CRC-16/CCITT-FALSE over [0..45] */
} hs_bb_rec_t;
typedef char hs_bb_rec_size_check[(sizeof(hs_bb_rec_t) == 48u) ? 1 : -1];

typedef struct __attribute__((packed)) hs_bb_slot_s {
    u32 magic;
    u32 seq;
    u64 cntvct;
    hs_bb_rec_t rec;
} hs_bb_slot_t;
typedef char hs_bb_slot_size_check[(sizeof(hs_bb_slot_t) == 64u) ? 1 : -1];

static s16 hs_bb_clamp_s16(s32 v)
{
    if (v == 0x7FFFFFFF) return HS_BB_S1_SENTINEL;
    if (v >= 32766) return (s16)32766;
    if (v <= -32768) return (s16)-32768;
    return (s16)v;
}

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
            u32 pe = 0xFFFFFFFFu, ph = 0xFFFFFFFFu;
            volatile hs_bb_rec_t *vrec = (volatile hs_bb_rec_t *)rec;
            if ((seq1 & 1u) != 0u) continue;
            n = ls->pub_n;
            if (n > HS_LS_MAX_DETS) n = HS_LS_MAX_DETS;
            for (i = 0u; i < n; i++) {
                u8 cls = ls->pub[i].cls;
                if ((cls == 2u || cls == 3u) && pe == 0xFFFFFFFFu) pe = i;
                else if (cls == 1u && ph == 0xFFFFFFFFu) ph = i;
            }
            vrec->pub_n = (u8)n;
            if (pe != 0xFFFFFFFFu) {
                const volatile hs_ls_det_t *de = &ls->pub[pe];
                vrec->eye_cx = de->cx; vrec->eye_cy = de->cy;
                vrec->eye_score = de->score; vrec->eye_cls = de->cls;
            } else {
                vrec->eye_cx = 0; vrec->eye_cy = 0;
                vrec->eye_score = 0u; vrec->eye_cls = 0u;
            }
            if (ph != 0xFFFFFFFFu) {
                const volatile hs_ls_det_t *dh = &ls->pub[ph];
                vrec->head_cx = dh->cx;
            } else {
                vrec->head_cx = 0;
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

    /* Pure read-only Slot 37 (BIRDNP_V2) telemetry snapshot */
    {
        u8 s37_act = 0u, s37_dg = 0u;
        s16 s37_sc = HS_BB_S1_SENTINEL;
        u16 s37_ref = 0u, s37_vet = 0u;
        hs_bn_read_bb_snap(&s37_act, &s37_dg, &s37_sc, &s37_ref, &s37_vet);
        rec->s37_action = s37_act;
        rec->s37_diag = s37_dg;
        rec->s37_score = s37_sc;
        rec->s37_refine_cnt = s37_ref;
        rec->s37_veto_cnt = s37_vet;
    }

    /* Pure read-only Hook #16 S1 telemetry snapshot from AF_S1_TELEM_VA (0x0A0340C070) */
    rec->t_cell_eye = HS_BB_S1_SENTINEL;
    rec->t_cell_win = HS_BB_S1_SENTINEL;
    rec->t_raw_spatial = HS_BB_S1_SENTINEL;
    rec->st_cell_eye = 0xFFu;
    rec->s1_flags = 0u;
    rec->s1_seq = 0u;
    {
        const volatile hs_af_s1_telem_t *s1 = (const volatile hs_af_s1_telem_t *)HS_AF_S1_TELEM_VA;
        u32 tries;
        for (tries = 0u; tries < 4u; tries++) {
            u32 seq1 = s1->frame_seq;
            s32 te, tw, tr;
            u32 st, src, app;
            __asm__ volatile("dmb ishld" ::: "memory");
            if (seq1 == 0u || (seq1 & HS_AF_S1_SEQ_BUSY) != 0u) continue;
            te  = s1->t_cell_eye;
            tw  = s1->t_cell_win;
            tr  = s1->t_raw_spatial;
            st  = s1->st_cell_eye;
            src = s1->ipu_subbox_src;
            app = s1->s1_applied;
            __asm__ volatile("dmb ishld" ::: "memory");
            if (s1->frame_seq != seq1) continue;
            rec->t_cell_eye    = hs_bb_clamp_s16(te);
            rec->t_cell_win    = hs_bb_clamp_s16(tw);
            rec->t_raw_spatial = hs_bb_clamp_s16(tr);
            rec->st_cell_eye   = (u8)(st & 0xFFu);
            rec->s1_flags      = (u8)(0x01u
                                    | ((app != 0u) ? 0x02u : 0u)
                                    | ((src & 3u) << 2)
                                    | ((seq1 & 0x0Fu) << 4));
            rec->s1_seq        = (u16)(seq1 & 0xFFFFu);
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

    hs_bb_copy_bytes((u8 *)afinfo2 + HS_BB_AFINFO2_OFF, &rec, HS_BB_REC_BYTES);
}

/* ============================================================================
 * v3.9-BIRDNP-V2: Core 2 Slot 37 (0x42124500) 96x96 Bird ROI Verifier
 *   - Z8M1 + Z8BN v2 loader (64B offset align, 16B RegA/RegB len align)
 *   - Route 2 QDATA_VEH borrow + Scheme A lossless ROM restore (0x41D12AD0)
 *   - Pure-integer ARM64 NV12 Cropper, Stem v2, 2x2 Max/Avg Bridge, Head v2 + DSNT
 *   - Frame-serial c2_owner mutex with Slot 36; independent one-shot trip to Level 2
 * ============================================================================ */

typedef struct __attribute__((packed)) hs_bn_z8bn_hdr_s {
    u32 magic;              /* +0x00: 'Z8BN' */
    u32 version;            /* +0x04: 2 */
    u32 flags;              /* +0x08 */
    u32 total_bytes;        /* +0x0C */
    u32 payload_crc32;      /* +0x10 */
    u32 header_crc32;       /* +0x14 */
    u32 stem_off;           /* +0x18 */
    u32 stem_bytes;         /* +0x1C */
    u32 reg1_off;           /* +0x20 */
    u32 reg1_bytes;         /* +0x24 */
    u32 head_off;           /* +0x28 */
    u32 head_bytes;         /* +0x2C */
    u16 in_w;               /* +0x30 */
    u16 in_h;               /* +0x32 */
    u16 reg1_in_stride_x;   /* +0x34 */
    u16 reg1_out_stride_x;  /* +0x36 */
    s16 stem_out_min;       /* +0x38 */
    s16 stem_out_max;       /* +0x3A */
    u16 head_feat_dim;      /* +0x3C */
    u16 head_out_dim;       /* +0x3E */
    u16 logit_rshift;       /* +0x40 */
    u16 coord_rshift;       /* +0x42 */
    u16 hm_re_ch;           /* +0x44 */
    u16 hm_le_ch;           /* +0x46 */
    u16 hm_diff_rshift;     /* +0x48 */
    u16 hm_diff_max;        /* +0x4A */
    s16 res_clamp_q15;      /* +0x4C */
    s16 bird_thresh_q12;    /* +0x4E */
    s16 eye_vis_thresh_q12; /* +0x50 */
    u16 eval_auc_x10000;    /* +0x52 */
    u32 model_build_id;     /* +0x54 */
    u32 reg2_off;           /* +0x58 */
    u32 reg2_bytes;         /* +0x5C */
    u16 reg1_w;             /* +0x60 */
    u16 reg1_h;             /* +0x62 */
    u16 reg2_w;             /* +0x64 */
    u16 reg2_h;             /* +0x66 */
    u16 reg2_in_stride_x;   /* +0x68 */
    u16 reg2_out_stride_x;  /* +0x6A */
    u16 hm_hd_ch;           /* +0x6C */
    s16 head_vis_thresh_q12;/* +0x6E */
    u8  max_pcs_used;       /* +0x70 */
    u8  stem_c1;            /* +0x71 */
    u16 flags_v2;           /* +0x72 */
    u32 reserved_v2[35];    /* +0x74..+0xFF */
} hs_bn_z8bn_hdr_t;
typedef char hs_bn_hdr_size_check[(sizeof(hs_bn_z8bn_hdr_t) == 256u) ? 1 : -1];

typedef struct __attribute__((packed)) hs_bn_v2_stem_s {
    s8  s0_w[16][9][4];
    s32 s0_bias[16];
    s32 s0_mul[16];
    s8  s0_shift[16];
    s8  s1_w[32][9][16];
    s32 s1_bias[32];
    s32 s1_mul[32];
    s8  s1_shift[32];
    s8  s2_w[64][32];
    s32 s2_bias[64];
    s32 s2_mul[64];
    s8  s2_shift[64];
    u8  pad[16];
} hs_bn_v2_stem_t;
typedef char hs_bn_stem_size_check[(sizeof(hs_bn_v2_stem_t) == HS_BN_STEM_BLOB_BYTES) ? 1 : -1];

typedef struct __attribute__((packed)) hs_bn_v2_head_s {
    s16 fc_w[HS_BN_HEAD_OUT_DIM][HS_BN_HEAD_FEAT_DIM];
    s32 fc_bias[HS_BN_HEAD_OUT_DIM];
    u16 exp_lut[HS_BN_EXP_LUT_SIZE];
    u8  pad[24];
} hs_bn_v2_head_t;
typedef char hs_bn_head_size_check[(sizeof(hs_bn_v2_head_t) == HS_BN_HEAD_BLOB_BYTES) ? 1 : -1];

typedef struct __attribute__((packed)) hs_bn_reid_req_s {
    u32 magic;
    u16 version;
    u16 opcode;
    u32 seq;
    u32 nonce;
    u32 flags;
    u32 task_id;
    u32 registry_dsp_va;
    u32 runtime_obj_va;
    u32 in_tensor_dsp_va;
    u32 out_tensor_dsp_va;
    u16 in_w;
    u16 in_h;
    u16 out_w;
    u16 out_h;
    u32 model_dsp_va;
    u32 work_dsp_va;
    u32 work_bytes;
    u32 reserved;
} hs_bn_reid_req_t;
typedef char hs_bn_req_size_check[(sizeof(hs_bn_reid_req_t) == 64u) ? 1 : -1];

typedef struct __attribute__((packed)) hs_bn_reid_resp_s {
    u32 magic;
    u16 version;
    u16 opcode;
    u32 seq;
    u32 nonce_echo;
    u32 status;
    u32 neupro_rc;
    u32 vtable_entry0;
    u32 neupro_n_tasks;
    u32 reg_magic_seen;
    u32 reg_hw_rev;
    u32 tasks_executed;
    u32 step_stage;
    u32 out_tensor_dsp_va;
    u32 dma_tokens;
    u32 reserved[2];
} hs_bn_reid_resp_t;
typedef char hs_bn_resp_size_check[(sizeof(hs_bn_reid_resp_t) == 64u) ? 1 : -1];

typedef struct __attribute__((packed)) hs_bn_dsp_req_s {
    u32 core_id;
    u32 reserved_04;
    u32 slot_id;
    u32 reserved_0c;
    u64 in_param;
    u64 out_param;
    u32 channel;
    u32 reserved_24;
    void (*callback)(u32 code, void *req);
    u32 dsp_status;
    u32 reserved_34;
    u64 reserved_38;
} hs_bn_dsp_req_t;
typedef char hs_bn_dspreq_size_check[(sizeof(hs_bn_dsp_req_t) == 64u) ? 1 : -1];

typedef struct __attribute__((packed)) hs_bn_crop_box_s {
    s32 x0_q8;
    s32 y0_q8;
    s32 w_q8;
    s32 h_q8;
} hs_bn_crop_box_t;

typedef struct __attribute__((packed)) hs_bn_result_s {
    s32 bird_logit_q12;      /* +0x00 */
    s32 re_vis_logit_q12;    /* +0x04 */
    s32 le_vis_logit_q12;    /* +0x08 */
    s32 hd_vis_logit_q12;    /* +0x0C */
    s16 re_x_q15;            /* +0x10 */
    s16 re_y_q15;            /* +0x12 */
    s16 le_x_q15;            /* +0x14 */
    s16 le_y_q15;            /* +0x16 */
    s16 hd_x_q15;            /* +0x18 */
    s16 hd_y_q15;            /* +0x1A */
    s16 twig_score_q15;      /* +0x1C */
    u8  is_bird;             /* +0x1E */
    u8  re_visible;          /* +0x1F */
    u8  le_visible;          /* +0x20 */
    u8  hd_visible;          /* +0x21 */
    u8  model_version;       /* +0x22 */
    u8  pad0;                /* +0x23 */
} hs_bn_result_t;            /* 36 B */

struct __attribute__((packed)) hs_bn_state_s {
    u32 magic;               /* +0x00: HS_BN_STATE_MAGIC ('BNV2') */
    u32 version;             /* +0x04: HS_BN_STATE_VER */
    u32 flags;               /* +0x08: HS_BN_FL_* */
    u32 phase;               /* +0x0C: HS_BN_PH_* */
    u32 c2_owner;            /* +0x10: HS_C2_OWN_* (0=NONE, 1=S36, 2=S37) */
    u32 last_diag;           /* +0x14: HS_BN_ERR_* */
    u32 last_dsp_st;         /* +0x18 */
    u32 done;                /* +0x1C: set by bn_done_cb */
    u32 cb_code;             /* +0x20 */
    u32 seq;                 /* +0x24 */
    u32 req_nonce;           /* +0x28 */
    u32 submit_count;        /* +0x2C */
    u32 complete_count;      /* +0x30 */
    u32 timeout_count;       /* +0x34 */
    u32 err_count;           /* +0x38 */
    u32 refine_count;        /* +0x3C */
    u32 veto_count;          /* +0x40 */
    u32 restore_count;       /* +0x44: Scheme A QDATA_VEH restore count */
    u64 wait_start;          /* +0x48 */
    u64 pub_cntvct;          /* +0x50 */
    u32 model_bytes;         /* +0x58 */
    u32 model_dsp;           /* +0x5C */
    u32 rega_in_dsp;         /* +0x60 */
    u32 rega_out_dsp;        /* +0x64 */
    u32 regb_in_dsp;         /* +0x68 */
    u32 regb_out_dsp;        /* +0x6C */
    u32 req_dsp;             /* +0x70 */
    u32 resp_dsp;            /* +0x74 */
    u32 dspreq_dsp;          /* +0x78 */
    u32 rt_dsp;              /* +0x7C */
    u32 rt_alt_dsp;          /* +0x80 */
    u32 rt_inited;           /* +0x84 */
    u32 pub_seq;             /* +0x88: seqlock */
    u32 pub_valid;           /* +0x8C */
    s16 roi_cx_384;          /* +0x90 */
    s16 roi_cy_256;          /* +0x92 */
    s16 roi_w_384;           /* +0x94 */
    s16 roi_h_256;           /* +0x96 */
    s16 pub_roi_cx_384;      /* +0x98 */
    s16 pub_roi_cy_256;      /* +0x9A */
    s16 pub_roi_w_384;       /* +0x9C */
    s16 pub_roi_h_256;       /* +0x9E */
    u32 cur_w;               /* +0xA0 */
    u32 cur_h;               /* +0xA4 */
    u32 pub_w;               /* +0xA8 */
    u32 pub_h;               /* +0xAC */
    hs_bn_crop_box_t cur_crop;/* +0xB0 (16 B) */
    hs_bn_crop_box_t pub_crop;/* +0xC0 (16 B) */
    hs_bn_result_t   pub_res; /* +0xD0 (36 B) */
    s16 bird_thresh_q12;     /* +0xF4 */
    u16 last_action;         /* +0xF6: HS_BN_ACT_* */
    u16 stem_cursor;         /* +0xF8: S0/S1 row or 24 + S2 channel */
    u16 trig_timed;          /* +0xFA: last_trig_cntvct is valid even at counter zero */
    u32 reserved1;           /* +0xFC: align the physical counter fields */
    u64 last_trig_cntvct;    /* +0x100: CNTPCT_EL0 at last trigger/completion */
    u64 ui_quiet_until;      /* +0x108: CNTPCT_EL0 deadline */
    u32 ui_key_words[HS_KEY_WORDS]; /* +0x110: previous keys and dials */
};
typedef char hs_bn_state_size_check[(sizeof(hs_bn_state_t) <= HS_BN_STATE_SIZE) ? 1 : -1];

static hs_bn_state_t *hs_bn_ensure(void)
{
    hs_bn_state_t *bn = (hs_bn_state_t *)HS_BN_STATE_VA;
    if (bn->magic != HS_BN_STATE_MAGIC || bn->version != HS_BN_STATE_VER) {
        hs_bb_zero_bytes((void *)HS_BN_STATE_VA, HS_BN_STATE_SIZE);
        bn->magic = HS_BN_STATE_MAGIC;
        bn->version = HS_BN_STATE_VER;
    }
    return bn;
}

static void hs_bn_ui_tick(u32 sw0, u32 sw1, u32 combo_held)
{
    hs_bn_state_t *bn = (hs_bn_state_t *)HS_BN_STATE_VA;
    u32 changed = combo_held;
    u32 i;
    if (bn->magic != HS_BN_STATE_MAGIC || bn->version != HS_BN_STATE_VER) return;
    changed |= (bn->ui_key_words[0] ^ sw0) | (bn->ui_key_words[1] ^ sw1);
    bn->ui_key_words[0] = sw0;
    bn->ui_key_words[1] = sw1;
    for (i = 2u; i < HS_KEY_WORDS; i++) {
        u32 word = hs_ld32(HS_SW0_VA + 4u * i);
        changed |= bn->ui_key_words[i] ^ word;
        bn->ui_key_words[i] = word;
    }
    if (changed != 0u) {
        u64 frq = hs_cntfrq();
        if (frq != 0u)
            bn->ui_quiet_until = hs_cntpct() + (frq * 3u) / 10u;
    }
}

static void hs_bn_read_bb_snap(u8 *out_action, u8 *out_diag, s16 *out_score, u16 *out_refine, u16 *out_veto)
{
    const volatile hs_bn_state_t *bn = (const volatile hs_bn_state_t *)HS_BN_STATE_VA;
    *out_action = 0u;
    *out_diag = 0u;
    *out_score = HS_BB_S1_SENTINEL;
    *out_refine = 0u;
    *out_veto = 0u;
    if (bn->magic != HS_BN_STATE_MAGIC) return;
    {
        u8 act = (u8)(bn->last_action & 3u);
        if ((bn->flags & HS_BN_FL_ON) != 0u) act |= 0x04u;
        if ((bn->flags & HS_BN_FL_LOADED) != 0u) act |= 0x08u;
        if ((bn->flags & HS_BN_FL_TRIPPED) != 0u) act |= 0x10u;
        if (bn->pub_valid != 0u) act |= 0x20u;
        *out_action = act;
        *out_diag = (u8)(bn->last_diag & 0xFFu);
        *out_refine = (u16)(bn->refine_count & 0xFFFFu);
        *out_veto = (u16)(bn->veto_count & 0xFFFFu);
        if (bn->pub_valid != 0u) {
            *out_score = hs_bb_clamp_s16(bn->pub_res.bird_logit_q12);
        }
    }
}

static u32 hs_bn_c2_owner_get(void)
{
    hs_bn_state_t *bn = (hs_bn_state_t *)HS_BN_STATE_VA;
    if (bn->magic != HS_BN_STATE_MAGIC) return HS_C2_OWN_NONE;
    return bn->c2_owner;
}

static void hs_bn_c2_owner_set(u32 owner)
{
    hs_bn_state_t *bn = hs_bn_ensure();
    bn->c2_owner = owner;
}

int hs_bn_on(void)
{
    hs_bn_state_t *bn = (hs_bn_state_t *)HS_BN_STATE_VA;
    return (bn->magic == HS_BN_STATE_MAGIC
            && (bn->flags & HS_BN_FL_ON) != 0u
            && (bn->flags & (HS_BN_FL_DISABLED | HS_BN_FL_TRIPPED)) == 0u) ? 1 : 0;
}

void bn_done_cb(u32 code, void *req)
{
    hs_bn_state_t *bn = (hs_bn_state_t *)HS_BN_STATE_VA;
    (void)req;
    if (bn->magic == HS_BN_STATE_MAGIC) {
        bn->cb_code = code;
        bn->done = 1u;
    }
}

/* Scheme A lossless ROM restore of QDATA_VEH (0x0A02470000 <- ROM 0x41D12AD0, 0xFE9B0 B) */
static void hs_bn_restore_qdata_veh(hs_bn_state_t *bn)
{
#if HS_BN_MODEL_USES_VEH
    if ((bn->flags & HS_BN_FL_VEH_DIRTY) != 0u) {
        ((void (*)(void *, const void *, u32))HS_MEMCPY_VA)(
            (void *)HS_BN_QDATA_VEH_VA, (const void *)HS_BN_QDATA_VEH_ROM_VA, HS_BN_QDATA_VEH_BYTES);
        hs_bn_dc_civac(HS_BN_QDATA_VEH_VA, HS_BN_QDATA_VEH_DC_BYTES);
        bn->flags &= ~(HS_BN_FL_VEH_DIRTY | HS_BN_FL_LOADED);
        bn->restore_count++;
    }
#else
    (void)bn;
#endif
}

/* Independent Slot 37 one-shot trip: NEVER calls hs_live_fail(), always releases c2_owner */
static void hs_bn_trip(hs_bn_state_t *bn, u32 diag, u32 dsp_st, int cancel_inflight)
{
    if (cancel_inflight && bn->done == 0u) {
        ((void (*)(void *))HS_FN_CANCEL_ASYNC)((void *)HS_BN_DSPREQ_VA);
    }
    if (bn->c2_owner == HS_C2_OWN_S37) {
        bn->c2_owner = HS_C2_OWN_NONE;
    }
    bn->last_diag = diag;
    bn->last_dsp_st = dsp_st;
    bn->err_count++;
    bn->flags &= ~HS_BN_FL_ON;
    bn->flags |= (HS_BN_FL_DISABLED | HS_BN_FL_ONESHOT_FAIL | HS_BN_FL_TRIPPED);
    bn->phase = HS_BN_PH_IDLE;
    bn->pub_seq = (bn->pub_seq + 1u) | 1u;
    bn->pub_valid = 0u;
    bn->pub_seq = (bn->pub_seq + 1u) & ~1u;
    hs_bn_restore_qdata_veh(bn);
}

static void hs_bn_stop(void)
{
    hs_bn_state_t *bn = (hs_bn_state_t *)HS_BN_STATE_VA;
    if (bn->magic != HS_BN_STATE_MAGIC) return;
    if (bn->c2_owner == HS_C2_OWN_S37) {
        if ((bn->phase == HS_BN_PH_PING_WAIT || bn->phase == HS_BN_PH_WAIT_REGA || bn->phase == HS_BN_PH_WAIT_REGB)
            && bn->done == 0u) {
            ((void (*)(void *))HS_FN_CANCEL_ASYNC)((void *)HS_BN_DSPREQ_VA);
        }
        bn->c2_owner = HS_C2_OWN_NONE;
    }
    bn->flags &= ~HS_BN_FL_ON;
    bn->phase = HS_BN_PH_IDLE;
    bn->stem_cursor = 0u;
    bn->pub_seq = (bn->pub_seq + 1u) | 1u;
    bn->pub_valid = 0u;
    bn->pub_seq = (bn->pub_seq + 1u) & ~1u;
    hs_bn_restore_qdata_veh(bn);
}

/* ---------- Z8M1 + Z8BN v2 loader (64B off align, 16B RegA/RegB len align) ---------- */
static int hs_bn_sec_ok(u32 off, u32 len, u32 min_len, u32 align_len_mask, u32 total)
{
    if (len < min_len) return 0;
    if (off < 256u || (off & 63u) != 0u) return 0;
    if ((len & align_len_mask) != 0u) return 0;
    if (off > total || len > (total - off)) return 0;
    return 1;
}

static int hs_bn_no_ovl(u32 o1, u32 l1, u32 o2, u32 l2)
{
    return (o1 + l1 <= o2 || o2 + l2 <= o1) ? 1 : 0;
}

static u32 hs_bn_load_model(hs_bn_state_t *bn)
{
    int fd;
    u8 m1[64];
    u32 got, m1_magic, m1_ver, m1_slot, m1_plen, m1_pcrc, m1_sub, m1_var, m1_hcrc;
    u32 off, want, c_m1, c_bn;
    const hs_bn_z8bn_hdr_t *hdr;
    u32 z_zero = 0u;
    u32 hcrc;
    u32 ra_in_b, ra_out_b, rb_in_b, rb_out_b;

    fd = ((int (*)(const char *, u32, u32))HS_SD_OPEN_VA)(hs_path_bn, 0u, 0x20u);
    if (fd < 0) return HS_BN_ERR_SDOPEN;

    got = 0u;
    if (((int (*)(int, void *, u32, u32 *))HS_SD_READ_VA)(fd, (void *)m1, 64u, &got) != 0 || got != 64u) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd);
        return HS_BN_ERR_SDREAD;
    }

    m1_magic = hs_ld32((u64)(unsigned long)(m1 + 0x00u));
    m1_ver   = hs_ld32((u64)(unsigned long)(m1 + 0x04u));
    m1_slot  = hs_ld32((u64)(unsigned long)(m1 + 0x08u));
    m1_plen  = hs_ld32((u64)(unsigned long)(m1 + 0x10u));
    m1_pcrc  = hs_ld32((u64)(unsigned long)(m1 + 0x14u));
    m1_sub   = hs_ld32((u64)(unsigned long)(m1 + 0x18u));
    m1_var   = hs_ld32((u64)(unsigned long)(m1 + 0x20u));
    m1_hcrc  = hs_ld32((u64)(unsigned long)(m1 + 0x3Cu));

    if (m1_magic != HS_BN_Z8M1_MAGIC || m1_ver != 1u || m1_slot != HS_BN_Z8M1_SLOT_ID
        || m1_sub != HS_BN_Z8BN_MAGIC || m1_var != 2u
        || m1_plen < 256u || m1_plen > HS_BN_MODEL_MAX_BYTES) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd);
        return HS_BN_ERR_M1_HDR;
    }
    if (hs_crc32(m1, 0x3Cu) != m1_hcrc) {
        ((int (*)(int))HS_SD_CLOSE_VA)(fd);
        return HS_BN_ERR_M1_HCRC;
    }

#if HS_BN_MODEL_USES_VEH
    bn->flags |= HS_BN_FL_VEH_DIRTY;
#endif

    c_m1 = 0xFFFFFFFFu;
    c_bn = 0xFFFFFFFFu;
    off = 0u;
    while (off < m1_plen) {
        want = m1_plen - off;
        if (want > 0x10000u) want = 0x10000u;
        got = 0u;
        if (((int (*)(int, void *, u32, u32 *))HS_SD_READ_VA)(fd,
                (void *)(HS_BN_MODEL_VA + off), want, &got) != 0
            || got == 0u || got > want) {
            ((int (*)(int))HS_SD_CLOSE_VA)(fd);
            return HS_BN_ERR_SDREAD;
        }
        hs_bn_dc_civac(HS_BN_MODEL_VA + off, got);
        c_m1 = hs_crc32_cont(c_m1, (const u8 *)(HS_BN_MODEL_VA + off), got);
        if (off >= 256u) {
            c_bn = hs_crc32_cont(c_bn, (const u8 *)(HS_BN_MODEL_VA + off), got);
        } else if (off + got > 256u) {
            u32 skip = 256u - off;
            c_bn = hs_crc32_cont(c_bn, (const u8 *)(HS_BN_MODEL_VA + 256u), got - skip);
        }
        off += got;
    }
    ((int (*)(int))HS_SD_CLOSE_VA)(fd);

    if ((~c_m1) != m1_pcrc) return HS_BN_ERR_M1_PCRC;

    hdr = (const hs_bn_z8bn_hdr_t *)HS_BN_MODEL_VA;
    if (hdr->magic != HS_BN_Z8BN_MAGIC || hdr->version != HS_BN_Z8BN_VERSION || hdr->total_bytes != m1_plen) {
        return HS_BN_ERR_BN_HDR;
    }
    hcrc = 0xFFFFFFFFu;
    hcrc = hs_crc32_cont(hcrc, (const u8 *)HS_BN_MODEL_VA, 0x14u);
    hcrc = hs_crc32_cont(hcrc, (const u8 *)&z_zero, 4u);
    hcrc = hs_crc32_cont(hcrc, (const u8 *)(HS_BN_MODEL_VA + 0x18u), 256u - 0x18u);
    if ((~hcrc) != hdr->header_crc32) return HS_BN_ERR_BN_HCRC;
    if ((~c_bn) != hdr->payload_crc32) return HS_BN_ERR_BN_PCRC;

    if (hdr->max_pcs_used > HS_BN_MAX_PCS) return HS_BN_ERR_PCS;

    /* Offset 64B aligned; RegA/RegB length 16B aligned (real BIRDNP_V2.BIN: 0x857F0 / 0x85D50) */
    if (!hs_bn_sec_ok(hdr->stem_off, hdr->stem_bytes, HS_BN_STEM_BLOB_BYTES, 63u, m1_plen)
        || hdr->stem_bytes != HS_BN_STEM_BLOB_BYTES
        || !hs_bn_sec_ok(hdr->reg1_off, hdr->reg1_bytes, 0x100u, 15u, m1_plen)
        || !hs_bn_sec_ok(hdr->reg2_off, hdr->reg2_bytes, 0x100u, 15u, m1_plen)
        || !hs_bn_sec_ok(hdr->head_off, hdr->head_bytes, HS_BN_HEAD_BLOB_BYTES, 63u, m1_plen)
        || hdr->head_bytes != HS_BN_HEAD_BLOB_BYTES) {
        return HS_BN_ERR_LAYOUT;
    }
    if (!hs_bn_no_ovl(hdr->stem_off, hdr->stem_bytes, hdr->reg1_off, hdr->reg1_bytes)
        || !hs_bn_no_ovl(hdr->stem_off, hdr->stem_bytes, hdr->reg2_off, hdr->reg2_bytes)
        || !hs_bn_no_ovl(hdr->stem_off, hdr->stem_bytes, hdr->head_off, hdr->head_bytes)
        || !hs_bn_no_ovl(hdr->reg1_off, hdr->reg1_bytes, hdr->reg2_off, hdr->reg2_bytes)
        || !hs_bn_no_ovl(hdr->reg1_off, hdr->reg1_bytes, hdr->head_off, hdr->head_bytes)
        || !hs_bn_no_ovl(hdr->reg2_off, hdr->reg2_bytes, hdr->head_off, hdr->head_bytes)) {
        return HS_BN_ERR_LAYOUT;
    }
    if (hdr->in_w != HS_BN_IN_W || hdr->in_h != HS_BN_IN_H
        || hdr->reg1_w != 24u || hdr->reg1_h != 24u
        || hdr->reg2_w != 12u || hdr->reg2_h != 12u
        || hdr->reg1_in_stride_x < 24u || hdr->reg1_in_stride_x > 40u
        || hdr->reg1_out_stride_x < 24u || hdr->reg1_out_stride_x > 40u
        || hdr->reg2_in_stride_x < 12u || hdr->reg2_in_stride_x > 32u
        || hdr->reg2_out_stride_x < 12u || hdr->reg2_out_stride_x > 32u
        || hdr->stem_out_min > hdr->stem_out_max
        || hdr->head_feat_dim != HS_BN_HEAD_FEAT_DIM
        || hdr->head_out_dim != HS_BN_HEAD_OUT_DIM
        || hdr->logit_rshift > 31u || hdr->coord_rshift > 31u
        || hdr->hm_re_ch >= 64u || hdr->hm_le_ch >= 64u || hdr->hm_hd_ch >= 64u
        || hdr->hm_diff_rshift > 15u || hdr->res_clamp_q15 < 0
        || hdr->stem_c1 != HS_BN_STEM_C1) {
        return HS_BN_ERR_LAYOUT;
    }

    ra_in_b  = 64u * (u32)hdr->reg1_h * (u32)hdr->reg1_in_stride_x  * 2u;
    ra_out_b = 64u * (u32)hdr->reg1_h * (u32)hdr->reg1_out_stride_x * 2u;
    rb_in_b  = 64u * (u32)hdr->reg2_h * (u32)hdr->reg2_in_stride_x  * 2u;
    rb_out_b = 64u * (u32)hdr->reg2_h * (u32)hdr->reg2_out_stride_x * 2u;
    if (ra_in_b > HS_BN_REGA_IN_CAP || ra_out_b > HS_BN_REGA_OUT_CAP
        || rb_in_b > HS_BN_REGB_IN_CAP || rb_out_b > HS_BN_REGB_OUT_CAP) {
        return HS_BN_ERR_LAYOUT;
    }

    if (hs_ld32(HS_BN_MODEL_VA + (u64)hdr->reg1_off + 0x3Cu) != HS_BN_NEUPRO_REG_MAGIC
        || hs_ld32(HS_BN_MODEL_VA + (u64)hdr->reg2_off + 0x3Cu) != HS_BN_NEUPRO_REG_MAGIC) {
        return HS_BN_ERR_REG_MAGIC;
    }

    hs_bn_dc_civac(HS_BN_MODEL_VA, m1_plen);
    bn->model_bytes = m1_plen;
    bn->bird_thresh_q12 = hdr->bird_thresh_q12;
    bn->flags |= HS_BN_FL_LOADED;
    return HS_BN_ERR_OK;
}

static void hs_bn_begin(hs_state_t *s, hs_ls_state_t *ls)
{
    hs_bn_state_t *bn = hs_bn_ensure();
    u8 wtmp = 0u;
    u32 rc;

    if ((bn->flags & (HS_BN_FL_ONESHOT_FAIL | HS_BN_FL_TRIPPED)) != 0u) return;

    if ((bn->flags & HS_BN_FL_LOADED) == 0u || hs_ld32(HS_BN_MODEL_VA) != HS_BN_Z8BN_MAGIC) {
        bn->flags &= ~HS_BN_FL_LOADED;
        rc = hs_bn_load_model(bn);
        if (rc != HS_BN_ERR_OK) {
            hs_bn_trip(bn, rc, 0u, 0);
            return;
        }
    }

    if (!hs_b6_arm2dsp(HS_BN_MODEL_VA, bn->model_bytes, &bn->model_dsp, &wtmp)
        || !hs_b6_arm2dsp(HS_BN_REGA_IN_VA, HS_BN_REGA_IN_CAP, &bn->rega_in_dsp, &wtmp)
        || !hs_b6_arm2dsp(HS_BN_REGA_OUT_VA, HS_BN_REGA_OUT_CAP, &bn->rega_out_dsp, &wtmp)
        || !hs_b6_arm2dsp(HS_BN_REGB_IN_VA, HS_BN_REGB_IN_CAP, &bn->regb_in_dsp, &wtmp)
        || !hs_b6_arm2dsp(HS_BN_REGB_OUT_VA, HS_BN_REGB_OUT_CAP, &bn->regb_out_dsp, &wtmp)
        || !hs_b6_arm2dsp(HS_BN_REQ_VA, 64u, &bn->req_dsp, &wtmp)
        || !hs_b6_arm2dsp(HS_BN_RESP_VA, 64u, &bn->resp_dsp, &wtmp)
        || !hs_b6_arm2dsp(HS_BN_DSPREQ_VA, 64u, &bn->dspreq_dsp, &wtmp)
        || !hs_b6_arm2dsp(HS_BN_RT_VA, HS_B6_RT_BYTES, &bn->rt_alt_dsp, &wtmp)) {
        hs_bn_trip(bn, HS_BN_ERR_IOMMU, 0u, 0);
        return;
    }

    bn->rt_dsp = ls->rt_dsp;
    bn->flags |= HS_BN_FL_ON;
    bn->stem_cursor = 0u;
    bn->phase = ((bn->flags & HS_BN_FL_PING_OK) != 0u) ? HS_BN_PH_IDLE : HS_BN_PH_NEED_PING;
    if (s->last_combo != 0u)
        hs_bn_ui_tick(hs_ld32(HS_SW0_VA), hs_ld32(HS_SW1_VA), s->last_combo);
}

/* ---------- Pure-integer math helpers (zero FP/SIMD) ---------- */
static s32 bn_clamp_i32(s32 v, s32 lo, s32 hi)
{
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

static s64 bn_round_rshift_sym64(s64 x, u32 shift)
{
    s64 half;
    if (shift == 0u) return x;
    if (shift >= 62u) return 0;
    half = 1LL << (shift - 1u);
    if (x >= 0) return (x + half) >> shift;
    return -(((-x) + half) >> shift);
}

static s32 bn_q31_requant(s32 acc, s32 mul_q31, s8 shift, s32 lo, s32 hi)
{
    s64 prod = (s64)acc * (s64)mul_q31;
    s32 rsh = 31 - (s32)shift;
    s64 val;
    if (rsh > 0) {
        if (rsh >= 62) {
            val = 0;
        } else {
            s64 half = 1LL << (rsh - 1);
            val = (prod >= 0) ? ((prod + half) >> rsh) : -(((-prod) + half) >> rsh);
        }
    } else if (rsh < 0) {
        s32 lsh = -rsh;
        val = (lsh < 31) ? (prod << lsh) : (prod >= 0 ? (s64)hi : (s64)lo);
    } else {
        val = prod;
    }
    return bn_clamp_i32((s32)val, lo, hi);
}

/* ---------- 1. Pure-integer 96x96 NV12 Q8 Bilinear Cropper ---------- */
static s32 bn_sample_y_q8(const volatile u8 *yp, s32 max_x, s32 max_y, s32 ys, s32 sx_q8, s32 sy_q8)
{
    s32 ix = sx_q8 >> 8, iy = sy_q8 >> 8;
    s32 fx = sx_q8 & 255, fy = sy_q8 & 255;
    s32 x0 = bn_clamp_i32(ix, 0, max_x), y0 = bn_clamp_i32(iy, 0, max_y);
    s32 x1 = bn_clamp_i32(ix + 1, 0, max_x), y1 = bn_clamp_i32(iy + 1, 0, max_y);
    const volatile u8 *r0 = yp + (u64)y0 * (u64)ys;
    const volatile u8 *r1 = yp + (u64)y1 * (u64)ys;
    s32 top = (s32)r0[x0] * (256 - fx) + (s32)r0[x1] * fx;
    s32 bot = (s32)r1[x0] * (256 - fx) + (s32)r1[x1] * fx;
    return (top * (256 - fy) + bot * fy + 32768) >> 16;
}

static void bn_sample_uv_q8(const volatile u8 *uvp, s32 max_ux, s32 max_uy, s32 uvs,
                            s32 sx_q8, s32 sy_q8, s32 *out_cb, s32 *out_cr)
{
    s32 ux_q8 = (sx_q8 - 128) >> 1, uy_q8 = (sy_q8 - 128) >> 1;
    s32 ix = ux_q8 >> 8, iy = uy_q8 >> 8;
    s32 fx = ux_q8 & 255, fy = uy_q8 & 255;
    s32 x0 = bn_clamp_i32(ix, 0, max_ux), y0 = bn_clamp_i32(iy, 0, max_uy);
    s32 x1 = bn_clamp_i32(ix + 1, 0, max_ux), y1 = bn_clamp_i32(iy + 1, 0, max_uy);
    const volatile u8 *r0 = uvp + (u64)y0 * (u64)uvs;
    const volatile u8 *r1 = uvp + (u64)y1 * (u64)uvs;
    s32 cb_top = (s32)r0[x0 * 2] * (256 - fx) + (s32)r0[x1 * 2] * fx;
    s32 cb_bot = (s32)r1[x0 * 2] * (256 - fx) + (s32)r1[x1 * 2] * fx;
    s32 cr_top = (s32)r0[x0 * 2 + 1] * (256 - fx) + (s32)r0[x1 * 2 + 1] * fx;
    s32 cr_bot = (s32)r1[x0 * 2 + 1] * (256 - fx) + (s32)r1[x1 * 2 + 1] * fx;
    *out_cb = (cb_top * (256 - fy) + cb_bot * fy + 32768) >> 16;
    *out_cr = (cr_top * (256 - fy) + cr_bot * fy + 32768) >> 16;
}

static int bn_crop_96x96_nv12(const hs_ls_state_t *ls, hs_bn_state_t *bn, s8 *out_rgb)
{
    s32 fw = (s32)ls->cur_w, fh = (s32)ls->cur_h;
    s32 ys = (s32)ls->cur_ys, uvs = (s32)ls->cur_uvs;
    const volatile u8 *yp = (const volatile u8 *)ls->cur_y;
    const volatile u8 *uvp = (const volatile u8 *)ls->cur_uv;
    s32 bcx, bcy, bw, bh, box_x0, box_y0, box_x1, box_y1;
    s32 ow_q8, oh_q8, cx_q8, cy_q8, crop_q8, cx1_q8, cy1_q8;
    s32 y_min, y_max, x_min, x_max, row;
    s32 max_x, max_y, max_ux, max_uy, oy, ox;
    s8 *dst;

    if (ls->cur_y == 0ULL || ls->cur_uv == 0ULL || fw < 16 || fh < 16) return 0;

    bcx = ((s32)bn->roi_cx_384 * fw + 192) / 384;
    bcy = ((s32)bn->roi_cy_256 * fh + 128) / 256;
    bw  = ((s32)bn->roi_w_384  * fw + 192) / 384;
    bh  = ((s32)bn->roi_h_256  * fh + 128) / 256;
    if (bw < 8) bw = 8;
    if (bh < 8) bh = 8;
    box_x0 = bcx - (bw >> 1); box_x1 = box_x0 + bw;
    box_y0 = bcy - (bh >> 1); box_y1 = box_y0 + bh;

    ow_q8 = fw << 8;
    oh_q8 = fh << 8;
    cx_q8 = (box_x0 + box_x1) << 7;
    cy_q8 = (box_y0 + box_y1) << 7;

    /* 1.65x (expand_q8=422) square crop matching 96x96 */
    crop_q8 = ((bh > bw) ? bh : bw) * 422;
    if (crop_q8 < (16 << 8)) crop_q8 = 16 << 8;
    if (crop_q8 > ow_q8) crop_q8 = ow_q8;
    if (crop_q8 > oh_q8) crop_q8 = oh_q8;
    if (crop_q8 < 256) return 0;

    cx1_q8 = bn_clamp_i32(cx_q8 - (crop_q8 >> 1), 0, ow_q8 - crop_q8);
    cy1_q8 = bn_clamp_i32(cy_q8 - (crop_q8 >> 1), 0, oh_q8 - crop_q8);

    bn->cur_crop.x0_q8 = cx1_q8;
    bn->cur_crop.y0_q8 = cy1_q8;
    bn->cur_crop.w_q8  = crop_q8;
    bn->cur_crop.h_q8  = crop_q8;
    bn->cur_w = (u32)fw;
    bn->cur_h = (u32)fh;

    /* Invalidate ROI Y/UV rows before reading ISP Layer 0 pixels */
    x_min = bn_clamp_i32((cx1_q8 >> 8) - 1, 0, fw - 1);
    x_max = bn_clamp_i32(((cx1_q8 + crop_q8) >> 8) + 2, 0, fw);
    y_min = bn_clamp_i32((cy1_q8 >> 8) - 1, 0, fh - 1);
    y_max = bn_clamp_i32(((cy1_q8 + crop_q8) >> 8) + 2, 0, fh);
    for (row = y_min; row < y_max; row++) {
        hs_ls_dc_ivac(ls->cur_y + (u64)row * (u64)ys + (u64)x_min, (u32)(x_max - x_min));
        if ((row & 1) == 0) {
            hs_ls_dc_ivac(ls->cur_uv + (u64)(row >> 1) * (u64)uvs + (u64)(x_min & ~1),
                          (u32)(((x_max - x_min) + 2) & ~1));
        }
    }

    max_x = fw - 1; max_y = fh - 1;
    max_ux = (fw >> 1) - 1; max_uy = (fh >> 1) - 1;
    dst = out_rgb;
    for (oy = 0; oy < 96; oy++) {
        s32 sy_q8 = cy1_q8 + (s32)(((s64)(2 * oy + 1) * (s64)crop_q8 + 96LL) / 192LL) - 128;
        for (ox = 0; ox < 96; ox++) {
            s32 sx_q8 = cx1_q8 + (s32)(((s64)(2 * ox + 1) * (s64)crop_q8 + 96LL) / 192LL) - 128;
            s32 yv = bn_sample_y_q8(yp, max_x, max_y, ys, sx_q8, sy_q8);
            s32 cb = 128, cr = 128, dd, ee, rr, gg, bb;
            bn_sample_uv_q8(uvp, max_ux, max_uy, uvs, sx_q8, sy_q8, &cb, &cr);
            dd = cb - 128; ee = cr - 128;
            rr = bn_clamp_i32(yv + ((359 * ee + 128) >> 8), 0, 255);
            gg = bn_clamp_i32(yv - ((88 * dd + 183 * ee + 128) >> 8), 0, 255);
            bb = bn_clamp_i32(yv + ((454 * dd + 128) >> 8), 0, 255);
            dst[0] = (s8)(rr - 128);
            dst[1] = (s8)(gg - 128);
            dst[2] = (s8)(bb - 128);
            dst += 3;
        }
    }
    return 1;
}

/* ---------- 2. Stem v2 (split into S0 in tick 1, S1+S2 in tick 2; reuses REGA_OUT) ---------- */
#define HS_BN_SCR_RGB_OFF   0u
#define HS_BN_SCR_BUF0_OFF  27648u   /* 96*96*3 */
#define HS_BN_SCR_BUF1_OFF  64512u   /* 27648 + 48*48*16 */

static void bn_stem_v2_s0(const hs_bn_v2_stem_t *stem, const s8 *in_rgb, s8 *buf0,
                         u32 first_row, u32 end_row)
{
    u32 oy, ox, oc;
    for (oy = first_row; oy < end_row; oy++) {
        s32 iy0 = (s32)(oy * 2u) - 1;
        for (ox = 0u; ox < 48u; ox++) {
            s32 ix0 = (s32)(ox * 2u) - 1;
            s8 *dst = buf0 + (oy * 48u + ox) * 16u;
            for (oc = 0u; oc < 16u; oc++) {
                s32 acc = stem->s0_bias[oc];
                s32 ky, kx;
                for (ky = 0; ky < 3; ky++) {
                    s32 iy = iy0 + ky;
                    if (iy < 0 || iy >= 96) continue;
                    for (kx = 0; kx < 3; kx++) {
                        s32 ix = ix0 + kx;
                        const s8 *px, *wt;
                        if (ix < 0 || ix >= 96) continue;
                        px = in_rgb + ((u32)iy * 96u + (u32)ix) * 3u;
                        wt = stem->s0_w[oc][ky * 3 + kx];
                        acc += (s32)px[0] * (s32)wt[0] + (s32)px[1] * (s32)wt[1] + (s32)px[2] * (s32)wt[2];
                    }
                }
                dst[oc] = (s8)bn_q31_requant(acc, stem->s0_mul[oc], stem->s0_shift[oc], 0, 127);
            }
        }
    }
}

static void bn_stem_v2_s1(const hs_bn_v2_stem_t *stem, const s8 *buf0, s8 *buf1,
                         u32 first_row, u32 end_row)
{
    u32 oy, ox, oc, ic;

    /* S1: Conv3x3 s=2 p=1 (16 -> 32) */
    for (oy = first_row; oy < end_row; oy++) {
        s32 iy0 = (s32)(oy * 2u) - 1;
        for (ox = 0u; ox < 24u; ox++) {
            s32 ix0 = (s32)(ox * 2u) - 1;
            s8 *dst = buf1 + (oy * 24u + ox) * 32u;
            for (oc = 0u; oc < 32u; oc++) {
                s32 acc = stem->s1_bias[oc];
                s32 ky, kx;
                for (ky = 0; ky < 3; ky++) {
                    s32 iy = iy0 + ky;
                    if (iy < 0 || iy >= 48) continue;
                    for (kx = 0; kx < 3; kx++) {
                        s32 ix = ix0 + kx;
                        const s8 *px, *wt;
                        if (ix < 0 || ix >= 48) continue;
                        px = buf0 + ((u32)iy * 48u + (u32)ix) * 16u;
                        wt = stem->s1_w[oc][ky * 3 + kx];
                        for (ic = 0u; ic < 16u; ic++) acc += (s32)px[ic] * (s32)wt[ic];
                    }
                }
                dst[oc] = (s8)bn_q31_requant(acc, stem->s1_mul[oc], stem->s1_shift[oc], 0, 127);
            }
        }
    }
}

static void bn_stem_v2_s2(const hs_bn_z8bn_hdr_t *hdr, const hs_bn_v2_stem_t *stem,
                         const s8 *buf1, s16 *out_rega_in, u32 first_chan, u32 end_chan)
{
    u32 oc, ic, y, x;
    u32 sx_in = (u32)hdr->reg1_in_stride_x;
    u32 ch_stride = 24u * sx_in;
    /* S2: Conv1x1 s=1 (32 -> 64) -> CHW int16 [64, 24, sx_in] */
    for (oc = first_chan; oc < end_chan; oc++) {
        s16 *dst_c = out_rega_in + oc * ch_stride;
        const s8 *wt = stem->s2_w[oc];
        for (y = 0u; y < 24u; y++) {
            s16 *row = dst_c + y * sx_in;
            for (x = 0u; x < 24u; x++) {
                const s8 *px = buf1 + (y * 24u + x) * 32u;
                s32 acc = stem->s2_bias[oc];
                for (ic = 0u; ic < 32u; ic++) acc += (s32)px[ic] * (s32)wt[ic];
                row[x] = (s16)bn_q31_requant(acc, stem->s2_mul[oc], stem->s2_shift[oc],
                                             (s32)hdr->stem_out_min, (s32)hdr->stem_out_max);
            }
            for (x = 24u; x < sx_in; x++) row[x] = 0;
        }
    }
}

/* ---------- 3. 2x2 Max/Avg Pool Bridge (RegA 24x24 -> RegB 12x12) ---------- */
static void bn_bridge_max_avg_pool2x2(const hs_bn_z8bn_hdr_t *hdr,
                                      const s16 *rega_out, s16 *regb_in)
{
    u32 ra_sx = (u32)hdr->reg1_out_stride_x;
    u32 rb_sx = (u32)hdr->reg2_in_stride_x;
    u32 ra_ch = (u32)hdr->reg1_h * ra_sx;
    u32 rb_ch = (u32)hdr->reg2_h * rb_sx;
    u32 c, y, x;
    for (c = 0u; c < 64u; c++) {
        const s16 *src = rega_out + c * ra_ch;
        s16 *dst = regb_in + c * rb_ch;
        for (y = 0u; y < (u32)hdr->reg2_h; y++) {
            const s16 *r0 = src + (2u * y) * ra_sx;
            const s16 *r1 = r0 + ra_sx;
            s16 *drow = dst + y * rb_sx;
            for (x = 0u; x < (u32)hdr->reg2_w; x++) {
                s32 v00 = (s32)r0[2u * x];
                s32 v01 = (s32)r0[2u * x + 1u];
                s32 v10 = (s32)r1[2u * x];
                s32 v11 = (s32)r1[2u * x + 1u];
                if (c < 32u) {
                    s32 m = v00;
                    if (v01 > m) m = v01;
                    if (v10 > m) m = v10;
                    if (v11 > m) m = v11;
                    drow[x] = (s16)m;
                } else {
                    s32 s = v00 + v01 + v10 + v11;
                    s32 a = (s >= 0) ? ((s + 2) >> 2) : -(((-s) + 2) >> 2);
                    drow[x] = (s16)a;
                }
            }
            for (x = (u32)hdr->reg2_w; x < rb_sx; x++) drow[x] = 0;
        }
    }
}

/* ---------- 4. Pure-integer DSNT Soft-Argmax & Head v2 (640->10 + 3x DSNT) ---------- */
static void bn_dsnt_softargmax(const s16 *hm, u32 hm_w, u32 hm_h, u32 sx,
                               const u16 *exp_lut, u32 diff_rshift, u32 diff_max,
                               s32 *out_x_q15, s32 *out_y_q15)
{
    s32 m = -32768;
    u32 y, x;
    u64 sum_w = 0ULL, sum_x = 0ULL, sum_y = 0ULL;
    u64 den_x, den_y;

    for (y = 0u; y < hm_h; y++) {
        const s16 *row = hm + y * sx;
        for (x = 0u; x < hm_w; x++) {
            s32 v = (s32)row[x];
            if (v > m) m = v;
        }
    }
    for (y = 0u; y < hm_h; y++) {
        const s16 *row = hm + y * sx;
        u64 wy = (u64)(2u * y + 1u);
        for (x = 0u; x < hm_w; x++) {
            s32 d = m - (s32)row[x];
            u32 w = 0u;
            if (d < (s32)diff_max) {
                u32 idx = (d > 0) ? ((u32)d >> diff_rshift) : 0u;
                if (idx >= HS_BN_EXP_LUT_SIZE) idx = HS_BN_EXP_LUT_SIZE - 1u;
                w = (u32)exp_lut[idx];
            }
            sum_w += (u64)w;
            sum_x += (u64)w * (u64)(2u * x + 1u);
            sum_y += (u64)w * wy;
        }
    }
    if (sum_w == 0ULL) {
        *out_x_q15 = 16384;
        *out_y_q15 = 16384;
        return;
    }
    den_x = sum_w * (u64)(2u * hm_w);
    den_y = sum_w * (u64)(2u * hm_h);
    *out_x_q15 = bn_clamp_i32((s32)((sum_x * 32768ULL + (den_x >> 1)) / den_x), 0, 32768);
    *out_y_q15 = bn_clamp_i32((s32)((sum_y * 32768ULL + (den_y >> 1)) / den_y), 0, 32768);
}

static void bn_run_head_v2(const hs_bn_z8bn_hdr_t *hdr, const hs_bn_v2_head_t *head,
                           const s16 *rega_out, const s16 *regb_out,
                           s16 *feat_buf, hs_bn_result_t *out)
{
    u32 ra_w = (u32)hdr->reg1_w, ra_h = (u32)hdr->reg1_h, ra_sx = (u32)hdr->reg1_out_stride_x;
    u32 rb_w = (u32)hdr->reg2_w, rb_h = (u32)hdr->reg2_h, rb_sx = (u32)hdr->reg2_out_stride_x;
    u32 kh = rb_h >> 1, kw = rb_w >> 1;
    s32 cell_area = (s32)(kh * kw), cell_half = cell_area >> 1;
    u32 rb_ch = rb_h * rb_sx, ra_ch = ra_h * ra_sx;
    u32 c, gy, gx, dy, dx, j, k;
    s32 logits[4], res_q15[6];
    s32 re_hx = 16384, re_hy = 16384, le_hx = 16384, le_hy = 16384, hd_hx = 16384, hd_hy = 16384;
    s32 rclamp = (s32)hdr->res_clamp_q15;
    s32 twig_diff;

    for (c = 0u; c < 64u; c++) {
        const s16 *src_c = regb_out + c * rb_ch;
        s32 sum4 = 0, gmax = -32768;
        for (gy = 0u; gy < 2u; gy++) {
            u32 y0 = gy * kh;
            for (gx = 0u; gx < 2u; gx++) {
                u32 x0 = gx * kw;
                s32 csum = 0, cmax = -32768, cavg;
                u32 idx = c * 4u + gy * 2u + gx;
                for (dy = 0u; dy < kh; dy++) {
                    const s16 *row = src_c + (y0 + dy) * rb_sx;
                    for (dx = 0u; dx < kw; dx++) {
                        s32 v = (s32)row[x0 + dx];
                        csum += v;
                        if (v > cmax) cmax = v;
                    }
                }
                cavg = (csum >= 0) ? ((csum + cell_half) / cell_area)
                                   : -(((-csum) + cell_half) / cell_area);
                feat_buf[idx]        = (s16)cavg;
                feat_buf[256u + idx] = (s16)cmax;
                sum4 += cavg;
                if (cmax > gmax) gmax = cmax;
            }
        }
        feat_buf[512u + c] = (s16)((sum4 >= 0) ? ((sum4 + 2) >> 2) : -(((-sum4) + 2) >> 2));
        feat_buf[576u + c] = (s16)gmax;
    }

    for (j = 0u; j < HS_BN_HEAD_OUT_DIM; j++) {
        s64 acc = (s64)head->fc_bias[j];
        const s16 *w_row = head->fc_w[j];
        for (k = 0u; k < HS_BN_HEAD_FEAT_DIM; k++) {
            acc += (s64)feat_buf[k] * (s64)w_row[k];
        }
        if (j < 4u) {
            logits[j] = (s32)bn_round_rshift_sym64(acc, (u32)hdr->logit_rshift);
        } else {
            s32 d = (s32)bn_round_rshift_sym64(acc, (u32)hdr->coord_rshift);
            res_q15[j - 4u] = bn_clamp_i32(d, -rclamp, rclamp);
        }
    }

    bn_dsnt_softargmax(rega_out + (u32)hdr->hm_re_ch * ra_ch, ra_w, ra_h, ra_sx,
                       head->exp_lut, (u32)hdr->hm_diff_rshift, (u32)hdr->hm_diff_max, &re_hx, &re_hy);
    bn_dsnt_softargmax(rega_out + (u32)hdr->hm_le_ch * ra_ch, ra_w, ra_h, ra_sx,
                       head->exp_lut, (u32)hdr->hm_diff_rshift, (u32)hdr->hm_diff_max, &le_hx, &le_hy);
    bn_dsnt_softargmax(rega_out + (u32)hdr->hm_hd_ch * ra_ch, ra_w, ra_h, ra_sx,
                       head->exp_lut, (u32)hdr->hm_diff_rshift, (u32)hdr->hm_diff_max, &hd_hx, &hd_hy);

    out->bird_logit_q12   = logits[0];
    out->re_vis_logit_q12 = logits[1];
    out->le_vis_logit_q12 = logits[2];
    out->hd_vis_logit_q12 = logits[3];
    out->re_x_q15 = (s16)bn_clamp_i32(re_hx + res_q15[0], 0, 32767);
    out->re_y_q15 = (s16)bn_clamp_i32(re_hy + res_q15[1], 0, 32767);
    out->le_x_q15 = (s16)bn_clamp_i32(le_hx + res_q15[2], 0, 32767);
    out->le_y_q15 = (s16)bn_clamp_i32(le_hy + res_q15[3], 0, 32767);
    out->hd_x_q15 = (s16)bn_clamp_i32(hd_hx + res_q15[4], 0, 32767);
    out->hd_y_q15 = (s16)bn_clamp_i32(hd_hy + res_q15[5], 0, 32767);

    twig_diff = (s32)hdr->bird_thresh_q12 - logits[0];
    out->twig_score_q15 = (s16)bn_clamp_i32(16384 + (twig_diff * 2), 0, 32767);
    out->is_bird        = (logits[0] >= (s32)hdr->bird_thresh_q12) ? 1u : 0u;
    out->re_visible     = (logits[1] >= (s32)hdr->eye_vis_thresh_q12) ? 1u : 0u;
    out->le_visible     = (logits[2] >= (s32)hdr->eye_vis_thresh_q12) ? 1u : 0u;
    out->hd_visible     = (logits[3] >= (s32)hdr->head_vis_thresh_q12) ? 1u : 0u;
    out->model_version  = HS_BN_Z8BN_VERSION;
    out->pad0           = 0u;
}

/* ---------- 5. Slot 37 IPC Submit / Verify & Frame-Serial State Machine ---------- */
static void bn_submit_slot37(hs_bn_state_t *bn, u16 opcode, u32 reg_dsp,
                             u32 in_dsp, u32 out_dsp, u16 in_w, u16 in_h, u16 out_w, u16 out_h)
{
    volatile hs_bn_reid_req_t *rq = (volatile hs_bn_reid_req_t *)HS_BN_REQ_VA;
    volatile hs_bn_dsp_req_t  *dq = (volatile hs_bn_dsp_req_t  *)HS_BN_DSPREQ_VA;
    u32 rt_va = bn->rt_dsp;
    u32 rflags = HS_BN_RFLAG_CHECK_VTABLE | HS_BN_RFLAG_AUTO_STRIDE;

    hs_bb_zero_bytes((void *)HS_BN_REQ_VA, 64u);
    hs_bb_zero_bytes((void *)HS_BN_RESP_VA, 64u);
    hs_bb_zero_bytes((void *)HS_BN_DSPREQ_VA, 64u);

    if (opcode == HS_BN_OP_RUN_NEUPRO_TASK) {
        if (hs_ld32(HS_B6_RT_VA) != HS_BN_ELF2_VTABLE_VA) {
            rt_va = bn->rt_alt_dsp;
            if (bn->rt_inited == 0u) {
                hs_bb_zero_bytes((void *)HS_BN_RT_VA, HS_B6_RT_BYTES);
                hs_bn_dc_civac(HS_BN_RT_VA, HS_B6_RT_BYTES);
                rflags |= HS_BN_RFLAG_INIT_RT;
            }
        }
    } else {
        rt_va = 0u;
        rflags = 0u;
    }

    bn->seq++;
    bn->req_nonce = HS_BN_NONCE_BASE ^ bn->seq;

    rq->magic = HS_BN_REQ_MAGIC;
    rq->version = HS_BN_ABI_VERSION;
    rq->opcode = opcode;
    rq->seq = bn->seq;
    rq->nonce = bn->req_nonce;
    rq->flags = rflags;
    rq->task_id = 0u;
    rq->registry_dsp_va = reg_dsp;
    rq->runtime_obj_va = rt_va;
    rq->in_tensor_dsp_va = in_dsp;
    rq->out_tensor_dsp_va = out_dsp;
    rq->in_w = in_w;
    rq->in_h = in_h;
    rq->out_w = out_w;
    rq->out_h = out_h;

    dq->core_id = HS_BN_CORE_ID;
    dq->slot_id = HS_BN_SLOT_ID;
    dq->in_param = (u64)bn->req_dsp;
    dq->out_param = (u64)bn->resp_dsp;
    dq->callback = bn_done_cb;
    dq->dsp_status = 0xDEADBEEFu;

    hs_bn_dc_civac(HS_BN_REQ_VA, 64u);
    hs_bn_dc_civac(HS_BN_RESP_VA, 64u);
    hs_bn_dc_civac(HS_BN_DSPREQ_VA, 64u);

    bn->done = 0u;
    bn->cb_code = 0u;
    bn->c2_owner = HS_C2_OWN_S37;
    bn->wait_start = hs_cntvct();
    ((void (*)(void *))HS_FN_SUBMIT_ASYNC)((void *)HS_BN_DSPREQ_VA);
    bn->submit_count++;
}

static int bn_check_resp(hs_bn_state_t *bn, int is_neupro, u32 *out_dsp_st)
{
    const volatile hs_bn_reid_resp_t *rp = (const volatile hs_bn_reid_resp_t *)HS_BN_RESP_VA;
    u32 dsp_st = *(volatile u32 *)(HS_BN_DSPREQ_VA + 0x30u);
    *out_dsp_st = dsp_st;
    hs_ls_dc_ivac(HS_BN_RESP_VA, 64u);
    if (dsp_st != 0u) return 0;
    if (rp->magic != HS_BN_RESP_MAGIC || rp->version != HS_BN_ABI_VERSION) return 0;
    if (rp->seq != bn->seq || rp->nonce_echo != (bn->req_nonce ^ HS_BN_NONCE_XOR)) return 0;
    if (rp->status != 0u) { *out_dsp_st = rp->status; return 0; }
    if (is_neupro) {
        if (rp->neupro_rc != 0u || rp->step_stage != 5u) {
            *out_dsp_st = (rp->neupro_rc != 0u) ? rp->neupro_rc : rp->step_stage;
            return 0;
        }
        if (hs_ld32(HS_B6_RT_VA) != HS_BN_ELF2_VTABLE_VA) bn->rt_inited = 1u;
    }
    return 1;
}

/* Returns 1 if Slot 37 handled this tick exclusively, 0 to let Slot 36 run. */
static int hs_bn_tick_step(hs_ls_state_t *ls)
{
    hs_bn_state_t *bn = (hs_bn_state_t *)HS_BN_STATE_VA;
    const hs_bn_z8bn_hdr_t *hdr;
    u32 dsp_st = 0u;

    if (bn->magic != HS_BN_STATE_MAGIC) return 0;
    if ((bn->flags & HS_BN_FL_ON) == 0u || (bn->flags & (HS_BN_FL_DISABLED | HS_BN_FL_TRIPPED)) != 0u) return 0;
    if (bn->phase == HS_BN_PH_IDLE) return 0;

    if (bn->phase == HS_BN_PH_NEED_PING) {
        if (ls->phase != HS_LS_PH_READY || bn->c2_owner != HS_C2_OWN_NONE) return 0;
        bn_submit_slot37(bn, HS_BN_OP_PING, 0u, 0u, 0u, 0u, 0u, 0u, 0u);
        bn->phase = HS_BN_PH_PING_WAIT;
        return 1;
    }

    if (bn->phase == HS_BN_PH_PING_WAIT) {
        if (bn->done == 0u) {
            u64 frq = hs_cntfrq();
            if (frq >= 1000000ULL && (hs_cntvct() - bn->wait_start) >= (frq / 5u)) {
                bn->timeout_count++;
                hs_bn_trip(bn, HS_BN_ERR_PING_TO, 0u, 1);
            }
            return 1;
        }
        bn->c2_owner = HS_C2_OWN_NONE;
        if (!bn_check_resp(bn, 0, &dsp_st)) {
            hs_bn_trip(bn, HS_BN_ERR_PING_BAD, dsp_st, 0);
            return 1;
        }
        bn->flags |= HS_BN_FL_PING_OK;
        bn->phase = HS_BN_PH_IDLE;
        return 1;
    }

    hdr = (const hs_bn_z8bn_hdr_t *)HS_BN_MODEL_VA;

    if (bn->phase == HS_BN_PH_CROP_STEM1) {
        s8 *scr_rgb  = (s8 *)(HS_BN_REGA_OUT_VA + HS_BN_SCR_RGB_OFF);
        s8 *scr_buf0 = (s8 *)(HS_BN_REGA_OUT_VA + HS_BN_SCR_BUF0_OFF);
        const hs_bn_v2_stem_t *stem = (const hs_bn_v2_stem_t *)(HS_BN_MODEL_VA + (u64)hdr->stem_off);
        u32 first = bn->stem_cursor;
        u32 end = first + HS_BN_S0_ROWS_PER_TICK;
        if (first == 0u && !bn_crop_96x96_nv12(ls, bn, scr_rgb)) {
            bn->last_diag = HS_BN_ERR_CROP;
            bn->phase = HS_BN_PH_IDLE;
            return 1;
        }
        if (end > 48u) end = 48u;
        bn_stem_v2_s0(stem, scr_rgb, scr_buf0, first, end);
        bn->stem_cursor = (u16)end;
        if (end == 48u) {
            bn->stem_cursor = 0u;
            bn->phase = HS_BN_PH_CROP_STEM2;
        }
        return 1;
    }

    if (bn->phase == HS_BN_PH_CROP_STEM2) {
        const s8 *scr_buf0 = (const s8 *)(HS_BN_REGA_OUT_VA + HS_BN_SCR_BUF0_OFF);
        s8 *scr_buf1       = (s8 *)(HS_BN_REGA_OUT_VA + HS_BN_SCR_BUF1_OFF);
        const hs_bn_v2_stem_t *stem = (const hs_bn_v2_stem_t *)(HS_BN_MODEL_VA + (u64)hdr->stem_off);
        u32 first = bn->stem_cursor;
        if (first < 24u) {
            u32 end = first + HS_BN_S1_ROWS_PER_TICK;
            if (end > 24u) end = 24u;
            bn_stem_v2_s1(stem, scr_buf0, scr_buf1, first, end);
            bn->stem_cursor = (u16)end;
        } else {
            u32 oc = first - 24u;
            u32 end = oc + HS_BN_S2_CHANS_PER_TICK;
            if (end > 64u) end = 64u;
            bn_stem_v2_s2(hdr, stem, scr_buf1, (s16 *)HS_BN_REGA_IN_VA, oc, end);
            bn->stem_cursor = (u16)(24u + end);
            if (end == 64u) {
                bn->stem_cursor = 0u;
                bn->phase = HS_BN_PH_SUBMIT_REGA;
            }
        }
        return 1;
    }

    if (bn->phase == HS_BN_PH_SUBMIT_REGA) {
        u32 ra_in_ch  = (u32)hdr->reg1_h * (u32)hdr->reg1_in_stride_x;
        u32 ra_out_ch = (u32)hdr->reg1_h * (u32)hdr->reg1_out_stride_x;
        if (bn->c2_owner != HS_C2_OWN_NONE) return 1;
        hs_bn_dc_civac(HS_BN_REGA_IN_VA,  64u * ra_in_ch  * 2u);
        hs_bn_dc_civac(HS_BN_REGA_OUT_VA, 64u * ra_out_ch * 2u);
        bn_submit_slot37(bn, HS_BN_OP_RUN_NEUPRO_TASK,
                         bn->model_dsp + hdr->reg1_off,
                         bn->rega_in_dsp, bn->rega_out_dsp,
                         hdr->reg1_in_stride_x, (u16)ra_in_ch,
                         hdr->reg1_out_stride_x, (u16)ra_out_ch);
        bn->phase = HS_BN_PH_WAIT_REGA;
        return 1;
    }

    if (bn->phase == HS_BN_PH_WAIT_REGA) {
        u32 ra_out_b = 64u * (u32)hdr->reg1_h * (u32)hdr->reg1_out_stride_x * 2u;
        if (bn->done == 0u) {
            u64 frq = hs_cntfrq();
            if (frq >= 1000000ULL && (hs_cntvct() - bn->wait_start) >= (frq / 20u)) {
                bn->timeout_count++;
                hs_bn_trip(bn, HS_BN_ERR_TO_REGA, 0u, 1);
            }
            return 1;
        }
        if (!bn_check_resp(bn, 1, &dsp_st)) {
            hs_bn_trip(bn, HS_BN_ERR_DSP_REGA, dsp_st, 0);
            return 1;
        }
        hs_ls_dc_ivac(HS_BN_REGA_OUT_VA, ra_out_b);
        bn->phase = HS_BN_PH_BRIDGE_REGB;
        return 1;
    }

    if (bn->phase == HS_BN_PH_BRIDGE_REGB) {
        u32 rb_in_ch  = (u32)hdr->reg2_h * (u32)hdr->reg2_in_stride_x;
        u32 rb_out_ch = (u32)hdr->reg2_h * (u32)hdr->reg2_out_stride_x;
        bn_bridge_max_avg_pool2x2(hdr, (const s16 *)HS_BN_REGA_OUT_VA, (s16 *)HS_BN_REGB_IN_VA);
        hs_bn_dc_civac(HS_BN_REGB_IN_VA,  64u * rb_in_ch  * 2u);
        hs_bn_dc_civac(HS_BN_REGB_OUT_VA, 64u * rb_out_ch * 2u);
        bn_submit_slot37(bn, HS_BN_OP_RUN_NEUPRO_TASK,
                         bn->model_dsp + hdr->reg2_off,
                         bn->regb_in_dsp, bn->regb_out_dsp,
                         hdr->reg2_in_stride_x, (u16)rb_in_ch,
                         hdr->reg2_out_stride_x, (u16)rb_out_ch);
        bn->phase = HS_BN_PH_WAIT_REGB;
        return 1;
    }

    if (bn->phase == HS_BN_PH_WAIT_REGB) {
        u32 rb_out_b = 64u * (u32)hdr->reg2_h * (u32)hdr->reg2_out_stride_x * 2u;
        if (bn->done == 0u) {
            u64 frq = hs_cntfrq();
            if (frq >= 1000000ULL && (hs_cntvct() - bn->wait_start) >= (frq / 20u)) {
                bn->timeout_count++;
                hs_bn_trip(bn, HS_BN_ERR_TO_REGB, 0u, 1);
            }
            return 1;
        }
        /* Release Core 2 ownership immediately upon Reg B completion */
        bn->c2_owner = HS_C2_OWN_NONE;
        if (!bn_check_resp(bn, 1, &dsp_st)) {
            hs_bn_trip(bn, HS_BN_ERR_DSP_REGB, dsp_st, 0);
            return 1;
        }
        hs_ls_dc_ivac(HS_BN_REGB_OUT_VA, rb_out_b);
        bn->phase = HS_BN_PH_HEAD_PUB;
        return 1;
    }

    if (bn->phase == HS_BN_PH_HEAD_PUB) {
        const hs_bn_v2_head_t *head = (const hs_bn_v2_head_t *)(HS_BN_MODEL_VA + (u64)hdr->head_off);
        hs_bn_result_t res;
        bn_run_head_v2(hdr, head, (const s16 *)HS_BN_REGA_OUT_VA, (const s16 *)HS_BN_REGB_OUT_VA,
                       (s16 *)HS_BN_REGA_IN_VA, &res);
        bn->pub_seq = (bn->pub_seq + 1u) | 1u;
        __asm__ volatile("dmb ishst" ::: "memory");
        hs_bb_copy_bytes(&bn->pub_res, &res, sizeof(hs_bn_result_t));
        hs_bb_copy_bytes(&bn->pub_crop, &bn->cur_crop, sizeof(hs_bn_crop_box_t));
        bn->pub_roi_cx_384 = bn->roi_cx_384;
        bn->pub_roi_cy_256 = bn->roi_cy_256;
        bn->pub_roi_w_384  = bn->roi_w_384;
        bn->pub_roi_h_256  = bn->roi_h_256;
        bn->pub_w = bn->cur_w;
        bn->pub_h = bn->cur_h;
        bn->pub_cntvct = hs_cntvct();
        bn->pub_valid = 1u;
        __asm__ volatile("dmb ishst" ::: "memory");
        bn->pub_seq = (bn->pub_seq + 1u) & ~1u;
        bn->complete_count++;
        bn->last_trig_cntvct = hs_cntpct();
        bn->phase = HS_BN_PH_IDLE;
        return 1;
    }

    return 0;
}

/* ---------- 6. Hook B1 Slot 37 Fusion (Sub-Pixel Eye/Head Refine & Conservative Twig Veto) ---------- */
static void bn_q15_to_384(const hs_bn_crop_box_t *c, u32 fw, u32 fh,
                          s16 x_q15, s16 y_q15, s16 *ox, s16 *oy)
{
    s64 px_q8 = (s64)c->x0_q8 + (((s64)x_q15 * (s64)c->w_q8 + 16384LL) >> 15);
    s64 py_q8 = (s64)c->y0_q8 + (((s64)y_q15 * (s64)c->h_q8 + 16384LL) >> 15);
    s64 dw = (s64)fw << 8;
    s64 dh = (s64)fh << 8;
    s32 cx = (s32)((px_q8 * 384LL + (dw >> 1)) / dw);
    s32 cy = (s32)((py_q8 * 256LL + (dh >> 1)) / dh);
    *ox = (s16)bn_clamp_i32(cx, 0, 383);
    *oy = (s16)bn_clamp_i32(cy, 0, 255);
}

static void hs_bn_b1_fuse(volatile u8 *pkt)
{
    hs_bn_state_t *bn = (hs_bn_state_t *)HS_BN_STATE_VA;
    volatile u8 *ent;
    hs_bn_result_t res;
    hs_bn_crop_box_t crop;
    s16 r_cx, r_cy, r_w, r_h;
    u32 pw, ph, seq1;
    u64 pvct;
    s32 pkt_cx = -1, pkt_cy = -1, dx, dy, lim_x, lim_y;

    if (bn->magic != HS_BN_STATE_MAGIC) return;
    if ((bn->flags & HS_BN_FL_ON) == 0u || (bn->flags & (HS_BN_FL_DISABLED | HS_BN_FL_TRIPPED)) != 0u) return;
    if (bn->pub_valid == 0u) return;
    if (*(volatile u32 *)(pkt + 0x18u) == 0u) return;

    seq1 = bn->pub_seq;
    if ((seq1 & 1u) != 0u) return;
    hs_bb_copy_bytes(&res, &bn->pub_res, sizeof(hs_bn_result_t));
    hs_bb_copy_bytes(&crop, &bn->pub_crop, sizeof(hs_bn_crop_box_t));
    r_cx = bn->pub_roi_cx_384; r_cy = bn->pub_roi_cy_256;
    r_w  = bn->pub_roi_w_384;  r_h  = bn->pub_roi_h_256;
    pw   = bn->pub_w;          ph   = bn->pub_h;
    pvct = bn->pub_cntvct;
    if (bn->pub_seq != seq1 || pw == 0u || ph == 0u) return;

    /* Freshness gate (<= 200 ms) */
    if (hs_bb_calc_age_ms(hs_cntvct(), pvct) > 200u) return;

    ent = pkt + 0x1Cu;
    if (*(volatile u32 *)(ent + 0x34u) == 1u) {
        pkt_cx = (s32)(*(volatile s16 *)(ent + 0x34u + 4u));
        pkt_cy = (s32)(*(volatile s16 *)(ent + 0x34u + 6u));
    } else if (*(volatile u32 *)(ent + 0xC4u) == 1u) {
        pkt_cx = (s32)(*(volatile s16 *)(ent + 0xC4u + 4u));
        pkt_cy = (s32)(*(volatile s16 *)(ent + 0xC4u + 6u));
    } else {
        return;
    }

    /* ROI drift gate: |roi_cx - pkt_cx| <= box_w / 4 */
    dx = (s32)r_cx - pkt_cx; if (dx < 0) dx = -dx;
    dy = (s32)r_cy - pkt_cy; if (dy < 0) dy = -dy;
    lim_x = (s32)r_w >> 2; if (lim_x < 8) lim_x = 8;
    lim_y = (s32)r_h >> 2; if (lim_y < 8) lim_y = 8;
    if (dx > lim_x || dy > lim_y) return;

    if (res.is_bird != 0u) {
        if (res.re_visible != 0u || res.le_visible != 0u) {
            if (res.re_visible != 0u) {
                s16 ex, ey;
                volatile u8 *ep = ent + 0x7Cu;
                bn_q15_to_384(&crop, pw, ph, res.re_x_q15, res.re_y_q15, &ex, &ey);
                *(volatile u32 *)(ep + 0u) = 1u;
                *(volatile s16 *)(ep + 4u) = ex;
                *(volatile s16 *)(ep + 6u) = ey;
                if (*(volatile s16 *)(ep + 8u) < 12) *(volatile s16 *)(ep + 8u) = 12;
                if (*(volatile s16 *)(ep + 10u) < 12) *(volatile s16 *)(ep + 10u) = 12;
                *(volatile s32 *)(ep + 12u) = 49152;
            }
            if (res.le_visible != 0u) {
                s16 ex, ey;
                volatile u8 *ep = ent + 0x58u;
                bn_q15_to_384(&crop, pw, ph, res.le_x_q15, res.le_y_q15, &ex, &ey);
                *(volatile u32 *)(ep + 0u) = 1u;
                *(volatile s16 *)(ep + 4u) = ex;
                *(volatile s16 *)(ep + 6u) = ey;
                if (*(volatile s16 *)(ep + 8u) < 12) *(volatile s16 *)(ep + 8u) = 12;
                if (*(volatile s16 *)(ep + 10u) < 12) *(volatile s16 *)(ep + 10u) = 12;
                *(volatile s32 *)(ep + 12u) = 49152;
            }
            bn->refine_count++;
            bn->last_action = HS_BN_ACT_REFINE_EYE;
        } else if (res.hd_visible != 0u) {
            s16 hx, hy;
            volatile u8 *hp = ent + 0x34u;
            bn_q15_to_384(&crop, pw, ph, res.hd_x_q15, res.hd_y_q15, &hx, &hy);
            *(volatile u32 *)(hp + 0u) = 1u;
            *(volatile s16 *)(hp + 4u) = hx;
            *(volatile s16 *)(hp + 6u) = hy;
            if (*(volatile s16 *)(hp + 8u) < 16) *(volatile s16 *)(hp + 8u) = 24;
            if (*(volatile s16 *)(hp + 10u) < 16) *(volatile s16 *)(hp + 10u) = 24;
            bn->refine_count++;
            bn->last_action = HS_BN_ACT_REFINE_HEAD;
        }
    } else if (res.bird_logit_q12 < (s32)bn->bird_thresh_q12 - 1024 && v43_birdnp_veto_enabled()) {
        /* Conservative twig veto: never override high-confidence eye or locked half-press */
        int has_hi_eye = 0;
        u32 le_st = *(volatile u32 *)(ent + 0x58u);
        u32 re_st = *(volatile u32 *)(ent + 0x7Cu);
        if (le_st == 1u && *(volatile s32 *)(ent + 0x58u + 12u) >= 32768) has_hi_eye = 1;
        if (re_st == 1u && *(volatile s32 *)(ent + 0x7Cu + 12u) >= 32768) has_hi_eye = 1;
        if (!has_hi_eye) {
            u32 sw0 = hs_ld32(HS_SW0_VA);
            s32 gid = *(volatile s32 *)(ent + 0x00u);
            int half_locked = ((sw0 & HS_RELEASE_HALF_MASK) != 0u && gid != 31);
            if (!half_locked) {
                *(volatile u32 *)(ent + 0x04u) = 255u; /* demote priority_inv */
                if (*(volatile u32 *)(ent + 0x34u) == 1u) *(volatile s32 *)(ent + 0x34u + 12u) = 0;
                if (*(volatile u32 *)(ent + 0xC4u) == 1u) *(volatile s32 *)(ent + 0xC4u + 12u) = 0;
                if (gid == 31) *(volatile u32 *)(pkt + 0x18u) = 0u; /* suppress synthetic twig rescue */
                bn->veto_count++;
                bn->last_action = HS_BN_ACT_VETO;
            }
        }
    }
}

static void hs_bn_maybe_trigger(hs_ls_state_t *ls, const volatile u8 *pkt)
{
    hs_bn_state_t *bn = (hs_bn_state_t *)HS_BN_STATE_VA;
    s16 cx = 0, cy = 0, bw = 0, bh = 0;
    int found = 0;
    u64 now, frq;

    if (bn->magic != HS_BN_STATE_MAGIC) return;
    if ((bn->flags & HS_BN_FL_ON) == 0u || (bn->flags & HS_BN_FL_PING_OK) == 0u) return;
    if ((bn->flags & (HS_BN_FL_DISABLED | HS_BN_FL_TRIPPED)) != 0u) return;
    if (bn->phase != HS_BN_PH_IDLE || bn->c2_owner != HS_C2_OWN_NONE) return;
    if (ls->phase != HS_LS_PH_READY || ls->cur_y == 0ULL || ls->cur_w < 384u || ls->cur_h < 256u) return;

    now = hs_cntpct();
    frq = hs_cntfrq();
    if (frq != 0u && (now < bn->ui_quiet_until ||
        (bn->trig_timed && now - bn->last_trig_cntvct < (frq * 3u + 19u) / 20u))) return;

    /* Prefer primary packet head/body box, fallback to latest Slot 36 pub box */
    if (*(const volatile u32 *)(pkt + 0x18u) > 0u) {
        const volatile u8 *ent = pkt + 0x1Cu;
        if (*(const volatile u32 *)(ent + 0x34u) == 1u) {
            cx = *(const volatile s16 *)(ent + 0x34u + 4u);
            cy = *(const volatile s16 *)(ent + 0x34u + 6u);
            bw = *(const volatile s16 *)(ent + 0x34u + 8u);
            bh = *(const volatile s16 *)(ent + 0x34u + 10u);
            found = 1;
        } else if (*(const volatile u32 *)(ent + 0xC4u) == 1u) {
            cx = *(const volatile s16 *)(ent + 0xC4u + 4u);
            cy = *(const volatile s16 *)(ent + 0xC4u + 6u);
            bw = *(const volatile s16 *)(ent + 0xC4u + 8u);
            bh = *(const volatile s16 *)(ent + 0xC4u + 10u);
            found = 1;
        }
    }
    if (!found && ls->pub_n > 0u && (ls->pub_seq & 1u) == 0u) {
        u32 i;
        for (i = 0u; i < ls->pub_n && i < HS_LS_MAX_DETS; i++) {
            if (ls->pub[i].cls == 1u || ls->pub[i].cls == 0u) {
                cx = ls->pub[i].cx; cy = ls->pub[i].cy;
                bw = ls->pub[i].w;  bh = ls->pub[i].h;
                found = 1;
                if (ls->pub[i].cls == 1u) break;
            }
        }
    }
    if (!found || bw < 1 || bh < 1) return;

    bn->roi_cx_384 = cx;
    bn->roi_cy_256 = cy;
    bn->roi_w_384  = bw;
    bn->roi_h_256  = bh;
    bn->last_trig_cntvct = now;
    bn->trig_timed = 1u;
    bn->stem_cursor = 0u;
    bn->phase = HS_BN_PH_CROP_STEM1;
}

#endif /* V43_A_GATE_ONLY */
