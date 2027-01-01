#include "imenu.h"
#include "c103_settings_commit.h"
#include "standby_b1a_imenu_ext.h"
#include "v43_a_requests.h"
#include "v43_a_word4.h"

#define STOCK_TILE_COUNT (2u * IMENU_COLUMNS)
#define RECORDING_STATE ((uintptr_t)0x0A03413E5Aull)
#define HS_STATE_VA ((uintptr_t)0x0A0340BF90ull)
#define HS_MAGIC 0x34375348u
#define BIRD_WORD4 ((volatile uint32_t *)(uintptr_t)V43_WORD4_VA)

typedef uint32_t (*config_get)(void);
typedef void (*config_set)(uint32_t);

struct imenu_text {
    const char *short_title;
    const char *title;
    const char *description;
    const char *const *values;
    const char *const *details;
};

struct imenu_item {
    config_get get;
    config_set set;
    uint32_t count;
    uint32_t recording_lock;
    uint32_t icon_id;
    struct imenu_text text[2];
};

struct imenu_rect {
    int32_t left;
    int32_t top;
    int32_t width;
    int32_t height;
};

int32_t z502_bird_model_saved(void)
{
    uint32_t word = *BIRD_WORD4;
    return v43_word4_valid(word) ? (int32_t)((word & V43_WORD4_MODEL) >> 8u) : -1;
}

/* CaptureService is the only writer for model, veto and the C setter. */
void v43_word4_save(uint32_t mask, uint32_t value)
{
    uint32_t old = *BIRD_WORD4;
    uint32_t word = v43_word4_valid(old) ? old & 0xffffffu : (old & 0xffu) | V43_WORD4_MAGIC;
    word = (word & ~mask) | (value & mask);
    c103_commit_settings_word(BIRD_WORD4, word | (v43_word4_crc(word >> 8u) << 24u));
}

uint32_t z502_bird_model_get(void)
{
    uint16_t request = v43_pending(V43_UI_MODEL);
    if (request == 0u) request = v43_pending(V43_KEY_MODEL);
    if (request != 0u) return request & 3u;
    int32_t saved = z502_bird_model_saved();
    if (saved >= 0) return (uint32_t)saved;

    const volatile uint8_t *hs = (const volatile uint8_t *)HS_STATE_VA;
    if (*(const volatile uint32_t *)hs == HS_MAGIC && hs[4] < 4u) return hs[4];
    return 0u;
}

void z502_bird_model_set(uint32_t value)
{
    if (value < 4u) {
        v43_post(V43_UI_MODEL, value);
    }
}

uint32_t z502_standby_queued_get(void)
{
    const uint16_t request = v43_pending(V43_STANDBY);
    return request != 0u ? request & 1u : z502_standby_b1a_menu_get();
}

void z502_standby_queued_set(uint32_t value)
{
    if (value <= 1u) v43_post(V43_STANDBY, value);
}

/* Native UI/service binding for the optional legacy veto. */
uint32_t z502_bird_veto_get(void)
{
    const uint16_t request = v43_pending(V43_VETO);
    if (request != 0u) return request & 1u;
    const uint32_t word = *BIRD_WORD4;
    return v43_word4_valid(word) && (word & V43_WORD4_VETO) != 0u;
}

void z502_bird_veto_set(uint32_t value)
{
    if (value <= 1u) v43_post(V43_VETO, value);
}

#include "imenu_catalog.h"

static const struct imenu_item *find_item(uint32_t mode, uint32_t column)
{
    if (mode > IMENU_VIDEO || column >= imenu_count(mode)) {
        return 0;
    }
    return &items[layout[mode][column]];
}

static uint32_t current_value(const struct imenu_item *item)
{
    uint32_t current = item->get();
    return current < item->count ? current : 0u;
}

static uint32_t locked(const struct imenu_item *item)
{
    return item->recording_lock && *(const volatile uint8_t *)RECORDING_STATE != 0u;
}

static void cycle(const struct imenu_item *item, uint32_t reverse)
{
    if (locked(item)) {
        return;
    }
    uint32_t value = current_value(item);
    if (reverse) {
        item->set(value == 0u ? item->count - 1u : value - 1u);
    } else {
        value += 1u;
        item->set(value == item->count ? 0u : value);
    }
}

void imenu_reset(struct imenu_state *state)
{
    state->selection = -1;
    state->return_column = 0u;
}

uint32_t imenu_count(uint32_t mode)
{
    return mode <= IMENU_VIDEO ? layout_counts[mode] : 0u;
}

