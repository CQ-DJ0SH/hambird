/* The sealed envelope every message travels in, and the framing of a WebSocket client. No I/O in here. */
#include <stdio.h>
#include <string.h>
#include "hb.h"

#define BODY_MAX 3072

static void mac(const hb_seal *s, char direction, long long n, const char *body, char out[65]) {
    static char text[BODY_MAX + 96];
    uint8_t sum[32];
    int len = snprintf(text, sizeof text, "%c:%s:%lld:%s", direction, s->nonce, n, body);
    hb_hmac_sha256(s->key, 32, (const uint8_t *)text, (size_t)len, sum);
    hb_hex(sum, 32, out);
}

int hb_seal_write(hb_seal *s, const char *body, char *out, int max) {
    static char escaped[BODY_MAX + 512];
    char sign[65];
    if (strlen(body) >= BODY_MAX || hb_js_escape(body, escaped, sizeof escaped) < 0) return -1;
    mac(s, 'u', ++s->sent, body, sign);
    int n = snprintf(out, (size_t)max, "{\"n\":%lld,\"body\":\"%s\",\"mac\":\"%s\"}", s->sent, escaped, sign);
    return n < max ? n : -1;
}

int hb_seal_read(hb_seal *s, const char *text, int n, char *body, int max) {
    hb_span env = {text, n}, v;
    long long count;
    char sign[80], want[65];
    int len, diff = 0;
    if (max > BODY_MAX) max = BODY_MAX;
    if (!hb_js_get(env, "n", &v) || !hb_js_int(v, &count) || count <= s->seen) return -1;
    if (!hb_js_get(env, "mac", &v) || hb_js_str(v, sign, sizeof sign) != 64) return -1;
    if (!hb_js_get(env, "body", &v) || (len = hb_js_str(v, body, max)) < 0) return -1;
    mac(s, 's', count, body, want);
    for (int i = 0; i < 64; i++) diff |= want[i] ^ (sign[i] >= 'A' && sign[i] <= 'F' ? sign[i] + 32 : sign[i]);
    if (diff) return -1;
    s->seen = count;
    return len;
}

int hb_ws_accept(const char *request, int n, char *out, int max) {
    static const char b64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    static const char name[] = "sec-websocket-key:";
    char joined[128], reply[32];
    uint8_t sum[21] = {0};
    int k = 0, o = 0;
    if (n < 4 || memcmp(request, "GET ", 4)) return -1;
    for (int i = 0; i + (int)sizeof name - 1 < n && !k; i++) {
        int j = 0;
        while (j < (int)sizeof name - 1 && (request[i + j] | 0x20) == name[j]) j++;      /* header names in any case */
        if (j < (int)sizeof name - 1 || (i && request[i - 1] != '\n')) continue;
        for (i += j; i < n && request[i] == ' '; i++) {
        }
        while (i < n && request[i] > ' ' && k < 64) joined[k++] = request[i++];
    }
    if (k < 16) return -1;
    strcpy(joined + k, "258EAFA5-E914-47DA-95CA-C5AB0DC85B11");
    hb_sha1((const uint8_t *)joined, strlen(joined), sum);
    for (int i = 0; i < 21; i += 3) {
        uint32_t v = (uint32_t)sum[i] << 16 | (uint32_t)sum[i + 1] << 8 | sum[i + 2];
        reply[o++] = b64[v >> 18];
        reply[o++] = b64[(v >> 12) & 63];
        reply[o++] = b64[(v >> 6) & 63];
        reply[o++] = i == 18 ? '=' : b64[v & 63];
    }
    reply[o] = 0;
    o = snprintf(out, (size_t)max, "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                 "Sec-WebSocket-Accept: %s\r\n\r\n", reply);
    return o < max ? o : -1;
}

int hb_ws_frame(uint8_t *out, int max, int opcode, const uint8_t *data, int n) {
    int head = n < 126 ? 2 : 4;
    if (n > 65535 || head + n > max) return -1;
    out[0] = (uint8_t)(0x80 | opcode);
    if (n < 126)
        out[1] = (uint8_t)n;
    else {
        out[1] = 126;
        out[2] = (uint8_t)(n >> 8);
        out[3] = (uint8_t)n;
    }
    memcpy(out + head, data, (size_t)n);
    return head + n;
}

int hb_ws_parse(uint8_t *buf, int n, int *opcode, uint8_t **payload, int *len) {
    if (n < 2) return 0;
    int head = 2, size = buf[1] & 0x7F, masked = buf[1] & 0x80;
    if (!(buf[0] & 0x80) || size == 127) return -1;        /* no fragments, no huge frames */
    if (size == 126) {
        if (n < 4) return 0;
        size = buf[2] << 8 | buf[3];
        head = 4;
    }
    if (masked) head += 4;
    if (n < head + size) return 0;
    if (masked)                                            /* what a caller sends is masked; a complete frame is looked at once */
        for (int i = 0; i < size; i++) buf[head + i] ^= buf[head - 4 + (i & 3)];
    *opcode = buf[0] & 15;
    *payload = buf + head;
    *len = size;
    return head + size;
}
