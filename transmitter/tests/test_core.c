/* Tests of the C core on a desk: against values from the server's own code (vectors.h) and with a board whose
 * clock, bridge and heat sink the test sets. Run with `make test`. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../core/hb.h"
#include "../host/fake.h"
#include "vectors.h"

/* ---- the board of the test */
static int64_t micros = 5000000, epoch = 1798480000000LL;  /* every look at the clock takes 20 us */
static bool clock_set = true, ota_trial, ota_applied_call;
static float swr = 1.2f, temp = 30;
static int pa_changes, pa_on_outside_frame, written, restarts;
static uint8_t image[8192];
static char saved[700];

int64_t hal_mono_ms(void) { return (micros += 20) / 1000; }
int64_t hal_now_ms(void) { return clock_set ? epoch + hal_mono_ms() : -1; }
void hal_sleep_ms(int ms) { micros += (int64_t)ms * 1000; }
void hal_feed(void) {}
void hal_led(int led, bool on) { (void)led; (void)on; }
void hal_random(uint8_t *out, int n) { memset(out, 0x5A, (size_t)n); }
const char *hal_board(void) { return "test board"; }
const char *hal_reset_cause(void) { return "power on"; }
void hal_restart(void) { restarts++; }
void hal_pa(int level) { fake_radio.level = level; pa_changes++; }
bool hal_power(float *fwd, float *rev) {
    float r = (swr - 1) / (swr + 1);
    if (!fake_radio.tx && fake_radio.level) pa_on_outside_frame++;
    *fwd = 30.0f * fake_radio.level / 3200;
    *rev = *fwd * r * r;
    return true;
}
bool hal_temperature(float *c) { *c = temp; return true; }
int hal_wifi_dbm(void) { return -60; }
int hal_settings_load(char *out, int max) { return snprintf(out, (size_t)max, "%s", saved); }
void hal_settings_save(const char *text) { snprintf(saved, sizeof saved, "%s", text); }
void hal_net_poll(void) {}
bool hal_net_up(void) { return false; }
bool hal_tcp_listen(int p) { (void)p; return true; }
int hal_tcp_state(void) { return 0; }
int hal_tcp_read(uint8_t *o, int m) { (void)o; (void)m; return 0; }
bool hal_tcp_write(const uint8_t *d, int n) { (void)d; (void)n; return false; }
void hal_tcp_close(void) {}
const char *hal_ota_name(void) { return "hambird-unit-test.bin"; }
int hal_ota_max(void) { return sizeof image; }
bool hal_ota_same(int size, const uint8_t sha[32]) { (void)size; (void)sha; return false; }
bool hal_ota_begin(int size) { written = 0; return size <= (int)sizeof image; }
bool hal_ota_write(int offset, const uint8_t *data, int n) {
    if (offset != written || offset + n > (int)sizeof image) return false;
    memcpy(image + offset, data, (size_t)n);
    written += n;
    return true;
}
bool hal_ota_check(int size, const uint8_t sha[32]) {
    uint8_t have[32];
    hb_sha256 c;
    hb_sha256_init(&c);
    hb_sha256_update(&c, image, (size_t)size);
    hb_sha256_final(&c, have);
    return size == written && !memcmp(have, sha, 32);
}
void hal_ota_apply(int size) { (void)size; ota_applied_call = true; }
bool hal_ota_applied(void) { return ota_trial; }
void hal_ota_clear(void) { ota_trial = false; }

/* ---- helpers */
static int failed, checks;
#define CHECK(what) do { checks++; if (!(what)) { failed++; printf("FAILED line %d: %s\n", __LINE__, #what); } } while (0)

