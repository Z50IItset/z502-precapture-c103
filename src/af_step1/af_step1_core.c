#include "af_step1.h"

#define MODE_MAGIC UINT64_C(0x4146313100000000)
#define MODE_TAG   UINT64_C(0xffffffff00000000)
#define MODE_BIRD  5u
#define GRID_COLS  29
#define GRID_ROWS  17
#define GRID_CELLS (GRID_COLS * GRID_ROWS)
#define ROW_PITCH  0x120
#define INVALID    INT32_MAX
#define HOLD_MS    80u

/* Include the neighboring reserved TEXT_INIT slots in the external-access
 * exclusion. Only STATE may address our own slice of this interval. */
#define TEXT_RESERVED_START UINT64_C(0x0A0340BF28)
#define TEXT_RESERVED_END   UINT64_C(0x0A0340C2F1)
#define STATE ((volatile struct af_state *)(uintptr_t)AF_STATE_VA)

extern uint32_t fw_time(void);
extern int fw_conv(uintptr_t lens, int32_t defocus_ku, int32_t *steps_q8);

static int ddr(uintptr_t va, size_t size, uintptr_t alignment)
{
    return (va & (alignment - 1)) == 0 && va >= AF_DDR_LOW &&
           va < AF_DDR_HIGH && size <= AF_DDR_HIGH - va &&
           (va >= TEXT_RESERVED_END || va + size <= TEXT_RESERVED_START);
}

/* Call sites check the entire covered span, including the offset of the
 * last access. Nested pointers are checked separately before use. */
static uint64_t rd64(uintptr_t va) { return *(const volatile uint64_t *)va; }
static int32_t rd32(uintptr_t va) { return *(const volatile int32_t *)va; }
static uint16_t rd16(uintptr_t va) { return *(const volatile uint16_t *)va; }

static uint64_t abs64(int64_t value)
{
    return value < 0 ? (uint64_t)(-value) : (uint64_t)value;
}

static unsigned clamp_u(unsigned value, unsigned low, unsigned high)
{
    return value < low ? low : value > high ? high : value;
}

static int stock_bird(uintptr_t *options)
{
    uintptr_t opt = rd64(AF_SPATIAL + 0x90);
    if (!ddr(opt, 0x13c, 8) || rd32(opt + 0x138) != MODE_BIRD)
        return 0;
    if (options != NULL)
        *options = opt;
    return 1;
}

int af5_mode_tap(uintptr_t result)
{
    int replay = ddr(result, 4, 4);
    unsigned bird = replay && stock_bird(NULL);
    uint64_t old = __atomic_load_n(&STATE->mode_token, __ATOMIC_RELAXED);
    if ((old & MODE_TAG) != MODE_MAGIC) {
        if (bird)
            __atomic_store_n(&STATE->mode_token, MODE_MAGIC | 1u, __ATOMIC_RELEASE);
        return replay;
    }
    if ((old & 1u) != bird) {
        uint32_t generation = ((uint32_t)old + 2u) & ~1u;
        __atomic_store_n(&STATE->mode_token, MODE_MAGIC | generation | bird, __ATOMIC_RELEASE);
    }
    return replay;
}

static uint64_t bird_token(uintptr_t *options)
{
    uint64_t token = __atomic_load_n(&STATE->mode_token, __ATOMIC_ACQUIRE);
    if ((token & (MODE_TAG | 1u)) != (MODE_MAGIC | 1u) || !stock_bird(options))
        return 0;
    return token;
}

