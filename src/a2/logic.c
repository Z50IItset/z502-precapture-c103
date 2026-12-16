/*
 * Copyright (C) 2026 Z50IItset
 * SPDX-License-Identifier: AGPL-3.0-or-later
 *
 * C1.03 A2 table-free functional 5-role logic.
 *
 * Compiled with A2_ENABLE==1 only. A2_ENABLE==0 is the pure passthrough image.
 * A2_PRE_COUNT==1 enables the experimental offline V1.2 d3 pre-count extension.
 * Absolute targets are compile-time constants (no relocations).
 */
#include <stdint.h>

typedef uint64_t u64;
typedef uint32_t u32;
typedef uint16_t u16;

#ifndef A2_ENABLE
#define A2_ENABLE 0
#endif
#ifndef A2_MODE
#define A2_MODE 1
#endif
#ifndef A2_PRE_COUNT
#define A2_PRE_COUNT 0
#endif

#define HSFC_MODE_VA      0x0a03ce7a48ull
#define C15_MODE          6u
#define C30_MODE          3u
#define M_KIND_OK         3u
#define M_Q_OFF           0x264ull
#define M_QUAL_OFF        0x28cull
#define M_TAGD_OFF        0x2a4ull
#define M_CROPBOX_OFF     0x278ull
#define M_SEL_OFF         0x2f4ull
#define R_E_OFF           0x540ull
#define R_M_OFF           0x590ull
#define R_S_OFF           0x4a0ull
#define R_CNT_OFF         0x14ull
#define R_REC_OFF         0x1cull
#define REC_STRIDE        12u
#define RAW_MEMBER_ID     2u
#define E_DESC_OFF        0x30ull
#define E_WH_OFF          0x38ull
#define E_PAY_OFF         0x40ull
#define S_DESC_OFF        0x58ull
#define S_PV_FULL         0x100ull
#define S_PV_HDP          0x120ull
#define S_PV_VGA          0x140ull
#define S_SRC_FULL        0x38ull
#define S_SRC_HDP         0xa0ull
#define S_SRC_VGA         0xc0ull
#define JPEG_TYPE         1u    /* C1.03 preview descriptor +0x00 type == 1u (donor PV_TYPE=1) */
#define HE_NUM            30ull
#define HE_DEN            80ull
#define HE_ALIGN          (~511ull)
#define DIM_MAX           9000u
#define RAW_WRITER_MODE   1u

static inline u32  ld32(u64 a) { return *(volatile u32 *)a; }
static inline u64  ld64(u64 a) { return *(volatile u64 *)a; }
static inline void st32(u64 a, u32 v) { *(volatile u32 *)a = v; }
static inline void st64(u64 a, u64 v) { *(volatile u64 *)a = v; }

/* Stock entries reached by absolute address. */
typedef u64 (*mark_fn_t)(u64, u64, u64);
typedef u64 (*keep_fn_t)(u64, u64, u64);
typedef u64 (*timer_fn_t)(u64, u64, u64, u64, u64, u64, u64, u64);
typedef u64 (*fill_fn_t)(u64, u64, u64, u64, u64, u64, u64);

#define STOCK_MARK      ((mark_fn_t)0x40f516d0ull)
#define STOCK_KEEP      ((keep_fn_t)0x4101f3e0ull)
#define STOCK_TIMER     ((timer_fn_t)0x40c7cbf8ull)
#define STOCK_FILL      ((fill_fn_t)0x40e7ca98ull)

static int gate_ok(void) {
#if A2_ENABLE == 0
    return 0;
#else
    u32 md = ld32(HSFC_MODE_VA);
    return md == C15_MODE || md == C30_MODE;  /* V1.1: C15(6) + C30(3) only */
#endif
}

static int gate_m(u64 m) {
    return m != 0 && ld32(m) == M_KIND_OK;
}

/* is_marked(R): M valid, M kind 3, M+0x28c == 3, and a RAW member (low nibble 2). */
static int is_marked(u64 r) {
    u64 m;
    u32 cnt, i;
    if (r == 0) return 0;
    m = ld64(r + R_M_OFF);
    if (!gate_m(m)) return 0;
    if (ld32(m + M_QUAL_OFF) != 3u) return 0;
    cnt = ld32(r + R_CNT_OFF);
    for (i = 0; i < cnt; i++) {
        u64 rec = r + R_REC_OFF + (u64)i * REC_STRIDE;
        if ((ld32(rec) & 0xfu) == RAW_MEMBER_ID) return 1;
    }
    return 0;
}

/* mark: admitted C15 frame -> temporarily M+0x28c = A2_MODE, call stock, restore 3. */
u64 a2_mark_c(u64 req, u64 x1, u64 x2) {
    u64 m, q, ret;
#if A2_ENABLE == 1
    if (gate_ok() && req != 0) {
        m = ld64(req + 0x18);
        q = ld64(req + 0x20);
        if (gate_m(m) && q == m + M_Q_OFF && ld32(m + M_QUAL_OFF) == 3u) {
            st32(m + M_QUAL_OFF, (u32)A2_MODE);
            ret = STOCK_MARK(req, x1, x2);
            st32(m + M_QUAL_OFF, 3u);
            return ret;
        }
    }
#endif
    return STOCK_MARK(req, x1, x2);
}

