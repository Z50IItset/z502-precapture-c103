/* Copyright (C) 2026 Z50IItset
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */
/* hotswap_api.h — Z50II C1.03 phase 13 hot-swap payload interface.
 * All addresses are the frozen C1.03 eg2295_0103d0.bi absolute VAs.
 */
#ifndef HOTSWAP_API_H
#define HOTSWAP_API_H

typedef unsigned char  u8;
typedef unsigned short u16;
typedef unsigned int   u32;
typedef unsigned long long u64;
typedef signed short s16;
typedef signed int   s32;

/* --- state block: TEXT_INIT slot 0xC2 (0x0A0340BF8E..0x0A0340BFC1), aligned 0x28 B --- */
#define HS_STATE_VA        0x0A0340BF90UL
#define HS_STATE_SIZE      51u
#define HS_MAGIC           0x34375348u   /* "HS74" little-endian */

/* state byte offsets (see data/c103_hotswap_hooks.json state.layout) */
#define HS_OFF_MAGIC       0x00
#define HS_OFF_ACTIVE      0x04
#define HS_OFF_PENDING     0x05
#define HS_OFF_STATUS      0x06
#define HS_OFF_HUDCODE     0x07
#define HS_OFF_HUDTIMER    0x08
#define HS_OFF_LASTCOMBO   0x0C
#define HS_OFF_SWAPCOUNT   0x10
#define HS_OFF_ERRCODE     0x14
#define HS_OFF_ERRSTAGE    0x18

/* --- switch state anchors (phase 12B REAL_CAMERA_VERIFIED) --- */
#define HS_SW0_VA          0x0A0334166CUL
#define HS_SW1_VA          0x0A03341670UL
#define HS_AEAF_LOCK_MASK  0x00002000u   /* SW0 bit13 ID_SW0_AEAF_LOCK */
#define HS_ISO_MASK        0x20000000u   /* SW1 bit29 ID_SW1_ISO      */
#define HS_RELEASE_HALF_MASK 0x80000000u /* SW0 bit31 ID_SW0_RELEASE_HALF */

/* --- PCNNP744 model body target / stock NOR source --- */
#define HS_BODY_VA         0x0A0124C0B0UL
#define HS_BODY_LEN        0x178E2EUL
#define HS_DC_LEN          0x178EE0UL
#define HS_STOCK_BODY_VA   0x423400B0UL

/* --- PCNNP744 DRAM live fingerprint (body+0xbc = 0x0A0124C16C) + safety gate --- */
#define HS_ARENA_BASE_PTR  0x0A02F9B8B8UL
#define HS_ARENA_BASE_VAL  0x0A00200000UL
#define HS_ID8_DONE_VA     0x0A02813760UL
#define HS_FP_VA           0x0A0124C16CUL
#define HS_FP_STOCK        0xBBB53A29u
#define HS_FP_V4           0xBBB43A25u
#define HS_FP_V3           0xBBB33A25u
#define HS_FP_V2           0xBBB43A26u
#define HS_FP_E75_VA       0x0A0126C0B0UL
#define HS_FP_E75          0xB545BCD3u

/* --- FILESRV gate --- */
#define HS_FILESRV_Q_VA    0x0A02F8CDC0UL
#define HS_FILESRV_DISPATCH 0x402E1C00UL
#define HS_SD_OPEN_VA      0x402E2C60UL
#define HS_SD_READ_VA      0x402E2D60UL
#define HS_SD_CLOSE_VA     0x402E2CC0UL
#define HS_DC_CLEAN_VA     0x40D305FCUL
#define HS_MEMCPY_VA       0x41248500UL

/* --- v18 display text path --- */
#define HS_DRAW_TEXT_VA    0x4042B620UL
#define HS_DISPLAY_MODE_VA 0x0A034145D9UL
#define HS_V18_ENTRY_VA    0x401A0000UL
#define HS_VIEW_MASK       0x7Fu
#define HS_INDRAW_BIT      0x80u

