#ifndef Z502_V43_A_REQUESTS_H
#define Z502_V43_A_REQUESTS_H

#include <stddef.h>
#include <stdint.h>

enum v43_request_channel { V43_UI_MODEL, V43_KEY_MODEL, V43_STANDBY, V43_VETO };
#define V43_REQUEST_VA 0x0A0340C70Cull
#define V43_BOOT_ACK 0x8000u

/* One producer per mailbox and only CaptureService consumes. The request and
 * acknowledgement use separate halfwords so publishing during an acknowledgement
 * cannot lose the new value. The low three bits carry the operation/value.
 */
struct v43_mailbox {
    uint16_t request;
    uint16_t ack;
};
_Static_assert(sizeof(struct v43_mailbox) == 4u, "unexpected mailbox layout");

static inline struct v43_mailbox *v43_mailbox(enum v43_request_channel channel)
{
    return &((struct v43_mailbox *)(uintptr_t)V43_REQUEST_VA)[channel];
}

static inline void v43_post(enum v43_request_channel channel, uint32_t value)
{
    struct v43_mailbox *box = v43_mailbox(channel);
    uint16_t previous = __atomic_load_n(&box->request, __ATOMIC_RELAXED);
    uint16_t next = (uint16_t)(((previous & ~7u) + 8u) & 0x7fffu) | (uint16_t)value;
    /* Reserve the initial request/ack pair for the empty state. */
    if (next < 8u) next |= 8u;
    __atomic_store_n(&box->request, next, __ATOMIC_RELEASE);
}

static inline uint16_t v43_pending(enum v43_request_channel channel)
{
    struct v43_mailbox *box = v43_mailbox(channel);
    uint16_t ack = __atomic_load_n(&box->ack, __ATOMIC_ACQUIRE) & 0x7fffu;
    uint16_t request = __atomic_load_n(&box->request, __ATOMIC_ACQUIRE);
    return request != ack ? request : 0u;
}

static inline void v43_ack(enum v43_request_channel channel, uint16_t request)
{
    struct v43_mailbox *box = v43_mailbox(channel);
    uint16_t boot = __atomic_load_n(&box->ack, __ATOMIC_RELAXED) & V43_BOOT_ACK;
    __atomic_store_n(&box->ack, request | boot, __ATOMIC_RELEASE);
}

static inline int v43_boot_restored(void)
{
    return (__atomic_load_n(&v43_mailbox(V43_KEY_MODEL)->ack,
                            __ATOMIC_RELAXED) & V43_BOOT_ACK) != 0u;
}

static inline void v43_mark_boot_restored(void)
{
    uint16_t *ack = &v43_mailbox(V43_KEY_MODEL)->ack;
    uint16_t previous = __atomic_load_n(ack, __ATOMIC_RELAXED);
    __atomic_store_n(ack, previous | V43_BOOT_ACK, __ATOMIC_RELEASE);
}

#endif
