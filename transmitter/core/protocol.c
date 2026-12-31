/* HamBird air protocol, the parts a transmitter needs. Mirrors server/hambird_server/protocol.py. */
#include <string.h>
#include "hb.h"

enum { BEACON = 1, CALL = 2, BROADCAST = 3, IDENT = 6 };      /* 4 and 5 carry a receiver's firmware */

static int digit(char c) {
    if (c >= 'a' && c <= 'z') c = (char)(c - 32);
    if (c >= 'A' && c <= 'Z') return c - 'A' + 1;
    if (c >= '0' && c <= '9') return c - '0' + 27;
    return c == '/' ? 37 : -1;
}

/* Call sign (A-Z, 0-9, '/', at most 9 characters) as a base-38 number in 6 bytes. */
static bool pack_call(const char *text, uint8_t out[6]) {
    size_t n = strlen(text);
    uint64_t v = 0;
    if (n < 1 || n > HB_CALL_CHARS) return false;
    for (size_t i = 0; i < HB_CALL_CHARS; i++) {
        int d = i < n ? digit(text[i]) : 0;
        if (d < 0) return false;
        v = v * 38 + (uint64_t)d;
    }
    for (int i = 0; i < 6; i++) out[i] = (uint8_t)(v >> (40 - 8 * i));
    return true;
}

bool hb_is_call(const char *text) {
    uint8_t six[6];
    return pack_call(text, six);
}

static void head(uint8_t *out, int kind, int sender, int slot) {
    out[0] = (uint8_t)(kind << 4);
    out[1] = (uint8_t)((sender & 15) << 4 | (slot & 15));
}

int hb_build_beacon(uint8_t *out, int sender, int slot, uint32_t minute, int announce) {
    head(out, BEACON, sender, slot);
    for (int i = 0; i < 4; i++) out[2 + i] = (uint8_t)(minute >> (24 - 8 * i));
    out[6] = (uint8_t)announce;
    return 7;
}

int hb_build_call(uint8_t *out, int sender, int slot, const char *target, const char *source) {
    head(out, CALL, sender, slot);
    return pack_call(target, out + 2) && pack_call(source, out + 8) ? 14 : 0;
}

int hb_build_broadcast(uint8_t *out, int sender, int slot, const char calls[][HB_CALL_CHARS + 1], int n) {
    int count = 0;
    head(out, BROADCAST, sender, slot);
    for (int i = 0; i < n && count < HB_LIST_MAX; i++)
        if (pack_call(calls[i], out + 3 + 6 * count)) count++;
    out[2] = (uint8_t)count;
    return 3 + 6 * count;
}

int hb_build_ident(uint8_t *out, int sender, int slot, const char *call) {
    head(out, IDENT, sender, slot);
    return pack_call(call, out + 2) ? 8 : 0;
}

/* Milliseconds on air of a frame (explicit header, CRC on); above 16 ms per symbol the chip sends with low data
 * rate optimisation, two bits less a symbol. */
int hb_airtime_ms(int bytes, int sf, int bw, int cr, int preamble) {
    bool ldro = (1L << sf) * 1000 > 16L * bw;
    int per = 4 * (ldro ? sf - 2 : sf), bits = 8 * bytes - 4 * sf + 28 + 16;
    int blocks = bits > 0 ? (bits + per - 1) / per : 0;
    long quarters = 4L * preamble + 17 + 32 + 4L * blocks * cr;
    return (int)(quarters * (1L << sf) * 1000 / (4L * bw)) + 1;
}