static void say(const char *json) { hb_unit_handle(json, (int)strlen(json)); }
static void run_ms(int ms) {
    int64_t end = micros + (int64_t)ms * 1000;
    while (micros < end) hb_unit_step();
}
static bool said(const char *part) {                       /* takes all that waits; true if one message has the part */
    char body[1700];
    bool found = false;
    while (hb_unit_said(body, sizeof body) >= 0) found |= strstr(body, part) != NULL;
    return found;
}
static void fresh(const char *config) {
    static const hb_conf conf = {.port = 8461, .id = "t1"};
    saved[0] = 0;
    memset(&fake_radio, 0, sizeof fake_radio);
    clock_set = true;
    swr = 1.2f;
    temp = 30;
    pa_changes = pa_on_outside_frame = 0;
    hb_unit_init(&conf);
    hb_unit_test_link(true);
    if (config) say(config);
}
#define ON "{\"t\":\"config\",\"enabled\":true,\"station_call\":\"DK5XYZ\",\"slot\":2,\"pa_level\":3000,\"broadcast_min\":0}"

static void test_vectors(void) {
    uint8_t f[HB_FRAME_MAX], sum[32];
    char hex[2 * HB_FRAME_MAX + 1], text[300];
    const char heard[3][HB_CALL_CHARS + 1] = {"DL1ABC", "DO7MNO", "DK5XYZ/P"};
    hb_sha256 c;
    hb_hex(f, hb_build_beacon(f, 1, 3, 29876543, 3), hex);
    CHECK(!strcmp(hex, V_BEACON));
    hb_hex(f, hb_build_call(f, 1, 3, "dl1abc", "DK5XYZ"), hex);
    CHECK(!strcmp(hex, V_CALL));
    hb_hex(f, hb_build_broadcast(f, 2, 15, heard, 3), hex);
    CHECK(!strcmp(hex, V_BROADCAST));
    CHECK(!hb_build_call(f, 1, 3, "DL1ABC", "NOT A CALL") && !hb_is_call("") && !hb_is_call("DL1ABCDEFG") && hb_is_call("dk5xyz/p"));
    for (size_t i = 0; i < sizeof V_AIR / sizeof V_AIR[0]; i++)
        CHECK(abs(hb_airtime_ms(V_AIR[i].n, V_AIR[i].sf, V_AIR[i].bw, 5, 8) - V_AIR[i].ms) <= 1);
    hb_sha256_init(&c);
    for (int i = 0; i < 40; i++) hb_sha256_update(&c, (const uint8_t *)"HamBird", 7);
    hb_sha256_final(&c, sum);
    hb_hex(sum, 32, hex);
    CHECK(!strcmp(hex, V_SHA));
    uint8_t key[32];
    for (int i = 0; i < 32; i++) key[i] = (uint8_t)i;
    hb_hmac_sha256(key, 32, (const uint8_t *)"u:nonce:1:{}", 12, sum);
    hb_hex(sum, 32, hex);
    CHECK(!strcmp(hex, V_HMAC));
    memset(text, 'k', 100);
    memset(text + 100, 'x', 200);
    static uint8_t xs[300];
    memset(xs, 'x', 300);
    hb_hmac_sha256((const uint8_t *)text, 100, xs, 300, sum);
    hb_hex(sum, 32, hex);
    CHECK(!strcmp(hex, V_HMAC_LONG));
}

