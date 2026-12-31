/* HamBird transmitter unit in C: what the portable core and a port share.
 *
 * The core (this folder) keeps the minute, builds and sends the frames, watches SWR, temperature and airtime,
 * and talks to the HamBird server (docs/transmitter-api.md). It touches hardware only through the hal_
 * functions below, which a port implements: pico/ for the Raspberry Pi Pico 2 W, host/ for a desk.
 * Times are milliseconds: since 1970 where they name a moment, else since the start. */
#ifndef HB_H
#define HB_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define HB_VERSION "0.9.0"
#define HB_VERSION_MARK "HBUNIT-VERSION=" HB_VERSION      /* found in the binary by the server */

/* ---- sha256.c */
typedef struct { uint32_t h[8]; uint64_t bits; uint8_t buf[64]; int fill; } hb_sha256;
void hb_sha256_init(hb_sha256 *c);
void hb_sha256_update(hb_sha256 *c, const uint8_t *data, size_t n);
void hb_sha256_final(hb_sha256 *c, uint8_t out[32]);
void hb_hmac_sha256(const uint8_t *key, size_t key_n, const uint8_t *data, size_t n, uint8_t out[32]);
void hb_sha1(const uint8_t *data, size_t n, uint8_t out[20]);
void hb_hex(const uint8_t *data, int n, char *out);                       /* out: 2n + 1 bytes */
int hb_unhex(const char *text, int n, uint8_t *out);                      /* bytes written, -1 if not hex */
int hb_base64_decode(const char *text, int n, uint8_t *out, int max);     /* bytes written, -1 if not base64 */

/* ---- json.c: reading without allocating. A span is a piece of the text read. */
typedef struct { const char *p; int n; } hb_span;
bool hb_js_get(hb_span object, const char *key, hb_span *value);
bool hb_js_num(hb_span value, double *out);
bool hb_js_int(hb_span value, long long *out);
bool hb_js_bool(hb_span value, bool *out);
int hb_js_str(hb_span value, char *out, int max);                         /* length, -1 if not a string or too long */
bool hb_js_next(hb_span *array, hb_span *item);                           /* array: the cursor, starts as the array's span */
int hb_js_escape(const char *text, char *out, int max);                   /* text as the inside of a JSON string; -1: no room */

/* ---- protocol.c: the frames of the air protocol */
#define HB_CALL_CHARS 9
#define HB_LIST_MAX 16
#define HB_SLOT_MS 3750
#define HB_FRAME_MAX (3 + 6 * HB_LIST_MAX)
bool hb_is_call(const char *text);
int hb_build_beacon(uint8_t *out, int sender, int slot, uint32_t minute, int announce);
int hb_build_call(uint8_t *out, int sender, int slot, const char *target, const char *source);       /* 0: not call signs */
int hb_build_broadcast(uint8_t *out, int sender, int slot, const char calls[][HB_CALL_CHARS + 1], int n);
int hb_build_ident(uint8_t *out, int sender, int slot, const char *call);                              /* the station's own call sign; 0: not one */
int hb_airtime_ms(int bytes, int sf, int bw, int cr, int preamble);

/* ---- link.c: the sealed envelope and the WebSocket framing */
typedef struct { uint8_t key[32]; char nonce[136]; long long sent, seen; } hb_seal;
int hb_seal_write(hb_seal *s, const char *body, char *out, int max);      /* length, -1: no room */
int hb_seal_read(hb_seal *s, const char *text, int n, char *body, int max);    /* length of body, -1: not accepted */
/* The unit is the side that is called. Answers the request in `request` (n bytes, up to the empty line):
 * the reply to send, or -1 if it is not a WebSocket request. */
int hb_ws_accept(const char *request, int n, char *out, int max);
int hb_ws_frame(uint8_t *out, int max, int opcode, const uint8_t *data, int n);
/* Looks at the bytes received so far. Returns the bytes this frame takes (0: not complete yet, -1: not accepted)
 * and where its payload is; the payload is unmasked in place. */
int hb_ws_parse(uint8_t *buf, int n, int *opcode, uint8_t **payload, int *len);

/* ---- sx126x.c: the radio chip, through hal_spi */
bool hb_radio_begin(long frequency, int sf, int bw, int cr, int preamble, int net_id, int power);
void hb_radio_transmit(const uint8_t *data, int n, int timeout_ms);
int hb_radio_irq(void);
void hb_radio_standby(void);
#define HB_IRQ_TX_DONE 0x001
#define HB_IRQ_TIMEOUT 0x200

