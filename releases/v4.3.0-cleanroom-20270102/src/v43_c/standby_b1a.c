/* Pure freestanding AArch64 C implementation of Z50II C1.03 v4.3-C (B1-a).
 * Zero .data / .bss / .got / relocations, zero FP/SIMD, zero LL/SC, -ffixed-x18.
 */
#include "standby_b1a.h"

extern uint32_t stock_appc_get_setting(uint32_t setting_id);
extern uint32_t stock_ui_get_setting(uint32_t setting_id);
extern void     stock_request_settings_save(void);

static inline volatile uint32_t *word4_cell(void)
{
    return (volatile uint32_t *)STANDBY_B1A_WORD4_VA;
}

static uint32_t standby_b1a_crc8(uint32_t payload)
{
    uint32_t crc = 0u;
    for (uint32_t i = 0u; i < 2u; ++i) {
        crc ^= (payload >> (i * 8u)) & 0xFFu;
        for (uint32_t bit = 0u; bit < 8u; ++bit) {
            crc = ((crc << 1u) ^ ((crc & 0x80u) ? 0x07u : 0u)) & 0xFFu;
        }
    }
    return crc;
}

static inline int word4_decode_valid(uint32_t word, uint32_t *out_payload)
{
    const uint32_t payload = (word >> 8u) & 0xFFFFu;
    const uint32_t chk = (word >> 24u) & 0xFFu;
    if (payload == 0u) {
        return 0;
    }
    if ((payload & STANDBY_B1A_MAGIC_MASK) != STANDBY_B1A_MAGIC_VAL) {
        return 0;
    }
    if (standby_b1a_crc8(payload) != chk) {
        return 0;
    }
    *out_payload = payload;
    return 1;
}

/* Lock-free, write-free single aligned 32-bit read.
 * Safe in AppC_Tim and UI/lens-service timer contexts.
 * Fail-safe: returns 0 (OFF) on factory-zero, bad magic, or CRC-8 mismatch.
 */
uint32_t z502_standby_b1a_is_enabled(void)
{
    const uint32_t word = *word4_cell();
    uint32_t payload = 0u;
    if (!word4_decode_valid(word, &payload)) {
        return 0u;
    }
    return (payload >> STANDBY_B1A_PAYLOAD_SHIFT) & 1u;
}

uint32_t z502_standby_b1a_menu_get(void)
{
    return z502_standby_b1a_is_enabled();
}

/* Called exclusively from the native UI/menu task (serialized with Bird AF).
 * Rejects out-of-range values (>1) as a fail-safe no-op.
 * Preserves stock low byte [7:0] and all other valid Word4 payload bits.
 */
void z502_standby_b1a_menu_set(uint32_t value)
{
    if (value > 1u) {
        return;
    }
    volatile uint32_t *cell = word4_cell();
    const uint32_t old = *cell;
    uint32_t payload = STANDBY_B1A_MAGIC_VAL;
    (void)word4_decode_valid(old, &payload);
    payload = (payload & ~STANDBY_B1A_PAYLOAD_MASK) | ((value & 1u) << STANDBY_B1A_PAYLOAD_SHIFT);
    const uint32_t encoded = (standby_b1a_crc8(payload) << 24u) | (payload << 8u) | (old & 0xFFu);
    *cell = encoded;
#if defined(__aarch64__)
    __asm__ volatile("dc civac, %0\n\tdsb sy" :: "r"(cell) : "memory");
#endif
    stock_request_settings_save();
}

/* Local read hook #1: replaces BL 0x40D54A3C at 0x40D61B14 (AppC_Tim).
 * Always executes stock getter first; overrides return value to 12 ONLY when
 * setting_id == 0x02001521 AND the B1-a switch is validly enabled in Word4.
 */
uint32_t z502_standby_b1a_hook_appc(uint32_t setting_id)
{
    const uint32_t stock_val = stock_appc_get_setting(setting_id);
    if (setting_id == STANDBY_B1A_DSID_C3 && z502_standby_b1a_is_enabled()) {
        return STANDBY_B1A_ENUM_NO_LIMIT;
    }
    return stock_val;
}

/* Local read hook #2: replaces BL 0x403F5150 at 0x4038C794 (UI / lens timer).
 * Always executes stock getter first; overrides return value to 12 ONLY when
 * setting_id == 0x02001521 AND the B1-a switch is validly enabled in Word4.
 */
uint32_t z502_standby_b1a_hook_ui(uint32_t setting_id)
{
    const uint32_t stock_val = stock_ui_get_setting(setting_id);
    if (setting_id == STANDBY_B1A_DSID_C3 && z502_standby_b1a_is_enabled()) {
        return STANDBY_B1A_ENUM_NO_LIMIT;
    }
    return stock_val;
}