/* err codes (state.err_code) */
#define HS_ERR_OK          0u
#define HS_ERR_FILESRV     1u
#define HS_ERR_OPEN        2u
#define HS_ERR_READ        3u
#define HS_ERR_MAGIC       4u
#define HS_ERR_LEN         5u
#define HS_ERR_HDRCRC      6u
#define HS_ERR_BODYCRC     7u
#define HS_ERR_VARIANT     8u
#define HS_ERR_SHORT       9u


/* ============================================================================
 * v3.5 COMBO: Core 2 Slot 35 async OP_PING probe (zero model, read-only)
 * All addresses are the frozen Z50II C1.03 absolute VAs (STEP2 / FEASIBILITY_C).
 * ============================================================================ */
#define HS_FN_SUBMIT_ASYNC       0x40C90E40UL
#define HS_FN_CANCEL_ASYNC       0x40C91084UL
#define HS_FN_IOMMU_WIN_BASE     0x40CB8914UL
#define HS_FN_IOMMU_WIN_SIZE     0x40CB88D0UL
#define HS_FN_IOMMU_ARM2DSP      0x40CB8714UL
#define HS_FN_WS_TO_CPU          0x41151468UL
#define HS_FN_DCACHE_CIVAC       0x40D306F0UL

#define HS_LOADED_FLAGS_VA       0x0A02F8BB98UL  /* loaded_flags[]; slot2 at +2 */
#define HS_LOADED_FLAG_SLOT2_VA  0x0A02F8BB9AUL  /* loaded_flags[2] == 1 */
#define HS_LOADER_FAULT_VA       0x0A02F8BB9EUL  /* loader_fault == 0 */

/* DSP Arena: 0x0A022F0000..0x0A02470000 (1.5 MiB unused QData slot 3) */
#define HS_PING_ARENA_VA         0x0A022F0000UL
#define HS_PING_REQ_VA           0x0A022F0100UL  /* Z8Xm6ReidReq  64 B */
#define HS_PING_RESP_VA          0x0A022F0140UL  /* Z8Xm6ReidResp 64 B */
#define HS_PING_DSPREQ_VA        0x0A022F0200UL  /* Z8Xm6Core2DspReq 64 B */

#define HS_PING_REQ_MAGIC        0x50463258u     /* 'X2FP' */
#define HS_PING_RESP_MAGIC       0x52463258u     /* 'X2FR' */
#define HS_PING_ABI_VERSION      1u
#define HS_PING_OPCODE_PING      0u
#define HS_PING_NONCE            0x13572468u
#define HS_PING_NONCE_XOR        0xA55A5AA5u
#define HS_PING_NONCE_ECHO       (HS_PING_NONCE ^ HS_PING_NONCE_XOR)  /* 0xB60D7ECD */
#define HS_PING_CORE_ID          2u
#define HS_PING_SLOT_ID          37u

#define HS_ST_PING_WAIT          5u
#define HS_HUD_PING              4u

/* hs_state_t.ping_diag codes -> rendered as P:<code> (4-5 chars) */
#define HS_PD_OK      1u   /* P:OK */
#define HS_PD_L0      2u   /* P:L0 loaded_flags[2] != 1 (not loaded) */
#define HS_PD_LF      3u   /* P:LF loader_fault != 0 */
#define HS_PD_IM      4u   /* P:IM IOMMU translate failed */
#define HS_PD_TO      5u   /* P:TO 1.0 s timeout -> CancelAsync */
#define HS_PD_SDSP    6u   /* P:S<hex> dsp_status != 0 (ping_val = low byte) */
#define HS_PD_SRESP   7u   /* P:S<hex> resp.status != 0 (ping_val = low byte) */
#define HS_PD_RMAGIC  8u   /* P:RM resp.magic != 'X2FR' */
#define HS_PD_RNONCE  9u   /* P:RN nonce_echo mismatch */


/* ============================================================================
 * v3.6 COMBO: Core 2 Slot 36 BIRD_V4L_576_V1 single-frame inference probe
 * ============================================================================ */