unsigned af4_static(uint32_t magnitude, int32_t signed_error, uint32_t aperture,
                    uintptr_t ctx, uintptr_t cmd, uintptr_t status, uintptr_t history)
{
    uint64_t token = bird_token(NULL);
    if (!token || ctx != AF_SERVO_CTX || aperture == 0 || aperture > 0x4000 ||
        magnitude != abs64(signed_error) || !ddr(cmd, 0x18, 4) ||
        !ddr(status, 1, 1) || !ddr(history, 0x20, 16))
        return AF_STOCK;

    uintptr_t pred = rd64(ctx + 0x50);
    uintptr_t mount = rd64(ctx + 0x28);
    if (!ddr(pred, 0x4c, 8) || !ddr(mount, 0x30, 8))
        return AF_STOCK;
    int32_t target = rd32(pred + 0x44);
    if (target == INVALID)
        return AF_STOCK;

    volatile struct af_static_history *old = &STATE->stationary;
    uint32_t now = (uint32_t)rd32(ctx + 0x20);
    uint32_t floor = aperture < 0x2d4 ? 0xa00 : 0xf00;
    uint32_t deadband = clamp_u(5u * aperture, floor, 0x2000);
    int32_t sign = (signed_error > 0) - (signed_error < 0);
    unsigned decision;
    if (magnitude <= deadband) {
        sign = 0;
        decision = AF_HOLD;
    } else if (magnitude >= (deadband * 5u) / 2u) {
        decision = AF_PASS;
    } else if (old->token == token && old->sign == sign && now - old->ms <= HOLD_MS) {
        decision = AF_DAMPED;
    } else {
        decision = AF_HOLD;
    }

    int32_t damped = 0;
    uint32_t stamp = 0;
    if (decision == AF_DAMPED) {
        /* The stock call at 40E10BAC samples this cache before reaching #4.
         * 40DEEDD4 publishes the raw encoder count. Avoid a second transaction. */
        int32_t position = rd32(AF_POSITION);
        if (abs64(position) > INT32_MAX / 10u)
            return AF_STOCK;
        int64_t delta = (int64_t)target - position;
        uint64_t steps = abs64(delta);
        int32_t mount_type = rd32(mount + 0x2c);
        if (mount_type != 1 && mount_type != 3)
            return AF_STOCK;
        unsigned gain = mount_type == 3 ? 3u : 5u;
        uint64_t scaled = (steps * gain + 4u) >> 3;
        if (steps && scaled == 0)
            scaled = 1;
        damped = (int32_t)((int64_t)position + (delta < 0 ? -(int64_t)scaled : (int64_t)scaled));
        stamp = fw_time();
    }
    if (bird_token(NULL) != token || rd64(ctx + 0x50) != pred ||
        rd64(ctx + 0x28) != mount)
        return AF_STOCK;
    old->sign = sign;
    old->ms = now;
    old->token = token;
    if (decision == AF_DAMPED) {
        *(volatile uint8_t *)status = 1;
        *(volatile int32_t *)cmd = 0;
        *(volatile int32_t *)(cmd + 4) = damped;
        *(volatile uint32_t *)(cmd + 8) = stamp;
    }
    return decision;
}

struct pose {
    int32_t x, y, width, height;
    int32_t pitch, col_width, x0, y0;
    int32_t row, col;
};

static int load_box(uintptr_t ipu, unsigned offset, int max_width, struct pose *pose)
{
    int32_t w = (int16_t)rd16(ipu + offset + 4);
    int32_t h = (int16_t)rd16(ipu + offset + 6);
    if (w <= 0 || w > max_width || h <= 0 || h > 0x240)
        return 0;
    pose->x = (int16_t)rd16(ipu + offset);
    pose->y = (int16_t)rd16(ipu + offset + 2);
    pose->width = w;
    pose->height = h;
    return 1;
}

static int grid_pose(uintptr_t options, struct pose *pose)
{
    unsigned area = (uint32_t)rd32(AF_SPATIAL + 0x14);
    uintptr_t ipu = rd64(AF_SPATIAL + 0xa8);
    if (area < 1 || area > 7 || !ddr(ipu, 0x8e, 4) || rd16(ipu + 0x8c))
        return 0;

    unsigned eye = (uint32_t)rd32(ipu + 0x14);
    int source = AF_S1_EYE_SUBBOX;
    if (!((eye == 1 && load_box(ipu, 0x60, 0x240, pose)) ||
          (eye == 2 && load_box(ipu, 0x74, 0x240, pose)))) {
        if (!load_box(ipu, 0x24, 0x160, pose))
            return 0;
        source = AF_S1_HEAD_SUBBOX;
    }

    int32_t shift = rd32(options + 0x64);
    pose->pitch = rd32(AF_SPATIAL + 0x44);
    pose->col_width = rd32(AF_SPATIAL + 0x48);
    pose->x0 = rd32(AF_SPATIAL + 0x4c);
    int32_t y0 = rd32(AF_SPATIAL + 0x50);
    if (pose->pitch <= 0 || pose->pitch > 0x4000 ||
        pose->col_width <= 0 || pose->col_width > 0x4000 ||
        abs64(pose->x0) > 0x10000 || abs64(y0) > 0x10000 ||
        abs64(shift) > 32)
        return 0;
    pose->y0 = y0 + shift * 96;
    int32_t dx = pose->x - pose->x0 - pose->col_width / 2 + pose->pitch / 2;
    int32_t dy = pose->y - pose->y0 + 0x60;
    pose->col = (int32_t)clamp_u(dx > 0 ? (unsigned)(dx / pose->pitch) : 0u, 0, GRID_COLS - 1);
    pose->row = (int32_t)clamp_u(dy > 0 ? (unsigned)(dy / ROW_PITCH) : 0u, 0, GRID_ROWS - 1);
    return source;
}