static void test_envelope(void) {
    hb_seal s = {.nonce = "00112233445566778899aabbccddeeff"};
    char body[400], out[600];
    for (int i = 0; i < 32; i++) s.key[i] = (uint8_t)i;
    CHECK(hb_seal_read(&s, V_SEALED_1, (int)strlen(V_SEALED_1), body, sizeof body) > 0 && strstr(body, "\"target\":\"dl1abc\""));
    CHECK(hb_seal_read(&s, V_SEALED_1, (int)strlen(V_SEALED_1), body, sizeof body) < 0);       /* the same again */
    CHECK(hb_seal_read(&s, V_SEALED_2, (int)strlen(V_SEALED_2), body, sizeof body) > 0 && strstr(body, "quote \\\" and \\\\ backslash"));
    hb_seal other = s;
    other.seen = 0;
    other.key[0] ^= 1;
    CHECK(hb_seal_read(&other, V_SEALED_1, (int)strlen(V_SEALED_1), body, sizeof body) < 0);   /* another key */
    char bent[600];
    strcpy(bent, V_SEALED_1);
    *strstr(bent, "dl1abc") = 'x';
    other = s;
    other.seen = 0;
    CHECK(hb_seal_read(&other, bent, (int)strlen(bent), body, sizeof body) < 0);               /* changed on the way */
    CHECK(hb_seal_write(&s, "{\"t\":\"x\"}", out, sizeof out) > 0 && strstr(out, "{\"n\":1,\"body\":\"{\\\"t\\\":\\\"x\\\"}\",\"mac\":\""));
    /* the WebSocket framing: what is built is read back, a frame in two parts waits */
    uint8_t frame[400], caller[300] = {0x81, 126, 0, 200}, masked[] = {0x81, 0x85, 1, 2, 3, 4, 'h' ^ 1, 'e' ^ 2, 'l' ^ 3, 'l' ^ 4, 'o' ^ 1};
    uint8_t *payload, sum[20];
    char hex[41];
    int opcode, len;
    CHECK(hb_ws_frame(frame, sizeof frame, 1, (const uint8_t *)"hello", 5) == 7 && frame[0] == 0x81 && frame[1] == 5 && !memcmp(frame + 2, "hello", 5));
    CHECK(hb_ws_parse(caller, 100, &opcode, &payload, &len) == 0 && hb_ws_parse(caller, 204, &opcode, &payload, &len) == 204 && len == 200);
    CHECK(hb_ws_parse(masked, 8, &opcode, &payload, &len) == 0 && hb_ws_parse(masked, 11, &opcode, &payload, &len) == 11 && len == 5 &&
          !memcmp(payload, "hello", 5));                                                       /* what a caller sends is masked */
    caller[0] = 0x01;
    CHECK(hb_ws_parse(caller, 204, &opcode, &payload, &len) < 0);                              /* a fragment */
    hb_sha1((const uint8_t *)"abc", 3, sum);
    hb_hex(sum, 20, hex);
    CHECK(!strcmp(hex, "a9993e364706816aba3e25717850c26c9cd0d89d"));
    /* the handshake of RFC 6455, section 1.3 */
    const char *ask = "GET /chat HTTP/1.1\r\nHost: unit\r\nUpgrade: websocket\r\nsec-websocket-KEY: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n";
    char reply[200];
    CHECK(hb_ws_accept(ask, (int)strlen(ask), reply, sizeof reply) > 0 && strstr(reply, "Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=\r\n"));
    CHECK(hb_ws_accept("POST / HTTP/1.1\r\n\r\n", 19, reply, sizeof reply) < 0 && hb_ws_accept("GET / HTTP/1.1\r\n\r\n", 18, reply, sizeof reply) < 0);
    uint8_t raw[8];
    CHECK(hb_base64_decode("SGFtQmlyZA==", 12, raw, sizeof raw) == 7 && !memcmp(raw, "HamBird", 7) && hb_base64_decode("a!", 2, raw, 8) < 0);
}

