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

int hb_ws_request(char *out, int max, const char *host, int port, const char *path, const uint8_t nonce[16]) {
    static const char b64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    char key[25];
    for (int i = 0, o = 0; i < 16; i += 3) {
        uint32_t v = (uint32_t)nonce[i] << 16 | (i + 1 < 16 ? (uint32_t)nonce[i + 1] << 8 : 0) | (i + 2 < 16 ? nonce[i + 2] : 0);
        key[o++] = b64[v >> 18];
        key[o++] = b64[(v >> 12) & 63];
        key[o++] = i + 1 < 16 ? b64[(v >> 6) & 63] : '=';
        key[o++] = i + 2 < 16 ? b64[v & 63] : '=';
    }
    key[24] = 0;
    int n = snprintf(out, (size_t)max, "GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                     "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n", path, host, port, key);
    return n < max ? n : -1;
}

int hb_ws_frame(uint8_t *out, int max, int opcode, const uint8_t *data, int n, const uint8_t mask[4]) {
    int head = n < 126 ? 2 : 4;
    if (n > 65535 || head + 4 + n > max) return -1;
    out[0] = (uint8_t)(0x80 | opcode);
    if (n < 126)
        out[1] = (uint8_t)(0x80 | n);
    else {
        out[1] = 0x80 | 126;
        out[2] = (uint8_t)(n >> 8);
        out[3] = (uint8_t)n;
    }
    memcpy(out + head, mask, 4);
    for (int i = 0; i < n; i++) out[head + 4 + i] = data[i] ^ mask[i & 3];
    return head + 4 + n;
}

int hb_ws_parse(const uint8_t *buf, int n, int *opcode, const uint8_t **payload, int *len) {
    if (n < 2) return 0;
    int head = 2, size = buf[1] & 0x7F;
    if (!(buf[0] & 0x80) || buf[1] & 0x80 || size == 127) return -1;      /* no fragments, no mask from a server, no huge frames */
    if (size == 126) {
        if (n < 4) return 0;
        size = buf[2] << 8 | buf[3];
        head = 4;
    }
    if (n < head + size) return 0;
    *opcode = buf[0] & 15;
    *payload = buf + head;
    *len = size;
    return head + size;
}