static int index_in_grid(int row, int col)
{
    return (unsigned)row < GRID_ROWS && (unsigned)col < GRID_COLS;
}

static int32_t candidate_key(uintptr_t records, unsigned rank)
{
    return rd32(records + (uintptr_t)rank * 8 + 8);
}

int af7_replay_ok(uint32_t count, uintptr_t records, uintptr_t entry_sp)
{
    /* The native sorter writes a header and at most N 8-byte records. */
    size_t bytes = 4u + (count & 255u) * 8u;
    return ddr(entry_sp, 0x360, 16) && records == entry_sp + 0x360 &&
           ddr(records, bytes, 4);
}

uint32_t af7_vote(uint32_t count, uintptr_t records, uint32_t stock_rank,
                  uintptr_t ctx, uintptr_t entry_sp)
{
    uintptr_t opt;
    uint64_t token = bird_token(&opt);
    /* Keep plugin reads below the original 0x430-byte locals. The stock
     * sorter itself still receives the exact original w0/x1. */
    unsigned n = count & 255u;
    unsigned original = stock_rank & 255u;
    if (!token || n != count || n < 3 || n > 25 || original >= n ||
        !ddr(entry_sp, 0x430, 16) || records != entry_sp + 0x360 ||
        !ddr(ctx, 0x74c72 + GRID_CELLS * 2, 8))
        return stock_rank;

    uintptr_t band = rd64(entry_sp + 0xa8);
    if (!ddr(band, 8, 4))
        return stock_rank;
    int32_t raw_band = rd32(band + 4);
    if (raw_band <= 0 || raw_band == INVALID)
        return stock_rank;
    unsigned width = clamp_u((unsigned)raw_band, 0x200, 0x3200);
    struct pose pose;
    if (!grid_pose(opt, &pose))
        return stock_rank;

    int32_t plane[9];
    unsigned cells = 0;
    for (int r = pose.row - 1; r <= pose.row + 1; ++r) {
        for (int c = pose.col - 1; c <= pose.col + 1; ++c) {
            if (!index_in_grid(r, c))
                continue;
            unsigned i = (unsigned)(r * GRID_COLS + c);
            int32_t def = rd32(ctx + 0x73930 + i * 4);
            if (def != INVALID && rd16(ctx + 0x74c72 + i * 2) < 3)
                plane[cells++] = def;
        }
    }
    if (cells < 3)
        return stock_rank;
    int32_t stock_depth = candidate_key(records, original);
    if (stock_depth == INVALID)
        return stock_rank;

    volatile struct af_vote_history *old = &STATE->vote;
    uint32_t now = (uint32_t)rd32(AF_SERVO_CTX + 0x20);
    int keep_position = old->token == token && now - old->ms <= HOLD_MS;
    int32_t previous = keep_position ? old->depth : stock_depth;
    uint64_t best_distance = UINT64_MAX;
    unsigned best = original, best_score = 0, best_support = 0, original_support = 0;
    int ambiguous = 0;
    int32_t best_depth = stock_depth;
    /* Score the actual buffer records, including the unsorted suffix. The
     * returned index is consumed directly by the stock instruction at +0x20. */
    for (unsigned i = 0; i < n; ++i) {
        int32_t key = candidate_key(records, i);
        if (key == INVALID)
            continue;
        unsigned support = 0, cluster = 0;
        for (unsigned j = 0; j < cells; ++j)
            support += abs64((int64_t)plane[j] - key) <= width;
        for (unsigned j = 0; j < n; ++j) {
            int32_t other = candidate_key(records, j);
            cluster += other != INVALID && abs64((int64_t)other - key) <= width;
        }
        if (i == original)
            original_support = support;
        uint64_t distance = abs64((int64_t)previous - key);
        unsigned score = 8u * support + 4u * (cluster < 4u ? cluster : 4u) +
                         (keep_position && distance <= width ? 4u : 0u);
        if (score > best_score || (score == best_score && distance < best_distance)) {
            best = i;
            best_depth = key;
            best_support = support;
            best_score = score;
            best_distance = distance;
            ambiguous = 0;
        } else if (score == best_score && distance == best_distance &&
                   abs64((int64_t)key - best_depth) > width) {
            ambiguous = 1;
        }
    }
    if (bird_token(NULL) != token)
        return stock_rank;
    if (ambiguous || best_support < 3 || best_support < original_support + 2 ||
        abs64((int64_t)best_depth - stock_depth) <= width) {
        best = original;
        best_depth = stock_depth;
    }
    old->depth = best_depth;
    old->ms = now;
    old->token = token;
    return best == original ? stock_rank : best;
}