static void test_settings(void) {
    hb_settings s;
    const char *good = "{\"frequency\":433500000,\"sf\":10,\"duty_limit\":2.5,\"enabled\":true,\"unknown\":[1,{\"a\":2}]}";
    hb_defaults(&s);
    CHECK(hb_settings_read(&s, (hb_span){good, (int)strlen(good)}) && s.frequency == 433500000 && s.sf == 10 && s.duty_limit == 2.5 && s.enabled);
    const char *call = "{\"station_call\":\"dk5xyz\",\"ident_min\":5}";
    CHECK(!s.station_call[0] && s.ident_min == 10 && hb_settings_read(&s, (hb_span){call, (int)strlen(call)}) && !strcmp(s.station_call, "DK5XYZ") && s.ident_min == 5);
    const char *bad[] = {"{\"sf\":13}", "{\"bw\":100000}", "{\"pa_level\":5000}", "{\"enabled\":1}", "{\"swr_limit\":1.0}", "{\"slot\":\"3\"}",
                         "{\"station_call\":\"DK5 XYZ\"}", "{\"station_call\":\"DK5XYZ/PORTABLE\"}", "{\"station_call\":7}", "{\"ident_min\":11}", "{\"ident_min\":0}"};
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++) {
        hb_settings before = s;
        CHECK(!hb_settings_read(&s, (hb_span){bad[i], (int)strlen(bad[i])}) && !memcmp(&before, &s, sizeof s));
    }
}

static void test_plan(void) {
    hb_settings s;
    hb_frame out[24];
    hb_call queue[3] = {{"DL1ABC", "DK5XYZ", 2}, {"DO7MNO", "DK5XYZ", 1}, {"DB2QRS", "DK5XYZ", 1}};
    const char heard[2][HB_CALL_CHARS + 1] = {"DL1ABC", "DO7MNO"};
    int n = 3;
    hb_defaults(&s);
    CHECK(hb_plan(&s, 100, queue, &n, heard, 2, 360000, true, out) == 0 && n == 3);                        /* no call sign: nothing is sent */
    strcpy(s.station_call, "DK5XYZ");
    CHECK(hb_plan(&s, 100, queue, &n, heard, 2, 360000, false, out) == 5 && out[0].kind == 'b' && out[0].data[6] == 3 && out[4].kind == 'r');
    CHECK(n == 1 && queue[0].left == 1 && !strcmp(queue[0].target, "DL1ABC"));
    CHECK(hb_plan(&s, 101, queue, &n, heard, 2, 360000, true, out) == 3 && n == 0 && out[0].data[6] == 1 && out[1].kind == 'c');      /* no broadcast this minute */
    CHECK(out[2].kind == 'i' && out[2].n == 8 && out[2].data[0] == 0x60 && !memcmp(out[2].data + 2, out[1].data + 8, 6));      /* the call sign goes last, packed like the source of a call */
    CHECK(hb_plan(&s, 102, queue, &n, heard, 2, 100, true, out) == 0);                                          /* the airtime is used up */
    hb_call one[1] = {{"DL1ABC", "DK5XYZ", 3}};
    n = 1;
    CHECK(hb_plan(&s, 103, one, &n, heard, 0, 200, true, out) == 1 && one[0].left == 3);                   /* room for the beacon only */
    int budget = 200;                                      /* the least airtime that allows a second frame: it is the call sign, not the call */
    while (budget < 1000 && hb_plan(&s, 104, one, &n, heard, 0, budget, true, out) < 2) budget += 10;
    CHECK(budget < 1000 && out[1].kind == 'i' && one[0].left == 3);
    s.beacon = false;
    CHECK(hb_plan(&s, 110, one, &n, heard, 2, 360000, false, out) == 0);
    float v;
    CHECK(!hb_swr(0.2f, 0.1f, &v) && hb_swr(25, 1, &v) && v > 1.49f && v < 1.51f && hb_swr(10, 12, &v) && v == 99);
}