static int32_t hit_test(uint32_t panel, uint32_t count, int32_t x, int32_t y)
{
    if (panel > IMENU_EVF) {
        return -1;
    }
    for (uint32_t column = 0; column < count; ++column) {
        const struct imenu_rect *tile = &extension_rects[panel][column];
        if (x >= tile->left && x < tile->left + tile->width &&
            y >= tile->top && y < tile->top + tile->height) {
            return (int32_t)column;
        }
    }
    return -1;
}

uint32_t imenu_update(struct imenu_state *state, uint32_t mode, uint32_t panel,
                      uint32_t native_index, uint32_t event, int32_t x, int32_t y)
{
    const uint32_t count = imenu_count(mode);
    if (count == 0u || panel > IMENU_EVF || native_index >= STOCK_TILE_COUNT ||
        state->return_column >= IMENU_COLUMNS || state->selection >= (int32_t)count) {
        imenu_reset(state);
        return IMENU_FORWARD;
    }

    const uint32_t column = native_index % IMENU_COLUMNS;
    const int32_t active = state->selection;
    if (event == IMENU_TOUCH) {
        const int32_t hit = hit_test(panel, count, x, y);
        if (hit < 0) {
            imenu_reset(state);
            return IMENU_FORWARD;
        }
        if (active == hit) {
            cycle(find_item(mode, (uint32_t)hit), 0u);
        } else {
            state->selection = hit;
            state->return_column = column;
        }
        return IMENU_REDRAW;
    }

    if (active < 0) {
        if ((event == IMENU_DOWN && native_index >= IMENU_COLUMNS) ||
            (event == IMENU_UP && native_index < IMENU_COLUMNS)) {
            state->selection = (int32_t)(column < count ? column : count - 1u);
            state->return_column = column;
            return IMENU_REDRAW;
        }
        return IMENU_FORWARD;
    }

    switch (event) {
    case IMENU_UP:
    case IMENU_DOWN: {
        uint32_t index = (uint32_t)active + (event == IMENU_UP ? IMENU_COLUMNS : 0u);
        imenu_reset(state);
        return IMENU_RETURN_TO_STOCK + index;
    }
    case IMENU_RIGHT:
        state->selection = (active + 1 == (int32_t)count) ? 0 : active + 1;
        break;
    case IMENU_LEFT:
        state->selection = (active == 0) ? (int32_t)count - 1 : active - 1;
        break;
    case IMENU_OK:
    case IMENU_DIAL_NEXT:
    case IMENU_DIAL_PREV:
        cycle(find_item(mode, (uint32_t)active), event == IMENU_DIAL_PREV);
        break;
    default:
        return IMENU_FORWARD;
    }
    return IMENU_REDRAW;
}

uint32_t imenu_tile(const struct imenu_state *state, uint32_t mode, uint32_t locale,
                    uint32_t column, struct imenu_tile_view *view)
{
    const struct imenu_item *item = find_item(mode, column);
    if (!item || locale > IMENU_ZH) {
        return 0u;
    }
    const struct imenu_text *text = &item->text[locale];
    const uint32_t value = current_value(item);
    const uint32_t is_locked = locked(item);
    view->short_title = text->short_title;
    view->value = text->values[value];
    view->title = text->title;
    view->description = is_locked ? recording_message[locale] : text->description;
    view->full_value = text->details[value];
    if (mode == IMENU_PHOTO && column == 0u &&
        v43_pending(V43_UI_MODEL) == 0u && v43_pending(V43_KEY_MODEL) == 0u) {
        const volatile uint8_t *hs = (const volatile uint8_t *)HS_STATE_VA;
        if (*(const volatile uint32_t *)hs == HS_MAGIC && hs[6] == 0u) {
            const uint32_t stage = *(const volatile uint32_t *)(hs + 0x18u);
            const uint32_t error = *(const volatile uint32_t *)(hs + 0x14u);
            if (error != 0u && stage == 3u && hs[4] == 2u) {
                view->value = "ROM V2";
                view->full_value = locale == IMENU_ZH ? "SD失败，使用ROM V2" : "SD failed, using ROM V2";
            } else if (error != 0u && stage == 1u && hs[4] < item->count) {
                view->value = text->values[hs[4]];
                view->full_value = locale == IMENU_ZH ? "SD失败，保留当前模型" : "SD failed, current model kept";
            }
        }
    }
    view->selected = state->selection == (int32_t)column;
    view->locked = is_locked;
    view->icon_id = item->icon_id;
    return 1u;
}