/* ---- unit.c */
typedef struct {
    bool enabled, beacon;
    long frequency;
    int sf, bw, cr, preamble, net_id, sender, slot, call_repeats, broadcast_min, drive_dbm, pa_level, temp_limit, lost_contact_s;
    double duty_limit, swr_limit;
    char station_call[HB_CALL_CHARS + 1];      /* whose transmitter this is; without it nothing is sent */
    int ident_min;                             /* the call sign goes out at least this often, 1 to 10 minutes */
} hb_settings;
typedef struct { int port; uint8_t key[32]; const char *id; } hb_conf;      /* port: where the unit waits for the server */
typedef struct { char target[HB_CALL_CHARS + 1], source[HB_CALL_CHARS + 1]; int left; } hb_call;
typedef struct { char kind; uint8_t data[HB_FRAME_MAX]; int n; } hb_frame;      /* kind: 'b', 'c', 'r' (broadcast) or 'i' (ident) */

void hb_defaults(hb_settings *s);
bool hb_settings_read(hb_settings *s, hb_span config);                    /* false: a value out of range, s untouched */
int hb_plan(const hb_settings *s, uint32_t minute, hb_call *queue, int *queue_n, const char heard[][HB_CALL_CHARS + 1], int heard_n,
            long budget_ms, bool ident, hb_frame *out);                   /* frames of one minute, at most 3 + queue */
bool hb_swr(float fwd_w, float rev_w, float *swr);                        /* false: too little power to tell */
void hb_unit_init(const hb_conf *conf);
void hb_unit_step(void);                                                  /* call for ever */
/* for the tests */
void hb_unit_handle(const char *body, int n);
bool hb_unit_guard(void);
const char *hb_unit_state(void);
const char *hb_unit_fault(void);
int hb_unit_status(char *out, int max);
void hb_unit_test_link(bool linked);
int hb_unit_said(char *out, int max);                                     /* takes the oldest message waiting; -1: none */

/* ---- what a port provides */
enum { HB_LED_ERROR, HB_LED_SYNC, HB_LED_TX, HB_LED_BEACON };
int64_t hal_mono_ms(void);
int64_t hal_now_ms(void);                                                 /* since 1970; -1: the clock is not set */
void hal_sleep_ms(int ms);
void hal_feed(void);                                                      /* the watchdog */
void hal_led(int led, bool on);
void hal_random(uint8_t *out, int n);
const char *hal_board(void);
const char *hal_reset_cause(void);
void hal_restart(void);
/* the radio chip's bus: sends n bytes, fills in what came back (waits for BUSY, drives NSS) */
bool hal_spi(const uint8_t *tx, uint8_t *rx, int n);
void hal_radio_reset(void);
void hal_radio_switch(bool tx, bool rx);                                  /* TXEN, RXEN */
/* the power amplifier and what is measured */
void hal_pa(int level);                                                   /* 0: off and held at ground */
bool hal_power(float *fwd_w, float *rev_w);
bool hal_temperature(float *celsius);
int hal_wifi_dbm(void);                                                   /* 0: not known */
/* settings kept over a restart: one text */
int hal_settings_load(char *out, int max);
void hal_settings_save(const char *text);
/* the network: Wi-Fi, time, and the one TCP connection the server makes to the unit */
void hal_net_poll(void);
bool hal_net_up(void);
bool hal_tcp_listen(int port);                                            /* one caller at a time; a second one is turned away */
int hal_tcp_state(void);                                                  /* 0 nobody, 2 a caller is connected */
int hal_tcp_read(uint8_t *out, int max);
bool hal_tcp_write(const uint8_t *data, int n);
void hal_tcp_close(void);                                                 /* ends the call; the unit goes on waiting */
/* a new firmware: fetched into a place of its own, checked there, then put in place of the running one */
const char *hal_ota_name(void);                                           /* the file this board takes, e.g. hambird-unit-pico2_w.bin */
int hal_ota_max(void);
bool hal_ota_same(int size, const uint8_t sha[32]);                       /* the running firmware is this one */
bool hal_ota_begin(int size);
bool hal_ota_write(int offset, const uint8_t *data, int n);
bool hal_ota_check(int size, const uint8_t sha[32]);
void hal_ota_apply(int size);                                             /* does not return */
bool hal_ota_applied(void);                                               /* this start follows an update */
void hal_ota_clear(void);
/* ---- the page for the first settings, shown in the unit's own hotspot (setup.c) */
#define HB_SETUP_REQUEST 2048          /* a request is shorter than this */
#define HB_SETUP_PAGE 5000
#define HB_SETUP_RESPONSE (HB_SETUP_PAGE + 200)
typedef struct { char ssid[33], password[64], key[65]; } hb_setup;
int hb_setup_complete(const char *req, int n);
bool hb_setup_answer(const char *req, int n, const char *name, const char *home, bool key_set, hb_setup *out, char *resp, int max, int *resp_len);
int hb_setup_dns(const uint8_t *query, int n, const uint8_t ip[4], uint8_t *out, int max);    /* every name is this unit */
void hb_setup_password(const uint8_t *serial, int n, char out[11]);

#endif
