#ifndef Z502_C103_SETTINGS_COMMIT_H
#define Z502_C103_SETTINGS_COMMIT_H

#include <stdint.h>

#define C103_REQUEST_SETTINGS_SAVE 0x40FE11F8u

/* The stock getter consumes byte 0. The SettingData record is a bulk copy
 * of the backing block. Publish the aligned word in a single store before
 * waking the stock Settings task. The native UI task serializes updates.
 */
static inline void c103_commit_settings_word(volatile uint32_t *cell, uint32_t encoded)
{
    *cell = encoded;
#if defined(__aarch64__)
    __asm__ volatile("dc civac, %0\n\tdsb sy" :: "r"(cell) : "memory");
#endif
    ((void (*)(void))(uintptr_t)C103_REQUEST_SETTINGS_SAVE)();
}

#endif
