#ifndef AF_STEP1_H
#define AF_STEP1_H

/* Constants shared by the C payload, assembler and offline auditor. */
#define AF_DDR_LOW       0x0A00000000
#define AF_DDR_HIGH      0x0B00000000
#define AF_STATE_VA      0x0A0340C028
#define AF_STATE_END     0x0A0340C200
#define AF_STATE_BYTES   0x68
#define AF_SPATIAL       0x0A0393CC00
#define AF_GRID_WIN      0x0A0393C9E8
#define AF_S1_TELEM_VA   0x0A0340C070
#define AF_S1_TELEM_BYTES 0x1C
#define AF_S1_SEQ_BUSY   0x80000000
#define AF_S1_EYE_SUBBOX  1
#define AF_S1_HEAD_SUBBOX 2
#define AF_SERVO_CTX     0x0A0393F5D0
#define AF_POSITION      0x0A039354E0
#define AF_FINAL_CTX     0x0A03942ED0
#define AF_U_CAND_A      0x0A0393FAD0
#define AF_CAND_B_PKT    0x0A03A1D710

#define AF_STOCK  0
#define AF_HOLD   1
#define AF_PASS   2
#define AF_DAMPED 3

#define AF4_NEXT   0x40E10C00
#define AF4_HOLD   0x40E10C0C
#define AF4_PASS   0x40E10E4C
#define AF4_DAMPED 0x40E10E68
#define AF5_NEXT   0x40E00728
#define AF7_SORT   0x40E10008
#define AF8_NEXT   0x40E00D54
#define AF16_NEXT  0x40E18688
#define AF_FW_TIME 0x40DB7F8C
#define AF_FW_CONV 0x40DBB8EC

#ifndef __ASSEMBLER__
#include <stddef.h>
#include <stdint.h>

struct af_static_history {
    uint64_t token;
    uint32_t ms;
    int32_t sign;
};

struct af_vote_history {
    uint64_t token;
    uint32_t ms;
    int32_t depth;
};

struct af_coast_history {
    uint64_t token;
    uint32_t ms;
    int32_t x;
    int32_t y;
    int32_t error;
    uint32_t holds;
};

/* Read-only ABI for the black box. The two cell targets are encoder steps
 * from unpooled Grid A, with the same packet bias and lead as S1-W.
 * INT32_MAX means a cell target is unavailable. t_raw_spatial is the
 * original finalizer result. st_cell_eye describes the selected center
 * (eye or head). s1_applied is one only after both target words are written.
 *
 * Single writer: #16 publishes once per evaluated Bird Cand-A invocation.
 * Readers acquire-load frame_seq, copy the fields, then issue a read
 * barrier before rereading frame_seq. Accept only equal, nonzero values
 * with the busy bit clear. The low 31 bits advance once per publication.
 */
typedef struct {
    int32_t t_cell_eye;
    int32_t t_cell_win;
    int32_t t_raw_spatial;
    uint32_t st_cell_eye;
    uint32_t ipu_subbox_src;
    uint32_t s1_applied;
    uint32_t frame_seq;
} af_s1_telem_t;

struct af_state {
    uint64_t mode_token;
    struct af_static_history stationary;
    struct af_vote_history vote;
    struct af_coast_history coast;
    af_s1_telem_t s1_telem;
};

_Static_assert(sizeof(af_s1_telem_t) == AF_S1_TELEM_BYTES, "S1 telemetry size");
_Static_assert(offsetof(af_s1_telem_t, t_cell_eye) == 0x00 &&
               offsetof(af_s1_telem_t, t_cell_win) == 0x04 &&
               offsetof(af_s1_telem_t, t_raw_spatial) == 0x08 &&
               offsetof(af_s1_telem_t, st_cell_eye) == 0x0c &&
               offsetof(af_s1_telem_t, ipu_subbox_src) == 0x10 &&
               offsetof(af_s1_telem_t, s1_applied) == 0x14 &&
               offsetof(af_s1_telem_t, frame_seq) == 0x18, "S1 telemetry layout");
_Static_assert(offsetof(struct af_state, s1_telem) == 72 &&
               AF_STATE_VA + offsetof(struct af_state, s1_telem) == AF_S1_TELEM_VA,
               "S1 telemetry address");
_Static_assert(sizeof(struct af_state) == AF_STATE_BYTES, "STATE layout");
_Static_assert(AF_STATE_VA % 8 == 0, "STATE alignment");
_Static_assert(AF_STATE_VA + sizeof(struct af_state) <= 0x0A0340C1F2, "STATE reaches TEXT_INIT CE");
_Static_assert(sizeof(struct af_state) <= AF_STATE_END - AF_STATE_VA, "STATE overlaps next slot");
_Static_assert(AF_STATE_VA >= AF_DDR_LOW && AF_STATE_END <= AF_DDR_HIGH, "STATE outside DDR");

unsigned af4_static(uint32_t magnitude, int32_t signed_error, uint32_t aperture,
                    uintptr_t ctx, uintptr_t cmd, uintptr_t status, uintptr_t history);
int af5_mode_tap(uintptr_t result);
int af7_replay_ok(uint32_t count, uintptr_t records, uintptr_t entry_sp);
uint32_t af7_vote(uint32_t count, uintptr_t records, uint32_t stock_rank,
                  uintptr_t ctx, uintptr_t entry_sp);
uint64_t af8_coast(int32_t error, uintptr_t ctx);
void af16_fuse(uintptr_t pkt, uintptr_t lens, uintptr_t ctx, int32_t lead);
#endif
#endif
