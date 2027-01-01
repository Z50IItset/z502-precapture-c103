#ifndef Z502_IMENU_H
#define Z502_IMENU_H

#include <stdint.h>

enum imenu_mode { IMENU_PHOTO, IMENU_VIDEO };
enum imenu_locale { IMENU_EN, IMENU_ZH };
enum imenu_panel { IMENU_LCD, IMENU_EVF };
enum { IMENU_COLUMNS = 6, IMENU_EXTENSION_TILES = 5 };
enum imenu_event {
    IMENU_UP, IMENU_DOWN, IMENU_RIGHT, IMENU_LEFT, IMENU_OK,
    IMENU_DIAL_NEXT, IMENU_DIAL_PREV, IMENU_TOUCH
};
enum imenu_result {
    IMENU_FORWARD, IMENU_REDRAW, IMENU_RETURN_TO_STOCK = 0x10
};

struct imenu_state {
    int32_t selection;
    uint32_t return_column;
};

struct imenu_tile_view {
    const char *short_title;
    const char *value;
    const char *title;
    const char *description;
    const char *full_value;
    uint32_t selected;
    uint32_t locked;
    uint32_t icon_id;
};

void imenu_reset(struct imenu_state *state);
uint32_t imenu_count(uint32_t mode);
uint32_t imenu_update(struct imenu_state *state, uint32_t mode, uint32_t panel,
                      uint32_t native_index, uint32_t event, int32_t x, int32_t y);
uint32_t imenu_tile(const struct imenu_state *state, uint32_t mode, uint32_t locale,
                    uint32_t column, struct imenu_tile_view *view);
uint32_t z502_bird_model_get(void);
void z502_bird_model_set(uint32_t value);
int32_t z502_bird_model_saved(void);
void v43_word4_save(uint32_t mask, uint32_t value);
uint32_t z502_bird_veto_get(void);
void z502_bird_veto_set(uint32_t value);

#endif