#define HS_CORE2_MGR_GLOBAL_VA    0x0A03CF2CA0UL  /* u64 -> Slot29 in_param desc (norm 0x0A..) */
#define HS_S29_MAGIC              0x10800u        /* *(u32*)desc (Z8_C2_SLOT29_MAGIC_SIZE) */
#define HS_S29_GPRIV_OFF          0x38u
#define HS_S29_GPRIV_SZ_OFF       0x40u
#define HS_B6_GPRIVATE_MIN        0x384D00u       /* Z8_C2_GPRIVATE_MIN_BYTES */
#define HS_B6_SAFE_SPAN           0x32E6C0u       /* Z8 Z8_FC2Z_CDNN_ARENA_LIMIT (3335872) */

#define HS_B6_MODEL_VA            0x0A022F0000UL
#define HS_B6_MODEL_BYTES         0x118E40u
#define HS_B6_HDR_BYTES           1024u
#define HS_B6_BC2U_MAGIC          0x55324342u
#define HS_B6_BC2U_VER            5u
#define HS_B6_NREGS               5u
#define HS_B6_IN_W                576u
#define HS_B6_IN_H                384u
#define HS_B6_IMG_BYTES           0xA2000u
#define HS_B6_PEAK_ARENA          0x2F46C0u
#define HS_B6_OFF_CRS             0x2BE80u
#define HS_B6_OFF_FINE            0x2F640u
#define HS_B6_OVL_OFF             0x146000u
#define HS_B6_OVL_END             0x1E8000u

#define HS_B6_REQ_VA              0x0A02408E40UL
#define HS_B6_RESP_VA             0x0A02408E80UL
#define HS_B6_DSPREQ_VA           0x0A02409040UL
#define HS_B6_RT_VA               0x0A02409080UL
#define HS_B6_RT_BYTES            256u

#define HS_B6_REQ_MAGIC           0x5152314Du   /* 'M1RQ' */
#define HS_B6_RESP_MAGIC          0x5352314Du   /* 'M1RS' */
#define HS_B6_ABI_VERSION         1u
#define HS_B6_FLAG_INIT_RT        1u
#define HS_B6_FLAG_PING           2u
#define HS_B6_FLAG_CHECK_VTABLE   4u
#define HS_B6_MODEL_ID_BIRD_C2    2u

#define HS_HUD_B6                 4u            /* v3.5 HS_HUD_PING numeric slot, now B6 text */
#define HS_ST_B6_WAIT             5u

/* v3.6 HUD 5-char diagnostics: B6:xx (hex byte), B6:OK / B6:nn, B6:.. */
#define HS_BD_OK          1u
#define HS_BD_L0          2u
#define HS_BD_LF          3u
#define HS_BD_MGR         4u
#define HS_BD_S29         5u
#define HS_BD_GPV         6u
#define HS_BD_GPC         7u
#define HS_BD_OVL         8u
#define HS_BD_IM          9u
#define HS_BD_SDOPEN      0x0Au
#define HS_BD_SDREAD      0x0Bu
#define HS_BD_MAGIC       0x0Cu
#define HS_BD_VER         0x0Du
#define HS_BD_HLEN        0x0Eu
#define HS_BD_HCRC        0x0Fu
#define HS_BD_PCRC        0x10u
#define HS_BD_GEOM        0x11u
#define HS_BD_RT          0x12u
#define HS_BD_DSP         0x13u
#define HS_BD_RMAG        0x14u
#define HS_BD_RSTAT       0x15u
#define HS_BD_RSEQ        0x16u
#define HS_BD_TO          0x17u
#define HS_BD_RVER        0x18u

/* ============================================================================
 * v3.6-BIRD576-LIVE: realtime 576x384 dual-NPU fusion (Core2 Slot36)
 * ----------------------------------------------------------------------------
 * LS state block sits in the free tail of the proven 1.5 MiB slot3 arena:
 *   0x0A02409200 .. 0x0A02409A00 (0x800 B), AFTER v3.6.1 req/resp/dspreq/rt
 *   (0x0A02408E40..0x0A02409180) and BEFORE stock QDATA 0x0A02470000.
 * ============================================================================ */
