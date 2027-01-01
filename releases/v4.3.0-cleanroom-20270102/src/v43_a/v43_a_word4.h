#ifndef Z502_V43_A_WORD4_H
#define Z502_V43_A_WORD4_H

#include <stdint.h>

#define V43_WORD4_VA 0x0A03E6A3D4ull
#define V43_WORD4_MODEL 0x0300u
#define V43_WORD4_VETO  0x1000u
#define V43_WORD4_MAGIC 0x00A00000u
#define V43_WORD4_MAGIC_MASK 0x00E00000u

static inline uint32_t v43_word4_crc(uint32_t payload)
{
    uint32_t crc = 0;
    for (uint32_t byte = 0; byte < 2; ++byte) {
        crc ^= (payload >> (byte * 8u)) & 0xffu;
        for (uint32_t bit = 0; bit < 8u; ++bit) {
            crc = ((crc << 1u) ^ ((crc & 0x80u) ? 7u : 0u)) & 0xffu;
        }
    }
    return crc;
}

static inline int v43_word4_valid(uint32_t word)
{
    return (word & V43_WORD4_MAGIC_MASK) == V43_WORD4_MAGIC &&
        v43_word4_crc((word >> 8u) & 0xffffu) == word >> 24u;
}

#endif
