#ifndef Z502_VIDEO_LOG_EVF_V43_H
#define Z502_VIDEO_LOG_EVF_V43_H

#include <stdint.h>

/* ============================================================================
 * Nikon Z50II C1.03 — v4.3-B video_log EVF View Assist Fix
 * Pure freestanding AArch64 (no .data/.bss/.got/.plt, no FP/SIMD, no LL/SC)
 * Cave placement: 0x401D5000 .. 0x401D7FFF (12 KiB, verified all-zero)
 * ============================================================================ */

/* Cave & Hook VAs (Nikon Z50II C1.03 EG, BASE_VA = 0x40160000) */
#define Z502_V43_CAVE_BASE          0x401D5000ULL
#define Z502_V43_CAVE_LIMIT         0x401D8000ULL

#define Z502_V43_HOOK_MATRIX_VA     0x402D94F4ULL
#define Z502_V43_RET_MATRIX_VA      0x402D9438ULL

#define Z502_V43_HOOK_CURVEB_VA     0x402D974CULL
#define Z502_V43_RET_CURVEB_VA      0x402D95E0ULL

#define Z502_V43_HOOK_DIRTY_A_VA    0x402D5A90ULL
#define Z502_V43_RET_DIRTY_A_CLEAN  0x402D5A94ULL
#define Z502_V43_RET_DIRTY_A_RELOAD 0x402D5AB0ULL

#define Z502_V43_HOOK_DIRTY_B_VA    0x402DD130ULL
#define Z502_V43_RET_DIRTY_B_CLEAN  0x402DD134ULL
#define Z502_V43_RET_DIRTY_B_RELOAD 0x402DD150ULL

/* Real-device DRAM 3-condition View Assist Gate (proven by va_truth_table.json) */
#define Z502_VA_CTX_TONE_VA         0x0A034137D0ULL /* u32 == 2 (active N-Log) */
#define Z502_VA_CTX_FLAGS_VA        0x0A03411C1CULL /* u16 & 0x0004 != 0       */
#define Z502_VA_SETTING_VA          0x0A03E6CC20ULL /* u32 == 1 (VA ON)        */

#define Z502_VA_CTX_TONE_NLOG       2u
#define Z502_VA_CTX_FLAG_ACTIVE     0x0004u
#define Z502_VA_SETTING_ON          1u

/* Shared Task A1 Gate & Persist RAM VAs (matching v4.2.0 video_fw_api.h) */
#define Z502_FW_GATE_STATE_VA       0x0A0340C324ULL
#define Z502_GATE_MAGIC             0x5A353032u
#define Z502_GATE_ABI               3u
#define Z502_GATE_STRUCT_SIZE       48u
#define Z502_GATE_STATE_SIZE        51u
#define Z502_GATE_FLAG_DISABLED     0x02u

#define Z502_FW_PERSIST_WORD1_VA    0x0A03E6A1C4ULL
#define Z502_FW_PERSIST_WORD3_VA    0x0A03E6A248ULL
#define Z502_PERSIST_MAGIC_MASK     0xE000u
#define Z502_PERSIST_MAGIC_VAL      0xA000u
#define Z502_PERSIST_F_GATE_OFF     0x0001u

/* Shared Dirty State Slot in Style Words Table (matching v4.2.0 video_log.c) */
#define Z502_FW_STYLE_WORDS_VA      0x0A034015F8ULL
#define Z502_VA_DIRTY_TEXT_SLOT     0x129u
#define Z502_VA_DIRTY_MAGIC         0x4C4F4756u /* 'LOGV' */
#define Z502_VA_DIRTY_BIT_A         0x1u
#define Z502_VA_DIRTY_BIT_B         0x2u

/* Log modes (Word3 bits 4:3) */
#define Z502_LOG_MODE_NLOG          0u
#define Z502_LOG_MODE_SLOG3         1u
#define Z502_LOG_MODE_LOG3G10       2u

/* k_va_data_640 Offsets (fixed OFF_VA_CUR_L3G10 = +0x180 / +0x200) */
#define OFF_VA_MAT_SLOG3_V0         0x000u
#define OFF_VA_MAT_SLOG3_V1         0x018u
#define OFF_VA_MAT_L3G10_V0         0x030u
#define OFF_VA_MAT_L3G10_V1         0x048u
#define OFF_VA_CUR_SLOG3_V0         0x080u
#define OFF_VA_CUR_SLOG3_V1         0x100u
#define OFF_VA_CUR_L3G10_V0         0x180u
#define OFF_VA_CUR_L3G10_V1         0x200u

typedef struct {
    uint32_t magic;
    uint32_t dirty_mask;
} z502_va_dirty_state_t;

/* C helpers invoked from assembly trampolines */
const void *z502_v43_va_get_matrix_table(uint64_t ix, uint64_t v, const void *orig_table);
const void *z502_v43_va_get_curveb_table(uint64_t ix, uint64_t v, const void *orig_table);
uint32_t z502_v43_va_consume_dirty(uint32_t bit);

#endif /* Z502_VIDEO_LOG_EVF_V43_H */
