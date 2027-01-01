#include <stddef.h>
#include <stdint.h>
#include "imenu.h"
#include "standby_b1a_imenu_ext.h"
#include "v43_a_requests.h"
#include "v43_a_word4.h"

typedef void (*text_mode_fn)(void *, uint32_t, uint32_t);
typedef uint32_t (*rebuild_fn)(void *, const void *);
typedef void *(*find_fn)(uint32_t, void *);
typedef void (*show_fn)(void *, uint32_t);
typedef void (*color_fn)(void *, uint32_t, uint32_t);
typedef uint32_t (*u32_fn)(void);
typedef void (*text_store_fn)(const char *, uint32_t, uint32_t);
typedef void (*focus_fn)(uint32_t);

#define ORIGINAL ((text_mode_fn)(uintptr_t)0x403FF35C)
#define FIND ((find_fn)(uintptr_t)0x403A44E0)
#define INVALIDATE ((show_fn)(uintptr_t)0x403FAAA4)
#define REBUILD ((rebuild_fn)(uintptr_t)0x403FAAC8)
#define SHOW ((show_fn)(uintptr_t)0x403FF38C)
#define FOREGROUND ((color_fn)(uintptr_t)0x403FF3C4)
#define BACKGROUND ((color_fn)(uintptr_t)0x403FF3CC)
#define PANEL ((u32_fn)(uintptr_t)0x4039DE18)
#define LANGUAGE ((u32_fn)(uintptr_t)0x40336F60)
#define FOCUS ((u32_fn)(uintptr_t)0x404E90F4)
#define SET_FOCUS ((focus_fn)(uintptr_t)0x404E8330)
#define REFRESH_STOCK_TILES ((void (*)(void))(uintptr_t)0x404D9CE4)
#define SELECT_STOCK_TILE ((show_fn)(uintptr_t)0x403FF3A4)
#define STOCK_FOCUS_YELLOW 0x3Eu
#define MENU_INFO_VA 0xA0344B0E0ull
#define GRID_DISPATCH_INDEX 0xA0344B088ull
#define TEXT_UTF8 ((text_store_fn)(uintptr_t)0x403FBBC8)
#define TEXT_ASCII ((text_store_fn)(uintptr_t)0x403FB99C)
#define STYLE_BASE 0xA034015F8ull
#define BUFFER_BASE 0xA034098E8ull
#define FONT_BASE 0xA03403218ull
#define FIRST_SLOT 221u
#define DETAIL_SLOT (FIRST_SLOT + IMENU_EXTENSION_TILES)
#define TEXT_STYLE 0x0228u
#define FONT_SLOT (DETAIL_SLOT + 3u)
#define STATE_SLOT (FONT_SLOT + 2u)
#define SLOT_BUFFER(slot) (BUFFER_BASE + 51u * (slot))
#define FONT_RECORD (FONT_BASE + ((SLOT_BUFFER(FONT_SLOT) - FONT_BASE + 15u) & ~15ull))
#define FONT_RECORD_AT(idx) (FONT_RECORD + 16ull * (idx))
#define STATE_ADDRESS ((SLOT_BUFFER(STATE_SLOT) + 7u) & ~7ull)
#define MARKER 0x494D5032u
#define READ32(address) (*(const volatile uint32_t *)(uintptr_t)(address))
#define READ_PTR(address) (*(void *const volatile *)(uintptr_t)(address))

struct probe_state {
    uint32_t marker;
    struct imenu_state core;
    uint32_t touch_down;
    const void *title_widget;
    uint32_t context;
};

_Static_assert(FONT_RECORD_AT(4u) <= SLOT_BUFFER(STATE_SLOT), "font records overlap state slot");
_Static_assert(STATE_ADDRESS + offsetof(struct probe_state, context) + sizeof(uint32_t)
               == V43_REQUEST_VA, "request mailboxes must start after state fields");

_Static_assert(V43_REQUEST_VA + 4u * sizeof(struct v43_mailbox) <= SLOT_BUFFER(STATE_SLOT + 1u),
               "request mailboxes exceed reserved text slot");

static uint32_t menu_context(void)
{
    return READ32(0xA0344B2ACull);
}

