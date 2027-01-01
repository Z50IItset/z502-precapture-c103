#ifndef Z502_STANDBY_B1A_H
#define Z502_STANDBY_B1A_H

#include <stdint.h>

/* ---------------------------------------------------------------------------
 * Nikon Z50II C1.03 v4.3-C (W4-D Phase 2 B1-a: Local c3 Standby Read Override)
 *
 * Scope:
 *   - Strictly B1-a local read override ONLY (NO B2 lens keep-awake).
 *   - Overrides ONLY setting ID 0x02001521 (eDSID_Setting_PowerOffDelayStandbyTimer)
 *     at the two audited read sites:
 *       1) AppC_Tim path: 0x40D61B14 (stock BL 0x40D54A3C, word 0x97FFCBCA)
 *       2) UI / Lens-service path: 0x4038C794 (stock BL 0x403F5150, word 0x9401A26F)
 *   - When enabled, returns stock enum 12 ("No limit") while preserving all
 *     stock special-state overrides, other timers (0x0200151E/1F/20), and
 *     original getter semantics.
 *   - When disabled or Word4 CRC-8/magic is invalid, 100% passthrough.
 *
 * Persistence (Word4, item 0x0F4B, RAM mirror 0x0A03E6A3D4):
 *   - bits  0..7  : stock Nikon byte (preserved verbatim)
 *   - bits  8..23 : 16-bit payload:
 *                     bits 15..13 = magic 0xA000 (0b101)
 *                     bits  1..0  = Bird AF model (owned by imenu.c, preserved)
 *                     bit   2     = legacy unused bit (preserved)
 *                     bit   3     = Standby B1-a enable (physical bit 11, 0x0800)
 *                                   0 = OFF (factory default, fail-safe), 1 = ON
 *   - bits 24..31 : CRC-8 (poly 0x07, init 0x00, 2-byte LE order)
 * --------------------------------------------------------------------------- */

#define STANDBY_B1A_CAVE_BASE            0x401CF000u
#define STANDBY_B1A_CAVE_END             0x401D0000u

#define STANDBY_B1A_DSID_C3              0x02001521u
#define STANDBY_B1A_ENUM_NO_LIMIT        12u

#define STANDBY_B1A_HOOK_APPC_VA         0x40D61B14u
#define STANDBY_B1A_HOOK_APPC_ORIG       0x97FFCBCAu
#define STANDBY_B1A_STOCK_APPC_GETTER_VA 0x40D54A3Cu

#define STANDBY_B1A_HOOK_UI_VA           0x4038C794u
#define STANDBY_B1A_HOOK_UI_ORIG         0x9401A26Fu
#define STANDBY_B1A_STOCK_UI_GETTER_VA   0x403F5150u

#define STANDBY_B1A_STOCK_SAVE_REQ_VA    0x40FE11F8u

#define STANDBY_B1A_WORD4_VA             ((uintptr_t)0x0A03E6A3D4ull)
#define STANDBY_B1A_MAGIC_MASK           0xE000u
#define STANDBY_B1A_MAGIC_VAL            0xA000u
#define STANDBY_B1A_PAYLOAD_SHIFT        3u
#define STANDBY_B1A_PAYLOAD_MASK         (1u << STANDBY_B1A_PAYLOAD_SHIFT) /* 0x0008 */
#define STANDBY_B1A_WORD4_PHYS_BIT       11u
#define STANDBY_B1A_WORD4_PHYS_MASK      (1u << STANDBY_B1A_WORD4_PHYS_BIT) /* 0x0800 */

uint32_t z502_standby_b1a_is_enabled(void);
uint32_t z502_standby_b1a_menu_get(void);
void     z502_standby_b1a_menu_set(uint32_t value);

uint32_t z502_standby_b1a_hook_appc(uint32_t setting_id);
uint32_t z502_standby_b1a_hook_ui(uint32_t setting_id);

#endif /* Z502_STANDBY_B1A_H */