/* keep: marked frame with [R+0x540]==E -> stash E at [orig_sp], skip the free. */
u64 a2_keep_c(u64 e, u64 r, u64 orig_sp) {
#if A2_ENABLE == 1
    if (gate_ok() && e != 0 && is_marked(r) && ld64(r + R_E_OFF) == e) {
        st64(orig_sp, e);
        return 0;
    }
#endif
    return STOCK_KEEP(e, r, orig_sp);
}

/* re-store: put the stashed E back only when the slot is empty, then stock timer. */
u64 a2_restore_c(u64 orig_sp, u64 r, u64 x2, u64 x3, u64 x4, u64 x5, u64 x6, u64 x7) {
#if A2_ENABLE == 1
    if (gate_ok()) {
        u64 e = ld64(orig_sp);
        if (e != 0 && ld64(r + R_E_OFF) == 0) st64(r + R_E_OFF, e);
    }
#endif
    return STOCK_TIMER(orig_sp, r, x2, x3, x4, x5, x6, x7);
}

/* release: always the stock free; never touch S. */
u64 a2_release_c(u64 e, u64 r, u64 x2) {
    return STOCK_KEEP(e, r, x2);
}

/* one preview: empty descriptor at yd takes the complete JPEG stream at ys. */
static u32 pv_one(u64 s, u32 src_off, u32 dst_off) {
    u64 ys = s + src_off, yd = s + dst_off;
    u32 len, cap;
    /* minimal C1.03-verified criteria: target slot empty + type == 1 + 1 <= len <= cap */
    if (ld64(yd - 8) | ld64(yd) | ld64(yd + 8) | ld64(yd + 0x10)) return 0;
    len = ld32(ys + 0x10); cap = ld32(ys - 8);
    if (ld32(ys) != JPEG_TYPE) return 0;
    if (len == 0 || len > cap) return 0;
    st64(yd, ld64(ys));
    st32(yd - 8, cap);
    st32(yd + 0x10, len);
    st64(yd + 8, ld64(ys + 8));
    return 1;
}

/* fill (post-call hook): x0 carries w0 (stock writer mode return). */
u64 a2_fill_c2(u64 w0ret, u64 r, u64 s, u64 x3, u64 entry) {
    (void)x3; (void)entry;
#if A2_ENABLE == 1
    if (gate_ok() && r != 0 && s != 0 && (u32)w0ret == RAW_WRITER_MODE && is_marked(r)) {
        u64 e = ld64(r + R_E_OFF), m = ld64(r + R_M_OFF);
        if (e != 0 && ld32(m + M_SEL_OFF) != 1u && ld32(s + S_DESC_OFF) == 0) {
            u32 wh = ld32(e + E_WH_OFF);
            u32 w = wh & 0xffffu, h = wh >> 16;
            if (w != 0 && h != 0 && w <= DIM_MAX && h <= DIM_MAX) {
                u64 cbr = (HE_NUM * (u64)w * (u64)h) / HE_DEN;
                cbr &= HE_ALIGN;
                st64(s + S_DESC_OFF, ld64(e + E_DESC_OFF));
                st64(s + S_DESC_OFF + 8, (u64)wh);
                st64(s + S_DESC_OFF + 0x10, ld64(e + E_PAY_OFF));
                st32(s + S_DESC_OFF + 0x18, (u32)cbr);
                pv_one(s, S_SRC_FULL, S_PV_FULL);
                pv_one(s, S_SRC_HDP, S_PV_HDP);
                pv_one(s, S_SRC_VGA, S_PV_VGA);
                /* r6: feed the post-fill 0xC7D5 tag handlers (0x406ef9d0 / 0x406ef82c). */
                if (ld32(m + M_TAGD_OFF) == 0u) st32(m + M_TAGD_OFF, 2u);
                if (ld64(m + M_CROPBOX_OFF) == 0u) st64(m + M_CROPBOX_OFF, 0x0e8815d000080010ull);
            }
        }
    }
#endif
    return w0ret;
}

/* V1.2: pre-release frame counts (C15: 0.5s/1.0s/3.0s; C30: 0.5s/1.0s/2.0s; C60/C120 stock). */
#if A2_ENABLE == 1 && A2_PRE_COUNT == 1
u32 a2_pre_count_c(u32 opt) {
    u32 md = ld32(HSFC_MODE_VA);
    if (opt == 0u || opt > 3u) return 0u;
    if (md == C15_MODE) {
        return opt == 1u ? 8u : (opt == 2u ? 15u : 45u);
    }
    if (md == C30_MODE) {
        return opt == 1u ? 15u : (opt == 2u ? 30u : 60u);
    }
    if (md == 5u) {
        return opt == 1u ? 18u : (opt == 2u ? 30u : 60u);
    }
    if (md == 4u) {
        return opt == 1u ? 36u : (opt == 2u ? 60u : 120u);
    }
    return 0u;
}
#endif