static struct probe_state *prepare(void)
{
    const uint32_t context = menu_context();
    if (context != 0x59u && context != 0xB3u) {
        return 0;
    }
    struct probe_state *state = (struct probe_state *)(uintptr_t)STATE_ADDRESS;
    if (state->marker == MARKER) {
        if (state->context != context) {
            imenu_reset(&state->core);
            state->touch_down = 0u;
            state->title_widget = 0;
            state->context = context;
        }
        return state;
    }
    for (uint32_t slot = FIRST_SLOT; slot <= STATE_SLOT; ++slot) {
        uintptr_t buffer = SLOT_BUFFER(slot);
        for (uint32_t i = 0; i < 51u; ++i) {
            if (buffer + i < V43_REQUEST_VA && *(const volatile uint8_t *)(buffer + i)) {
                return 0;
            }
        }
    }
    imenu_reset(&state->core);
    state->touch_down = 0u;
    state->title_widget = 0;
    state->context = context;
    state->marker = MARKER;
    return state;
}

static uint32_t panel_index(void)
{
    return READ32(0xA0344B0D0ull) == 0u && PANEL() == 4u ? IMENU_EVF : IMENU_LCD;
}

static void *widget_list(uint32_t panel)
{
    return READ_PTR(panel == IMENU_EVF ? 0xA0344B0B0ull : 0xA0344B0A8ull);
}

static void show_widget(void *list, uint32_t id, uint32_t visible)
{
    void *widget = FIND(id, list);
    if (widget) {
        SHOW(widget, visible);
        INVALIDATE(widget, visible);
    }
}

static void render_text(void *list, uint32_t id, uint32_t slot, const char *text,
                        uint32_t locale, uint32_t value_color,
                        uint32_t font_idx, uint32_t font_size)
{
    void *widget = FIND(id, list);
    if (!widget) {
        return;
    }
    if (!text) {
        SHOW(widget, 0u);
        if (READ32((uintptr_t)widget + 8u) == 0u) {
            INVALIDATE(widget, 0u);
        }
        return;
    }
    const uint32_t mode = locale == IMENU_ZH ? 4u : 3u;
    if (locale == IMENU_ZH) {
        TEXT_UTF8(text, slot, TEXT_STYLE);
    } else {
        TEXT_ASCII(text, slot, TEXT_STYLE);
    }
    const volatile uint64_t *source = (const volatile uint64_t *)(uintptr_t)(FONT_BASE + TEXT_STYLE * 16u);
    const uintptr_t font_addr = (uintptr_t)FONT_RECORD_AT(font_idx);
    volatile uint64_t *font = (volatile uint64_t *)font_addr;
    const uint32_t face = locale == IMENU_ZH ? 2u : 16u;
    const uint32_t width = locale == IMENU_ZH ? 98u : 78u;
    font[0] = (source[0] & ~0xFFFFFFull) | face | ((font_size & 0xFFu) << 8) | (width << 16);
    font[1] = source[1];
    __asm__ volatile("dmb ishst" ::: "memory");
    *(volatile uint32_t *)(uintptr_t)(STYLE_BASE + 24u * slot + 16u) =
        (uint32_t)((font_addr - FONT_BASE) >> 4);
    *(volatile uint32_t *)((uint8_t *)widget + 12u) = mode;
    ORIGINAL(widget, mode, 0u);
    ORIGINAL(widget, mode, slot);
    FOREGROUND(widget, 0u, value_color);
    BACKGROUND(widget, 0u, 0x04u);
    INVALIDATE(widget, 1u);
    SHOW(widget, 1u);
}

/* Same selected-tile lookup as the stock 0x404D9F18 path. Its selected bit
 * is consumed by the stock renderer and leaves hit-testing intact.
 */
static void set_stock_focus_visible(void *list, uint32_t visible)
{
    void *info = READ_PTR(MENU_INFO_VA);
    const uint32_t tile = FOCUS();
    if (!info || tile >= 2u * IMENU_COLUMNS) {
        return;
    }
    uintptr_t groups = (uintptr_t)READ_PTR((uintptr_t)info + 8u);
    if (groups == 0u) {
        return;
    }
    uintptr_t group = (uintptr_t)READ_PTR(groups + (tile + 1u) * 16u);
    uintptr_t descriptor = group ? (uintptr_t)READ_PTR(group + 8u) : 0u;
    if (descriptor) {
        SELECT_STOCK_TILE(FIND(READ32(descriptor), list), visible);
    }
}

void imenu_stock_focus(void *widget, uint32_t selected)
{
    struct probe_state *state = prepare();
    if (state && state->title_widget && state->core.selection >= 0 &&
        READ32(GRID_DISPATCH_INDEX) == 0u && READ_PTR(MENU_INFO_VA)) {
        selected = 0u;
    }
    SELECT_STOCK_TILE(widget, selected);
}