static void test_slot(void) {
    char status[1700];
    fresh(ON);
    CHECK(!strcmp(hb_unit_state(), "starting") || !strcmp(hb_unit_state(), "ready"));
    say("{\"t\":\"call\",\"target\":\"dl1abc\",\"source\":\"DK5XYZ\",\"repeats\":1}");
    say("{\"t\":\"call\",\"target\":\"no call\",\"source\":\"DK5XYZ\"}");
    run_ms(61000);
    CHECK(fake_radio.frames == 3 && !strcmp(hb_unit_state(), "ready"));                                    /* beacon, call, and the call sign with the first beacon */
    CHECK(fake_radio.level == 0 && fake_radio.level_at_start == 3000 && pa_on_outside_frame == 0);         /* keyed for the frame only */
    hb_unit_status(status, sizeof status);
    CHECK(strstr(status, "\"counts\":{\"beacon\":1,\"call\":1,\"broadcast\":0,\"ident\":1}") && strstr(status, "\"queue\":[]") && strstr(status, "\"late_ms\":0"));
    CHECK(strstr(status, "\"fwd_w\":28.1") && strstr(status, "\"swr\":1.20"));
    CHECK(said("\"t\":\"frame\"") && strstr(saved, "\"slot\":2"));
    /* the first frame started on its slot: second 7.5 of a minute */
    char *at = strstr(status, "\"last_beacon\":");
    CHECK(at && atoll(at + 14) % 60000 >= 7500 && atoll(at + 14) % 60000 <= 7502);
    say("{\"t\":\"stop\"}");
    run_ms(61000);
    CHECK(fake_radio.frames == 3 && !strcmp(hb_unit_state(), "off"));
    say("{\"t\":\"config\",\"sf\":13}");                                                                    /* not taken: still stopped */
    CHECK(!strcmp(hb_unit_state(), "off"));
}

#define LONG "{\"t\":\"config\",\"enabled\":true,\"station_call\":\"DK5XYZ\",\"slot\":2,\"pa_level\":3000,\"broadcast_min\":0,\"lost_contact_s\":3600}"

static void test_ident(void) {
    char status[1700];
    fresh("{\"t\":\"config\",\"enabled\":true,\"slot\":2,\"pa_level\":3000,\"broadcast_min\":0,\"lost_contact_s\":3600}");
    run_ms(125000);                                        /* switched on without a call sign: a fault, nothing on air */
    CHECK(fake_radio.frames == 0 && !strcmp(hb_unit_fault(), "callsign") && !strcmp(hb_unit_state(), "fault"));
    say("{\"t\":\"config\",\"station_call\":\"dk5xyz\",\"ident_min\":3}");
    run_ms(61000);                                         /* the first beacon brings the call sign along */
    CHECK(fake_radio.frames == 2 && !*hb_unit_fault());
    run_ms(120000);                                        /* two minutes of beacons only */
    CHECK(fake_radio.frames == 4);
    run_ms(60000);                                         /* the third minute after it: the call sign again */
    CHECK(fake_radio.frames == 6);
    hb_unit_status(status, sizeof status);
    char *at = strstr(status, "\"last_ident\":"), *beacon = strstr(status, "\"last_beacon\":");
    CHECK(strstr(status, "\"ident\":2}") && at && beacon && atoll(at + 13) > atoll(beacon + 14) && atoll(at + 13) - atoll(beacon + 14) < 1000);
    CHECK(said("\"kind\":\"ident\""));
}

static void test_guards(void) {
    fresh(LONG);                                           /* the test does not play the server's part all the time */
    swr = 3.5f;
    run_ms(61000);                                         /* the beacon at full level: too high; the call sign behind it at half: still too high, off */
    CHECK(fake_radio.frames == 2 && fake_radio.level_at_start == 1500 && !strcmp(hb_unit_fault(), "swr"));
    run_ms(120000);
    CHECK(fake_radio.frames == 2 && !strcmp(hb_unit_state(), "fault"));
    swr = 1.2f;
    say(LONG);                                             /* the server sends its settings again */
    run_ms(61000);
    CHECK(fake_radio.frames == 3 && fake_radio.level_at_start == 3000 && !*hb_unit_fault());
    temp = 75;
    run_ms(61000);
    CHECK(fake_radio.frames == 3 && !strcmp(hb_unit_fault(), "temperature"));
    temp = 65;                                             /* not yet 10 degrees below the limit */
    run_ms(61000);
    CHECK(fake_radio.frames == 3);
    temp = 55;
    run_ms(61000);
    CHECK(fake_radio.frames == 4 && !*hb_unit_fault());
    clock_set = false;
    run_ms(61000);
    CHECK(fake_radio.frames == 4 && !strcmp(hb_unit_fault(), "clock"));
    clock_set = true;
    say("{\"t\":\"config\",\"lost_contact_s\":300}");
    run_ms(10000);
    CHECK(!strcmp(hb_unit_fault(), "contact"));            /* nothing came from the server for more than five minutes */
    CHECK(!strcmp(hb_unit_fault(), "contact"));
    int before = fake_radio.frames;
    run_ms(120000);
    CHECK(fake_radio.frames == before && pa_on_outside_frame == 0);
    fresh(ON);
    fake_radio.dead = true;                                /* no chip answers */
    run_ms(20000);
    CHECK(!strcmp(hb_unit_fault(), "radio") && fake_radio.frames == 0 && fake_radio.level == 0);
}