#define HS_LS_STATE_VA      0x0A02409200UL
#define HS_LS_STATE_SIZE    0x800u
#define HS_LS_MAGIC         0x3637354Cu   /* 'L576' little-endian */
#define HS_LS_VERSION       1u

#define HS_LS_FLAG_ON       1u
#define HS_LS_FLAG_PAUSED   2u

#define HS_LS_PH_IDLE       0u
#define HS_LS_PH_READY      1u
#define HS_LS_PH_SAMPLE     2u
#define HS_LS_PH_SUBMIT     3u
#define HS_LS_PH_WAIT       4u
#define HS_LS_PH_DECODE     5u

#define HS_LS_W             576u
#define HS_LS_H             384u
#define HS_LS_SAMPLE_ROWS   96u
#define HS_LS_MAX_DETS      12u
#define HS_LS_MAX_CAND      24u

#define HS_LS_PAUSE_SCENE_VA 0x0A02835B74UL  /* UI scene enum; 1=playback (phase12a) */

/* live-only diagnostics (same B6:<hex> 5-char channel) */
#define HS_BD_LV_TO         0x19u   /* wait timeout -> CancelAsync */
#define HS_BD_LV_DSP        0x1Au
#define HS_BD_LV_RMAG       0x1Bu
#define HS_BD_LV_RSTAT      0x1Cu
#define HS_BD_LV_RSEQ       0x1Du
#define HS_BD_LV_TAP        0x1Eu
#define HS_BD_LV_DEC        0x1Fu

/* new hook sites (Z50II C1.03) - must match build_combo_v36_bird576_live.py */
#define HS_LIVE_TAP_SITE    0x40E65DE8UL   /* bl 0x40CD9C64 (layer0 enqueue) */
#define HS_LIVE_TAP_CALLEE  0x40CD9C64UL
#define HS_B1_SITE          0x410C0848UL   /* bl 0x410DB370 (AF subject packet exit) */
#define HS_B1_CALLEE        0x410DB370UL
#define HS_LS_TAP_ORIG_WORD 0x97F9CF9FUL
#define HS_B1_ORIG_WORD     0x94006ACAUL

/* ============================================================================
 * v3.7-EXIF-BB: SiteA + SiteC + DRAM 64-slot burst-safe EXIF blackbox
 *   HS_BB_CTRL_VA : 0x0A02409A00..0x0A02409AFF (256 B control header)
 *   HS_BB_RING_VA : 0x0A0240A000..0x0A0240AFFF (4096 B = 64 slots x 64 B)
 *   P10_EXIF_SITEA: 0x40E98E74 (str w8, [x19, #0x4c] = 0xB9004E68)
 *   P11_EXIF_SITEC: 0x406F5948 (strb w9, [x21, #0x4a] = 0x39012AA9)
 * ============================================================================ */
#define HS_BB_CTRL_VA       0x0A02409A00UL
#define HS_BB_CTRL_SIZE     0x100u
#define HS_BB_RING_VA       0x0A0240A000UL
#define HS_BB_RING_SLOTS    64u
#define HS_BB_RING_MASK     63u
#define HS_BB_MAGIC         0x37334242u   /* "BB37" little-endian */
#define HS_BB_VERSION       1u
#define HS_BB_REC_MAGIC     0x4237u       /* "7B" little-endian */
#define HS_BB_REC_VERSION   1u
#define HS_BB_REC_BYTES     48u
#define HS_BB_SITEA_TOK_OFF 0x1Cu         /* 8 B inside safe 36 B [x19+0x1C..+0x3F] */
#define HS_BB_AFINFO2_OFF   12u           /* AFInfo2[12..59] 48 B SAFE_ZERO_WINDOW */

#define HS_EXIF_SITEA_VA    0x40E98E74UL
#define HS_EXIF_SITEA_ORIG  0xB9004E68UL  /* str w8, [x19, #0x4c] */
#define HS_EXIF_SITEC_VA    0x406F5948UL
#define HS_EXIF_SITEC_ORIG  0x39012AA9UL  /* strb w9, [x21, #0x4a] */

#endif