static void redraw(struct probe_state *state)
{
    const uint32_t panel = panel_index();
    void *list = widget_list(panel);
    if (!list) {
        return;
    }
    const uint32_t evf = panel == IMENU_EVF;
    const uint32_t tile_size = evf ? 24u : 22u;
    const uint32_t title_size = evf ? 36u : 38u;
    const uint32_t detail_size = evf ? 24u : 22u;
    const uint32_t value_size = evf ? 26u : 24u;
    const uint32_t locale = LANGUAGE() == 8u ? IMENU_ZH : IMENU_EN;
    const uint32_t mode = menu_context() == 0xB3u ? IMENU_VIDEO : IMENU_PHOTO;
    const uint32_t count = imenu_count(mode);
    if (state->core.selection >= 0) {
        set_stock_focus_visible(list, 0u);
    }

    for (uint32_t i = 0; i < 10u; ++i) {
        show_widget(list, 0x2550u + i, 0u);
    }

    const char *title = 0;
    const char *detail = 0;
    const char *value = 0;
    for (uint32_t col = 0; col < IMENU_EXTENSION_TILES; ++col) {
        if (col >= count) {
            show_widget(list, 0x2540u + col, 0u);
            show_widget(list, 0x2500u + col, 0u);
            render_text(list, 0x2520u + col, FIRST_SLOT + col, 0, locale, 0x3Au, 0u, tile_size);
            continue;
        }
        struct imenu_tile_view view;
        if (!imenu_tile(&state->core, mode, locale, col, &view)) {
            continue;
        }
        show_widget(list, 0x2540u + col, 1u);
        show_widget(list, 0x2500u + col, 1u);
        void *icon = FIND(standby_b1a_resolve_icon_widget(mode == IMENU_VIDEO, col), list);
        if (icon) {
            FOREGROUND(icon, 0u, 0x3Au);
            BACKGROUND(icon, 0u, 0x04u);
            SHOW(icon, 1u);
            INVALIDATE(icon, 1u);
        }
        void *frame = FIND(0x2540u + col, list);
        if (frame) {
            const uint32_t color = view.selected ? STOCK_FOCUS_YELLOW : 0x04u;
            FOREGROUND(frame, 0u, color);
            BACKGROUND(frame, 0u, color);
            INVALIDATE(frame, 1u);
        }
        render_text(list, 0x2520u + col, FIRST_SLOT + col, view.value, locale, 0x3Au, 0u, tile_size);
        if (view.selected) {
            title = view.title;
            detail = view.description;
            value = view.full_value;
        }
    }
    render_text(list, 0x2530u, DETAIL_SLOT, title, locale, 0x3Au, 1u, title_size);
    render_text(list, 0x2531u, DETAIL_SLOT + 1u, detail, locale, 0x3Au, 2u, detail_size);
    render_text(list, 0x2532u, DETAIL_SLOT + 2u, value, locale, 0x3Au, 3u, value_size);
    if (state->title_widget) {
        SHOW((void *)state->title_widget, title ? 0u : 1u);
        INVALIDATE((void *)state->title_widget, title ? 0u : 1u);
    }
}

static void refresh_title(void *widget, uint32_t rebuilt)
{
    struct probe_state *state = prepare();
    if (!state) {
        return;
    }
    if (rebuilt || state->title_widget != widget) {
        imenu_reset(&state->core);
        state->touch_down = 0u;
        state->title_widget = widget;
    }
    redraw(state);
}

void geometry_title_probe(void *widget, uint32_t mode, uint32_t id)
{
    ORIGINAL(widget, mode, id);
    refresh_title(widget, 0u);
}

uint32_t geometry_title_rebuild(void *widget, const void *description)
{
    const uint32_t result = REBUILD(widget, description);
    refresh_title(widget, 1u);
    return result;
}

uint32_t imenu_photo_input(uint32_t input)
{
    struct probe_state *state = prepare();
    if (!state || !state->title_widget || !widget_list(panel_index()) ||
        READ_PTR(MENU_INFO_VA) == 0 || READ32(GRID_DISPATCH_INDEX) != 0u) {
        return 0u;
    }
    const uint32_t mode = menu_context() == 0xB3u ? IMENU_VIDEO : IMENU_PHOTO;
    const uint32_t result = imenu_update(&state->core, mode, panel_index(),
                                         FOCUS(), input, 0, 0);
    if (result == IMENU_FORWARD) {
        return 0u;
    }
    if (result >= IMENU_RETURN_TO_STOCK) {
        SET_FOCUS(result - IMENU_RETURN_TO_STOCK);
        REFRESH_STOCK_TILES();
    }
    redraw(state);
    return 1u;
}