uint64_t af8_coast(int32_t error, uintptr_t ctx)
{
    uint64_t replay = UINT64_C(1) << 32;
    if (!ddr(ctx, 0x14, 4))
        return (uint32_t)error;
    uintptr_t opt;
    uint64_t token = bird_token(&opt);
    if (!token || ctx != AF_SPATIAL || error == INVALID || error == INT32_MIN)
        return replay | (uint32_t)error;
    struct pose pose;
    if (!grid_pose(opt, &pose))
        return replay | (uint32_t)error;

    volatile struct af_coast_history *old = &STATE->coast;
    int32_t band = rd32(ctx + 0x60);
    if (band == INVALID)
        return replay | (uint32_t)error;
    unsigned t = band > 0 ? clamp_u((unsigned)band >> 3, 0x200, 0x3200) : 0x640;
    uint32_t now = (uint32_t)rd32(AF_SERVO_CTX + 0x20);
    if (bird_token(NULL) != token)
        return replay | (uint32_t)error;
    if (old->token == token && now - old->ms <= HOLD_MS && old->holds < 2 &&
        abs64((int64_t)pose.x - old->x) + abs64((int64_t)pose.y - old->y) < 8u &&
        abs64((int64_t)error - old->error) > 2u * t) {
        ++old->holds;
        return replay | (uint32_t)old->error;
    }
    old->x = pose.x;
    old->y = pose.y;
    old->error = error;
    old->ms = now;
    old->holds = 0;
    old->token = token;
    return replay | (uint32_t)error;
}

static int32_t calibrated_cell(uintptr_t def, unsigned i, unsigned st, int32_t bias)
{
    if (st >= 2)
        return INVALID;
    int32_t depth = rd32(def + i * 4);
    int64_t cal = (int64_t)depth - bias;
    if (depth == INVALID || cal >= INT32_MAX || cal < INT32_MIN)
        return INVALID;
    return (int32_t)cal;
}

static int32_t fuse_neighbors(uintptr_t def, uintptr_t status, int32_t bias,
                              const struct pose *pose, int32_t center, unsigned center_st)
{
    unsigned rx = clamp_u((unsigned)pose->width / 2, (unsigned)pose->pitch,
                          (unsigned)pose->pitch + (unsigned)pose->pitch / 2);
    unsigned ry = clamp_u((unsigned)pose->height / 2, 0xf0, 0x130);
    int64_t total = 0;
    uint32_t weight_sum = 0;
    unsigned used = 0;
    for (int r = pose->row - 1; r <= pose->row + 1; ++r) {
        for (int c = pose->col - 1; c <= pose->col + 1; ++c) {
            if (!index_in_grid(r, c))
                continue;
            unsigned ax = (unsigned)abs64(pose->x0 + c * pose->pitch + pose->col_width / 2 - pose->x);
            unsigned ay = (unsigned)abs64(pose->y0 + r * ROW_PITCH + 0x30 - pose->y);
            int is_center = r == pose->row && c == pose->col;
            if (!is_center && (ax > rx || ay > ry))
                continue;
            unsigned i = (unsigned)(r * GRID_COLS + c);
            unsigned st = is_center ? center_st : rd16(status + i * 2);
            int32_t cal = is_center ? center : calibrated_cell(def, i, st, bias);
            if (cal == INVALID)
                continue;
            uint64_t delta = abs64((int64_t)cal - center);
            unsigned depth = delta <= 12000u ? 4u : delta <= 24000u ? 1u : 0u;
            unsigned nx = clamp_u((ax << 7) / (unsigned)pose->pitch, 0, 512);
            unsigned ny = clamp_u((ay << 7) / ROW_PITCH, 0, 512);
            unsigned quality = st == 0 ? 4u : 1u;
            unsigned w = (262144u / (4096u + nx * nx + ny * ny)) * quality * depth;
            used += w != 0;
            weight_sum += w;
            total += (int64_t)cal * w;
        }
    }
    // Eye fusion requires support from at least two cells in this frame.
    if (used < 2)
        return INVALID;
    return (int32_t)(total / (int64_t)weight_sum);
}

static int32_t cell_target(uintptr_t lens, int32_t h_cap, int32_t lead, int32_t cal)
{
    int32_t steps_q8 = 0;
    if (cal == INVALID || !fw_conv(lens, cal / 1000, &steps_q8))
        return INVALID;
    int64_t target = (int64_t)h_cap - ((int64_t)steps_q8 + lead) / 256;
    return target >= INT32_MAX || target < INT32_MIN ? INVALID : (int32_t)target;
}

