/*
 * Copyright (C) 2026 Z50IItset
 * SPDX-License-Identifier: AGPL-3.0-or-later
 *
 * hotswap_api.h — Z50II C1.03 phase 13 hot-swap payload interface.
 * All addresses are the frozen C1.03 eg2295_0103d0.bi absolute VAs.
 */
#ifndef HOTSWAP_API_H
#define HOTSWAP_API_H

typedef unsigned char  u8;
typedef unsigned short u16;
typedef unsigned int   u32;
typedef unsigned long long u64;

/* --- state block: TEXT_INIT slot 0xC2 (0x0A0340BF8E..0x0A0340BFC1), aligned 0x28 B --- */
#define HS_STATE_VA        0x0A0340BF90UL
#define HS_STATE_SIZE      40u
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

#endif