/* Application dispatch tables at 0x43956E70 and 0x43957040.
 * 0x27 enters this dispatcher from the physical PG10 button.
 * 0x1C is the stock grid activation event.
 */
uint32_t imenu_photo_key_event(uint32_t table, uint32_t event, uint16_t *result)
{
    if (table > 1u) {
        return 0u;
    }
    uint32_t input;
    switch (event) {
    case 0x1Cu:
    case 0x27u:
        input = IMENU_OK;
        break;
    case 0x48u: /* Main dial negative */
    case 0x4Au: /* Sub dial negative */
        input = IMENU_DIAL_PREV;
        break;
    case 0x49u: /* Main dial positive */
    case 0x4Bu: /* Sub dial positive */
        input = IMENU_DIAL_NEXT;
        break;
    default:
        return 0u;
    }
    if (!imenu_photo_input(input)) {
        return 0u;
    }
    if (result) {
        *result = 0x0101u;
    }
    return 1u;
}

void imenu_touch_sample(const uint8_t *sample)
{
    if (!sample || READ_PTR(0xA0344B0E0ull) == 0 || panel_index() != IMENU_LCD) {
        return;
    }
    struct probe_state *state = prepare();
    if (!state || !state->title_widget) {
        return;
    }
    const uint32_t previous = state->touch_down;
    state->touch_down = sample[12] == 1u;
    if (!state->touch_down || previous || sample[13] != 1u) {
        return;
    }
    const int32_t x = sample[0x16] | ((int32_t)sample[0x17] << 8);
    const int32_t y = sample[0x18] | ((int32_t)sample[0x19] << 8);
    const uint32_t mode = menu_context() == 0xB3u ? IMENU_VIDEO : IMENU_PHOTO;
    const int32_t old_selection = state->core.selection;
    const uint32_t result = imenu_update(&state->core, mode, IMENU_LCD, FOCUS(), IMENU_TOUCH, x, y);
    if (old_selection >= 0 && state->core.selection < 0) {
        void *list = widget_list(IMENU_LCD);
        if (list) {
            set_stock_focus_visible(list, 1u);
        }
    }
    if (result == IMENU_REDRAW || old_selection != state->core.selection) {
        redraw(state);
    }
}

#define HS_STATE_VA 0x0A0340BF90ull
#define HS_MAGIC 0x34375348u
#define HS_BODY_VA 0x0A0124C0B0ull
#define HS_BODY_LEN 0x178E2Eu
#define HS_DC_LEN 0x178EE0u
#define HS_STOCK_BODY_VA 0x423400B0ull
#define HS_FILESRV_Q_VA 0x0A02F8CDC0ull
#define HS_FILESRV_DISPATCH 0x402E1C00u
#define HS_SD_OPEN ((int (*)(const char *, uint32_t, uint32_t))(uintptr_t)0x402E2C60ull)
#define HS_SD_READ ((int (*)(int, void *, uint32_t, uint32_t *))(uintptr_t)0x402E2D60ull)
#define HS_SD_CLOSE ((int (*)(int))(uintptr_t)0x402E2CC0ull)
#define HS_BOOT_LINKS_READY 0x0A02813760ull
#define HS_SW0_VA 0x0A0334166Cull
#define HS_ENSURE ((volatile uint8_t *(*)(void))(uintptr_t)0x401B1ED8ull)
extern void a1_stock_periodic(void);
#define HS_SD_VOLUME_LOOKUP ((int (*)(const char *))(uintptr_t)0x408CA870ull)
#define HS_SD_VOLUME_STATUS ((int (*)(int))(uintptr_t)0x408CA810ull)
#define HS_MEMCPY ((void (*)(void *, const void *, uint32_t))(uintptr_t)0x41248500ull)
#define HS_LIVE_ON ((int (*)(void))(uintptr_t)0x401B2268ull)
#define HS_LIVE_STOP ((void (*)(void *))(uintptr_t)0x401B2D5Cull)
#define HS_B6_START ((void (*)(void *))(uintptr_t)0x401B154Cull)
#define HS_CRC_TAB ((const uint32_t *)(uintptr_t)0x401B628Cull)

