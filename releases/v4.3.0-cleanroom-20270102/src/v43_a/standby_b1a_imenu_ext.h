#ifndef Z502_STANDBY_B1A_IMENU_EXT_H
#define Z502_STANDBY_B1A_IMENU_EXT_H

#include <stdint.h>

/* ---------------------------------------------------------------------------
 * Decoupled i-Menu Photo Row-3 Tile 5 (R3[4]) Extension Interface for v4.3-C
 *
 * Integration contract with v4.3-A (imenu):
 *   - Do NOT edit v4.3-A's imenu.c inside this module.
 *   - v4.3 final merger binds z502_standby_b1a_menu_get / _set via --defsym
 *     from v43_c_manifest.json and adds the R3[4] entry from imenu_entry_r3_4.json.
 *   - IMPORTANT (UI.md): Photo R3[4] MUST NOT use (icon_base + col) = 0x2554
 *     because 0x2554 is Video column 0 (Log). Explicitly map Photo col 4 to
 *     widget 0x2558 (same column-4 position on LCD/EVF, reusing icon 0x7023).
 * --------------------------------------------------------------------------- */

#define STANDBY_B1A_IMENU_ITEM_ID          "standby_b1a"
#define STANDBY_B1A_IMENU_PHOTO_COL        4u
#define STANDBY_B1A_IMENU_OPTION_COUNT     2u
#define STANDBY_B1A_IMENU_RECORDING_LOCK   0u
#define STANDBY_B1A_IMENU_ICON_ID          0x7028u
#define STANDBY_B1A_IMENU_WIDGET_ID        0x2559u

#define STANDBY_B1A_IMENU_LCD_LEFT         480
#define STANDBY_B1A_IMENU_LCD_TOP          354
#define STANDBY_B1A_IMENU_LCD_WIDTH        120
#define STANDBY_B1A_IMENU_LCD_HEIGHT       72

#define STANDBY_B1A_IMENU_EVF_LEFT         608
#define STANDBY_B1A_IMENU_EVF_TOP          645
#define STANDBY_B1A_IMENU_EVF_WIDTH        96
#define STANDBY_B1A_IMENU_EVF_HEIGHT       58

typedef uint32_t (*standby_b1a_imenu_get_fn)(void);
typedef void     (*standby_b1a_imenu_set_fn)(uint32_t);

struct standby_b1a_imenu_binding {
    const char *id;
    standby_b1a_imenu_get_fn get;
    standby_b1a_imenu_set_fn set;
    uint32_t photo_col;
    uint32_t option_count;
    uint32_t recording_lock;
    uint32_t icon_id;
    uint32_t explicit_widget_id;
};

/* Exported by standby_b1a.bin (linked at 0x401CF000) */
extern uint32_t z502_standby_b1a_menu_get(void);
extern void     z502_standby_b1a_menu_set(uint32_t value);

/* Inline helper for v4.3-A probe_photo.c icon widget lookup:
 *   uint32_t wid = standby_b1a_resolve_icon_widget(mode, col);
 */
static inline uint32_t standby_b1a_resolve_icon_widget(uint32_t is_video, uint32_t col)
{
    if (!is_video && col == STANDBY_B1A_IMENU_PHOTO_COL) {
        return STANDBY_B1A_IMENU_WIDGET_ID; /* 0x2558, avoids 0x2554 Log collision */
    }
    return (is_video ? 0x2554u : 0x2550u) + col;
}

#endif /* Z502_STANDBY_B1A_IMENU_EXT_H */
