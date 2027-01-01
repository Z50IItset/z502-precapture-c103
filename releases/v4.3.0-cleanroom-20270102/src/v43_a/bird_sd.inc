enum bird_sd_error {
    BIRD_OK, BIRD_NO_FILESRV, BIRD_NO_FILE, BIRD_READ, BIRD_HEADER,
    BIRD_LENGTH, BIRD_HEADER_CRC, BIRD_BODY_CRC, BIRD_MODEL, BIRD_SHORT
};

static void bird_install_body(volatile uint8_t *hs, uint32_t target, uint32_t error)
{
    bird_sync_body();
    hs[4] = (uint8_t)target;
    /* Legacy HUD enumerates E75 before V0. Code 3 is the error/rollback HUD. */
    hs[7] = error != BIRD_OK ? 3u : (uint8_t)(target < 2u ? target ^ 1u : target);
    *(volatile uint32_t *)(hs + 0x08) = 60u;
    *(volatile uint64_t *)(hs + 0x20) = 0ull;
    *(volatile uint32_t *)(hs + 0x10) += 1u;
    *(volatile uint32_t *)(hs + 0x14) = error;
    *(volatile uint32_t *)(hs + 0x18) = error != BIRD_OK ? 3u : 2u;
}

static const char *const bird_paths[] = {
    "A:\\PCNNP744_V0.BIN", "A:\\PCNNP744_E75_PREVIEW.BIN", "A:\\PCNNP744_V2.BIN"
};
static const uint32_t bird_variant[] = { 0u, 8u, 2u };
static const uint32_t bird_expected_crc[] = { 0x73091afeu, 0x36aa22e8u, 0x8c00d73fu };

static uint32_t bird_check_header(int fd, uint32_t target)
{
    uint32_t got = 0u;
    uint32_t words[16];
    if (HS_SD_READ(fd, words, sizeof(words), &got) != 0 || got != sizeof(words)) return BIRD_READ;
    if (words[0] != 0x314D385Au || words[1] != 1u || words[2] != 0u) return BIRD_HEADER;
    if (words[4] != HS_BODY_LEN || words[6] != 0u || words[7] != 0xB0u) return BIRD_LENGTH;
    if (~bird_crc32_cont(0xFFFFFFFFu, (const uint8_t *)words, 0x3Cu) != words[15]) return BIRD_HEADER_CRC;
    /* Variant alone cannot identify the contents of the FAT alias. */
    if (words[8] != bird_variant[target] || words[5] != bird_expected_crc[target]) return BIRD_MODEL;
    return BIRD_OK;
}

static uint32_t bird_read_body(int fd, uint32_t target)
{
    uint32_t crc = 0xFFFFFFFFu;
    uint32_t off = 0u;
    while (off < HS_BODY_LEN) {
        uint32_t want = HS_BODY_LEN - off;
        if (want > 0x10000u) want = 0x10000u;
        uint32_t got = 0u;
        uint8_t *dst = (uint8_t *)(uintptr_t)(HS_BODY_VA + off);
        if (HS_SD_READ(fd, dst, want, &got) != 0 || got > want) return BIRD_READ;
        if (got == 0u) return BIRD_SHORT;
        crc = bird_crc32_cont(crc, dst, got);
        off += got;
    }
    return ~crc == bird_expected_crc[target] ? BIRD_OK : BIRD_BODY_CRC;
}

static uint32_t bird_try_file(volatile uint8_t *hs, const char *path,
                              uint32_t target, uint32_t *touched)
{
    const int fd = HS_SD_OPEN(path, 0u, 0x20u);
    if (fd < 0) return BIRD_NO_FILE;
    uint32_t error = bird_check_header(fd, target);
    if (error == BIRD_OK) {
        hs[6] = 4u;
        *touched = 1u;
        error = bird_read_body(fd, target);
    }
    HS_SD_CLOSE(fd);
    return error;
}

static uint32_t bird_load_sd(volatile uint8_t *hs, uint32_t target, uint32_t *touched)
{
    if (READ32(HS_FILESRV_Q_VA + 0x48u) != HS_FILESRV_DISPATCH) return BIRD_NO_FILESRV;

    uint32_t error = bird_try_file(hs, bird_paths[target], target, touched);
    if (error == BIRD_OK || *touched) return error;

    uint32_t first_error = error;
    char alias[] = "A:\\PCNNP7~1.BIN";
    for (char suffix = '1'; suffix <= '9'; ++suffix) {
        alias[10] = suffix;
        error = bird_try_file(hs, alias, target, touched);
        if (error == BIRD_OK || *touched) return error;
        if (first_error == BIRD_NO_FILE && error != BIRD_NO_FILE) first_error = error;
    }
    return first_error;
}

static uint32_t bird_swap_body(volatile uint8_t *hs, uint32_t target)
{
    uint32_t touched = 0u;
    uint32_t error = bird_load_sd(hs, target, &touched);
    if (error == BIRD_OK) {
        bird_install_body(hs, target, BIRD_OK);
    } else if (target == 2u || touched) {
        HS_MEMCPY((void *)(uintptr_t)HS_BODY_VA, (const void *)(uintptr_t)HS_STOCK_BODY_VA, HS_BODY_LEN);
        bird_install_body(hs, 2u, error);
    } else {
        hs[7] = 3u;
        *(volatile uint32_t *)(hs + 0x08) = 60u;
        *(volatile uint64_t *)(hs + 0x20) = 0ull;
        *(volatile uint32_t *)(hs + 0x14) = error;
        *(volatile uint32_t *)(hs + 0x18) = 1u;
    }
    return error;
}