static uint32_t bird_crc32_cont(uint32_t c, const uint8_t *p, uint32_t n)
{
    for (uint32_t i = 0; i < n; ++i) {
        c = (c >> 8) ^ HS_CRC_TAB[(c ^ (uint32_t)p[i]) & 0xFFu];
    }
    return c;
}

static void bird_sync_body(void)
{
    for (uintptr_t line = HS_BODY_VA & ~63ull; line < HS_BODY_VA + HS_DC_LEN; line += 64u) {
        __asm__ volatile("dc civac, %0" :: "r"(line) : "memory");
    }
    __asm__ volatile("dsb sy" ::: "memory");
}

#include "bird_sd.inc"

static int bird_hs_poll_c(uint32_t target)
{
    volatile uint8_t *hs = (volatile uint8_t *)(uintptr_t)HS_STATE_VA;
    if (*(const volatile uint32_t *)hs != HS_MAGIC || hs[6] != 0u) return 0;

    if (READ_PTR(MENU_INFO_VA) != 0 || READ32(0x0A02835B74ull) == 1u ||
        READ32(HS_BOOT_LINKS_READY) != 1u || (READ32(HS_SW0_VA) & 0x80000000u) != 0u) return 0;

    if (target < 2u || target == 3u) {
        const int volume = HS_SD_VOLUME_LOOKUP("A:");
        if (volume < 0 || HS_SD_VOLUME_STATUS(volume) != 0) return 0;
    }

    hs[50] = 0xFFu;
    hs[5] = (uint8_t)target;
    hs[6] = 1u;
    if (HS_LIVE_ON()) HS_LIVE_STOP((void *)hs);
    if (target == 3u) {
        hs[6] = 0u;
        hs[0x28] = 0u;
        *(volatile uint32_t *)(hs + 0x14) = 0u;
        HS_B6_START((void *)hs);
        const uint32_t err = *(const volatile uint32_t *)(hs + 0x14);
        const uint32_t b6_diag = hs[0x28];
        if (err != 0u || (b6_diag != 0u && b6_diag != 1u)) return -1;
        return (hs[6] == 5u || hs[4] == 3u) ? 1 : -1;
    }
    const uint32_t error = bird_swap_body(hs, target);
    hs[6] = 0u;
    return error == BIRD_OK ? 1 : -1;
}

/* Runs at the legacy hotkey edge after hs_tick has already recorded the
 * next index and debounced the key. CaptureService owns all model I/O.
 */
void v43_bird_hotkey_post(uint32_t target)
{
    if (target < 4u) v43_post(V43_KEY_MODEL, target);
}

/* This is the only call path to either Word4 writer. Even when UI and input
 * publish while a commit is in progress, the next drain uses the latest word.
 */
void bird_hs_periodic_hook(void)
{
    a1_stock_periodic();
    if (READ32(HS_BOOT_LINKS_READY) != 1u) return;

    uint16_t standby = v43_pending(V43_STANDBY);
    if (standby != 0u) {
        z502_standby_b1a_menu_set(standby & 1u);
        v43_ack(V43_STANDBY, standby);
    }
    uint16_t veto = v43_pending(V43_VETO);
    if (veto != 0u) {
        v43_word4_save(V43_WORD4_VETO, (veto & 1u) << 12u);
        v43_ack(V43_VETO, veto);
    }

    uint16_t key = v43_pending(V43_KEY_MODEL);
    uint16_t ui = v43_pending(V43_UI_MODEL);
    if (ui != 0u || key != 0u) {
        const uint32_t target = (ui != 0u ? ui : key) & 3u;
        HS_ENSURE();
        const int rc = bird_hs_poll_c(target);
        if (rc != 0) {
            if (rc > 0) v43_word4_save(V43_WORD4_MODEL, target << 8u);
            if (key != 0u) v43_ack(V43_KEY_MODEL, key);
            if (ui != 0u) v43_ack(V43_UI_MODEL, ui);
            v43_mark_boot_restored();
        }
    } else if (!v43_boot_restored()) {
        const int32_t saved = z502_bird_model_saved();
        if (saved < 0) {
            v43_mark_boot_restored();
        } else {
            volatile uint8_t *hs = HS_ENSURE();
            hs[50] = 0xFFu;
            if (bird_hs_poll_c((uint32_t)saved) != 0) v43_mark_boot_restored();
        }
    }
}