static void offer(const uint8_t *data, int size, bool bend) {
    static const char b64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    static char msg[2200], piece[1500], body[1700];
    uint8_t sum[32];
    char hex[65];
    hb_sha256 c;
    hb_sha256_init(&c);
    hb_sha256_update(&c, data, (size_t)size);
    hb_sha256_final(&c, sum);
    if (bend) sum[0] ^= 1;
    hb_hex(sum, 32, hex);
    snprintf(msg, sizeof msg, "{\"t\":\"ota\",\"version\":\"9.9\",\"files\":[{\"path\":\"hambird/unit.py\",\"size\":5,\"sha256\":\"%s\"},"
             "{\"path\":\"bin/hambird-unit-test.bin\",\"size\":%d,\"sha256\":\"%s\"}]}", hex, size, hex);
    say(msg);
    for (int turn = 0; turn < 4000 && !ota_applied_call && strcmp(hb_unit_state(), "updating") == 0; turn++) {
        run_ms(100);
        while (hb_unit_said(body, sizeof body) >= 0) {
            char *at = strstr(body, "\"offset\":");
            if (!strstr(body, "\"ota_get\"") || !at) continue;
            int offset = atoi(at + 9), n = size - offset > 1024 ? 1024 : size - offset, o = 0;
            for (int i = 0; i < n; i += 3) {
                uint32_t v = (uint32_t)data[offset + i] << 16 | (i + 1 < n ? (uint32_t)data[offset + i + 1] << 8 : 0) | (i + 2 < n ? data[offset + i + 2] : 0);
                piece[o++] = b64[v >> 18];
                piece[o++] = b64[(v >> 12) & 63];
                piece[o++] = i + 1 < n ? b64[(v >> 6) & 63] : '=';
                piece[o++] = i + 2 < n ? b64[v & 63] : '=';
            }
            piece[o] = 0;
            snprintf(msg, sizeof msg, "{\"t\":\"ota_data\",\"path\":\"bin/hambird-unit-test.bin\",\"offset\":%d,\"data\":\"%s\"}", offset, piece);
            say(msg);
        }
    }
}

static void test_update(void) {
    static uint8_t data[5000];
    for (int i = 0; i < (int)sizeof data; i++) data[i] = (uint8_t)(i * 7 + i / 256);
    fresh(ON);
    ota_applied_call = false;
    say("{\"t\":\"ota\",\"version\":\"9\",\"files\":[{\"path\":\"bin/another-board.bin\",\"size\":5,\"sha256\":\"00\"}]}");
    CHECK(strcmp(hb_unit_state(), "updating") && said("no firmware for this board"));
    offer(data, sizeof data, true);                        /* the checksum does not fit: nothing is changed */
    CHECK(!ota_applied_call && strcmp(hb_unit_state(), "updating"));
    int frames = fake_radio.frames;
    offer(data, sizeof data, false);
    CHECK(ota_applied_call && written == (int)sizeof data && !memcmp(image, data, sizeof data));
    CHECK(fake_radio.frames == frames);                    /* nothing is sent while a firmware is fetched */
    static uint8_t big[9000];
    ota_applied_call = false;
    fresh(ON);
    offer(big, sizeof big, false);                         /* larger than the room for it */
    CHECK(!ota_applied_call && strcmp(hb_unit_state(), "updating"));
    ota_trial = true;                                      /* a start after an update, and no answer from the server */
    fresh(ON);
    restarts = 0;
    run_ms(170000);
    CHECK(restarts == 0);
    run_ms(15000);
    CHECK(restarts > 0);
    ota_trial = true;                                      /* a start after an update: the server's first answer confirms it */
    fresh(ON);
    say("{\"t\":\"ack\"}");
    CHECK(!ota_trial && said("\"state\":\"done\""));
}

