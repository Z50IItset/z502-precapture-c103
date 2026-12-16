/*
 * Copyright (C) 2026 Z50IItset
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */
#include <stdint.h>

#ifndef A2_ENABLE
#define A2_ENABLE 0
#endif
#ifndef A2_MODE
#define A2_MODE 0
#endif

struct a2_build_config {
    uint32_t magic;
    uint16_t abi;
    uint8_t enable;
    uint8_t mode;
    uint32_t proof_closed;
    uint32_t raw_descriptor_write;
    uint32_t selector_one_passthrough;
    uint32_t reserved;
};

__attribute__((used, aligned(8), section(".rodata.a2_config")))
const struct a2_build_config a2_config = {
    0x41324346u, 1u, (uint8_t)A2_ENABLE, (uint8_t)A2_MODE,
    0u, 0u, 1u, 0u
};