static void publish_s1(int32_t t_eye, int32_t t_win, int32_t stock,
                       unsigned st, unsigned source, unsigned applied)
{
    volatile af_s1_telem_t *telem = &STATE->s1_telem;
    uint32_t seq = (__atomic_load_n(&telem->frame_seq, __ATOMIC_RELAXED) + 1u) &
                   ~AF_S1_SEQ_BUSY;
    if (!seq)
        seq = 1;
    __atomic_store_n(&telem->frame_seq, seq | AF_S1_SEQ_BUSY, __ATOMIC_RELAXED);
    __atomic_thread_fence(__ATOMIC_RELEASE);
    telem->t_cell_eye = t_eye;
    telem->t_cell_win = t_win;
    telem->t_raw_spatial = stock;
    telem->st_cell_eye = st;
    telem->ipu_subbox_src = source;
    telem->s1_applied = applied;
    __atomic_store_n(&telem->frame_seq, seq, __ATOMIC_RELEASE);
}

void af16_fuse(uintptr_t pkt, uintptr_t lens, uintptr_t ctx, int32_t lead)
{
    uintptr_t opt;
    uint64_t token = bird_token(&opt);
    if (!token || ctx != AF_FINAL_CTX || pkt == AF_CAND_B_PKT ||
        !ddr(pkt, 0x10, 4) || !ddr(lens, 12, 4))
        return;
    uintptr_t u = rd64(ctx + 0x50);
    if (u != AF_U_CAND_A || !ddr(u, 0x10, 4))
        return;
    int32_t stock = rd32(u + 8);
    if (stock == INVALID || rd32(u + 4) != stock)
        return;

    uintptr_t def = rd64(AF_SPATIAL + 0xf0);
    uintptr_t status = rd64(AF_SPATIAL + 0xf8);
    uintptr_t channels = rd64(AF_SPATIAL + 0x100);
    uintptr_t table_root = rd64(AF_SPATIAL + 0x98);
    if (!ddr(def, GRID_CELLS * 4, 4) || !ddr(status, GRID_CELLS * 2, 2) ||
        (channels && !ddr(channels, GRID_CELLS * 2, 2)))
        return;
    /* No count contract was established for a populated bank-0 table.
     * The packet-bias path is available only when the bank is absent. */
    if (table_root && (!ddr(table_root, 8, 8) || rd64(table_root) != 0))
        return;

    struct pose pose;
    unsigned source = grid_pose(opt, &pose);
    if (!source)
        return;
    int32_t bias = rd32(pkt + 8);
    if (bias == INVALID)
        bias = 0;
    int32_t h_cap = rd32(pkt + 0x0c);
    unsigned center_i = (unsigned)(pose.row * GRID_COLS + pose.col);
    unsigned st = rd16(status + center_i * 2);
    int32_t center = calibrated_cell(def, center_i, st, bias);
    int32_t fused = INVALID;
    if (center != INVALID) {
        if (source == AF_S1_HEAD_SUBBOX) {
            // The compact head center can stand alone during eye acquisition.
            if (st == 0)
                fused = center;
        } else {
            fused = fuse_neighbors(def, status, bias, &pose, center, st);
        }
    }

    int32_t t_eye = cell_target(lens, h_cap, lead, center);
    // C1.03's selected cell is the packed u16 column/row at AF_GRID_WIN.
    uint32_t win = (uint32_t)rd32(AF_GRID_WIN);
    unsigned col = win & 0xffffu;
    unsigned row = win >> 16;
    int32_t t_win = INVALID;
    if (row < GRID_ROWS && col < GRID_COLS) {
        unsigned i = row * GRID_COLS + col;
        t_win = i == center_i ? t_eye : cell_target(lens, h_cap, lead,
                   calibrated_cell(def, i, rd16(status + i * 2), bias));
    }
    int32_t target = fused == center ? t_eye : cell_target(lens, h_cap, lead, fused);
    unsigned applied = 0;
    if (target != INVALID && bird_token(NULL) == token && rd64(ctx + 0x50) == u &&
        rd32(u + 4) == stock && rd32(u + 8) == stock) {
        /* Same write pair as the finalizer. Address and both words validated. */
        __asm__ volatile ("stp %w1, %w1, [%0]" : : "r"(u + 4), "r"(target) : "memory");
        applied = 1;
    }
    publish_s1(t_eye, t_win, stock, st, source, applied);
}