static void test_setup(void) {
    static char resp[HB_SETUP_RESPONSE];
    hb_setup got;
    int n = 0;
    char pass[11], other[11];
    const char *get = "GET / HTTP/1.1\r\nHost: 192.168.4.1\r\n\r\n";
    CHECK(hb_setup_complete(get, (int)strlen(get)) == (int)strlen(get) && hb_setup_complete(get, 10) == 0);
    CHECK(!hb_setup_answer(get, (int)strlen(get), "HamBird-Unit-A1B2", "192.168.4.1", false, &got, resp, sizeof resp, &n) && n > 500);
    CHECK(strstr(resp, "HamBird-Unit-A1B2") && strstr(resp, "name=\"k\"") && strstr(resp, "Content-Length: "));
    CHECK(atoi(strstr(resp, "Content-Length: ") + 16) == n - (int)(strstr(resp, "\r\n\r\n") + 4 - resp));

#define KEY "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff"
    char post[600];
#define POST(body) snprintf(post, sizeof post, "POST /save HTTP/1.1\r\nContent-Type: application/x-www-form-urlencoded\r\ncontent-length: %d\r\n\r\n%s", (int)strlen(body), body)
    POST("s=Mein+Netz%20%26+mehr&p=geheim%2B123&k=" KEY);
    CHECK(hb_setup_complete(post, (int)strlen(post)) == (int)strlen(post) && hb_setup_complete(post, (int)strlen(post) - 1) == 0);
    CHECK(hb_setup_answer(post, (int)strlen(post), "u", "192.168.4.1", false, &got, resp, sizeof resp, &n));
    CHECK(!strcmp(got.ssid, "Mein Netz & mehr") && !strcmp(got.password, "geheim+123") && !strcmp(got.key, KEY));
    CHECK(strstr(resp, "Mein Netz &amp; mehr") && !strstr(resp, "geheim") && !strstr(resp, KEY));        /* nothing secret comes back */

    POST("s=Netz&p=kurz&k=" KEY);                          /* a password too short */
    CHECK(!hb_setup_answer(post, (int)strlen(post), "u", "192.168.4.1", false, &got, resp, sizeof resp, &n) && strstr(resp, "class=\"e\"") && strstr(resp, "value=\"Netz\""));
    POST("s=Netz&p=&k=123");                               /* not a key */
    CHECK(!hb_setup_answer(post, (int)strlen(post), "u", "192.168.4.1", false, &got, resp, sizeof resp, &n) && strstr(resp, "class=\"e\""));
    POST("s=Netz&p=&k=");                                  /* no key: only if the unit has one */
    CHECK(!hb_setup_answer(post, (int)strlen(post), "u", "192.168.4.1", false, &got, resp, sizeof resp, &n));
    CHECK(hb_setup_answer(post, (int)strlen(post), "u", "192.168.4.1", true, &got, resp, sizeof resp, &n) && !got.key[0] && !got.password[0]);
    POST("s=&p=&k=" KEY);                                  /* no name */
    CHECK(!hb_setup_answer(post, (int)strlen(post), "u", "192.168.4.1", true, &got, resp, sizeof resp, &n));
    POST("s=%3Cscript%3E%22&p=12345678&k=" KEY);           /* what is typed cannot become part of the page */
    CHECK(hb_setup_answer(post, (int)strlen(post), "u", "192.168.4.1", true, &got, resp, sizeof resp, &n) && !strstr(resp, "<script>") && strstr(resp, "&lt;script&gt;&quot;"));

    /* a phone's own test page, asked of this unit: it is sent to the set-up page, which then opens by itself */
    const char *probe = "GET /hotspot-detect.html HTTP/1.0\r\nHost: captive.apple.com\r\nUser-Agent: CaptiveNetworkSupport\r\n\r\n";
    CHECK(!hb_setup_answer(probe, (int)strlen(probe), "u", "192.168.4.1", false, &got, resp, sizeof resp, &n));
    CHECK(!strncmp(resp, "HTTP/1.1 302 ", 13) && strstr(resp, "Location: http://192.168.4.1/\r\n") && n == (int)strlen(resp));
    POST("s=Netz&p=12345678&k=" KEY);                      /* a form sent to another host is not taken */
    char *h = strstr(post, "Content-Type");
    char moved[700];
    snprintf(moved, sizeof moved, "%.*sHost: example.org\r\n%s", (int)(h - post), post, h);
    CHECK(!hb_setup_answer(moved, (int)strlen(moved), "u", "192.168.4.1", false, &got, resp, sizeof resp, &n) && !strncmp(resp, "HTTP/1.1 302 ", 13));

    /* every name's address is the unit */
    static const uint8_t ask[] = {0x12, 0x34, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 7, 'c', 'a', 'p', 't', 'i', 'v', 'e', 5, 'a', 'p', 'p', 'l', 'e', 3, 'c', 'o', 'm', 0, 0, 1, 0, 1};
    static const uint8_t ip[4] = {192, 168, 4, 1};
    uint8_t dns[100], six[sizeof ask];
    int len = hb_setup_dns(ask, sizeof ask, ip, dns, sizeof dns);
    CHECK(len == (int)sizeof ask + 16 && dns[0] == 0x12 && dns[1] == 0x34 && (dns[2] & 0x80) && !(dns[3] & 15) && dns[7] == 1);
    CHECK(!memcmp(dns + 12, ask + 12, sizeof ask - 12) && !memcmp(dns + len - 4, ip, 4) && dns[sizeof ask] == 0xC0 && dns[sizeof ask + 1] == 12);
    memcpy(six, ask, sizeof ask);
    six[sizeof ask - 3] = 28;                              /* an IPv6 address: there is none */
    CHECK(hb_setup_dns(six, sizeof six, ip, dns, sizeof dns) == (int)sizeof six && dns[7] == 0);
    CHECK(!hb_setup_dns(ask, 10, ip, dns, sizeof dns) && !hb_setup_dns(ask, sizeof ask, ip, dns, 20) && !hb_setup_dns(ask, sizeof ask - 6, ip, dns, sizeof dns));

    static char big[HB_SETUP_REQUEST + 10];
    memset(big, 'a', sizeof big - 1);
    CHECK(hb_setup_complete(big, HB_SETUP_REQUEST) == -1);
    CHECK(hb_setup_complete("POST / HTTP/1.1\r\nContent-Length: 99999\r\n\r\n", 43) == -1);

    hb_setup_password((const uint8_t *)"\x01\x02\x03\x04\x05\x06\x07\x08", 8, pass);
    hb_setup_password((const uint8_t *)"\x01\x02\x03\x04\x05\x06\x07\x09", 8, other);
    CHECK(strlen(pass) == 10 && strcmp(pass, other) && !strpbrk(pass, "il01o"));
}

int main(void) {
    test_vectors();
    test_envelope();
    test_settings();
    test_plan();
    test_slot();
    test_ident();
    test_guards();
    test_update();
    test_setup();
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
