/* The transmitter unit: keeps the minute, sends beacon, calls and broadcast in its time slot, watches SWR,
 * temperature and airtime, and talks to the HamBird server (docs/transmitter-api.md). Mirrors
 * transmitter/hambird/unit.py. No threads: hb_unit_step() is called for ever and does what is due. It stays
 * in a slot from 400 ms before it until its last frame is out. The server calls the unit, not the other way. */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "hb.h"

#define GAP_MS 30                 /* pause between two frames of a slot */
#define LEAD_MS 400               /* this long before the slot the frames are built */
#define SETTLE_MS 10              /* the gate voltage settles before the frame */
#define STATUS_MS 10000
#define SILENT_MS 45000           /* nothing from the server for this long: connect anew */
#define PROOF_MS 10000            /* a caller that has not shown the key by then is turned away */
#define SWR_MIN_W 0.5f            /* below this forward power the bridge says nothing about the antenna */
#define QUEUE_MAX 20
#define OUT_MAX 8
#define OUT_LEN 1600
#define RX_MAX 4096
#define OTA_WAIT_MS 20000         /* for one piece of the firmware */
#define TRIAL_MS 180000           /* a firmware on trial that the server has not answered by then starts anew */
#define ANNOUNCE_CALL 1
#define ANNOUNCE_BROADCAST 2

enum { L_WAITING, L_HANDSHAKE, L_CHALLENGE, L_OPEN };      /* the unit is called: it waits for the server */
enum { O_NONE, O_WAIT, O_ASK, O_PIECE, O_RESTART };

static struct {
    hb_conf conf;
    hb_settings s;
    bool stopped;                 /* the server said stop: off until its next config */
    hb_call queue[QUEUE_MAX];
    int queue_n;
    char heard[HB_LIST_MAX][HB_CALL_CHARS + 1];
    int heard_n;
    struct { uint32_t minute; int ms; } hour[60];      /* airtime by minute */
    int counts[4];
    const char *fault;
    bool radio_ok, radio_dirty, linked, reduced, hot, status_due;
    bool have_late, have_power, have_swr;
    int late_ms;
    float fwd, rev, swr;
    int64_t last_contact, started, next, last_beacon, last_ident, pause_until, flash_until, watch_at;
    bool blink;
    /* the link */
    int link, rx_n;
    bool proven, listening;       /* the caller has sent something sealed with our key */
    int64_t link_since, link_heard, status_at;
    hb_seal seal;
    uint8_t rx[RX_MAX];
    char out[OUT_MAX][OUT_LEN];
    int out_n;
    /* a firmware being fetched */
    int ota, ota_size, ota_offset;
    int64_t ota_at;
    char ota_version[28], ota_path[48];
    uint8_t ota_sha[32];
} u;

static const char *KIND[] = {"beacon", "call", "broadcast", "ident"};

/* ---- settings */
void hb_defaults(hb_settings *s) {
    *s = (hb_settings){.enabled = false, .beacon = true, .frequency = 434900000, .sf = 9, .bw = 125000, .cr = 5, .preamble = 8,
                       .net_id = 0x2B, .sender = 1, .slot = 0, .call_repeats = 3, .broadcast_min = 10, .drive_dbm = 17, .pa_level = 0,
                       .temp_limit = 70, .lost_contact_s = 300, .duty_limit = 10, .swr_limit = 2.5, .ident_min = 10};
}

static bool take(hb_span o, const char *key, double low, double high, bool whole, double *v) {
    hb_span x;
    double d;
    if (!hb_js_get(o, key, &x)) return true;              /* missing: the value stays */
    if (!hb_js_num(x, &d) || !(d >= low && d <= high)) return false;
    *v = whole ? (double)(long long)d : d;
    return true;
}

bool hb_settings_read(hb_settings *s, hb_span o) {
    static const long widths[] = {7800, 10400, 15600, 20800, 31250, 41700, 62500, 125000, 250000, 500000};
    hb_settings n = *s;
    hb_span x;
    bool width = false;
    double f = n.frequency, bw = n.bw;
    if (hb_js_get(o, "enabled", &x) && !hb_js_bool(x, &n.enabled)) return false;
    if (hb_js_get(o, "beacon", &x) && !hb_js_bool(x, &n.beacon)) return false;
#define INT(field, low, high) { double d = n.field; if (!take(o, #field, low, high, true, &d)) return false; n.field = (int)d; }
    if (!take(o, "frequency", 150000000, 960000000, true, &f) || !take(o, "bw", 0, 500000, true, &bw)) return false;
    INT(sf, 5, 12) INT(cr, 5, 8) INT(preamble, 6, 64) INT(net_id, 0, 255) INT(sender, 0, 15) INT(slot, 0, 15) INT(call_repeats, 1, 10)
    INT(broadcast_min, 0, 1440) INT(drive_dbm, -9, 22) INT(pa_level, 0, 4095) INT(temp_limit, 30, 100) INT(lost_contact_s, 60, 3600) INT(ident_min, 1, 10)
#undef INT
    if (hb_js_get(o, "station_call", &x)) {                /* empty, or a call sign */
        char call[HB_CALL_CHARS + 1];
        int len = hb_js_str(x, call, sizeof call);
        if (len < 0 || (len && !hb_is_call(call))) return false;
        for (int i = 0; i <= len; i++) n.station_call[i] = call[i] >= 'a' && call[i] <= 'z' ? (char)(call[i] - 32) : call[i];
    }
    if (!take(o, "duty_limit", 0.1, 100, false, &n.duty_limit) || !take(o, "swr_limit", 1.2, 10, false, &n.swr_limit)) return false;
    n.frequency = (long)f;
    n.bw = (int)bw;
    for (size_t i = 0; i < sizeof widths / sizeof widths[0]; i++) width |= widths[i] == n.bw;
    if (!width) return false;
    *s = n;
    return true;
}

static int settings_json(const hb_settings *s, char *out, int max) {
    return snprintf(out, (size_t)max, "{\"enabled\":%s,\"beacon\":%s,\"frequency\":%ld,\"sf\":%d,\"bw\":%d,\"cr\":%d,\"preamble\":%d,\"net_id\":%d,"
                    "\"sender\":%d,\"slot\":%d,\"call_repeats\":%d,\"broadcast_min\":%d,\"duty_limit\":%.2f,\"drive_dbm\":%d,\"pa_level\":%d,"
                    "\"swr_limit\":%.2f,\"temp_limit\":%d,\"lost_contact_s\":%d,\"station_call\":\"%s\",\"ident_min\":%d}", s->enabled ? "true" : "false", s->beacon ? "true" : "false",
                    s->frequency, s->sf, s->bw, s->cr, s->preamble, s->net_id, s->sender, s->slot, s->call_repeats, s->broadcast_min,
                    s->duty_limit, s->drive_dbm, s->pa_level, s->swr_limit, s->temp_limit, s->lost_contact_s, s->station_call, s->ident_min);
}

/* ---- the frames of one minute */
static int air(const hb_settings *s, int n) { return hb_airtime_ms(n, s->sf, s->bw, s->cr, s->preamble); }

/* In the order sent: the beacon, the calls that wait, the broadcast when it is due, and last the station's own
 * call sign when `ident` says it is due. Its room is set aside first, so calls cannot crowd it out; it goes last,
 * so a receiver waiting for its call is not kept awake by it. The queue is counted down here; budget_ms is the
 * airtime the limit still allows. Everything has to fit into the slot; what does not waits for the next minute.
 * Without the beacon nothing is sent, and nothing without the station's call sign. */
int hb_plan(const hb_settings *s, uint32_t minute, hb_call *queue, int *queue_n, const char heard[][HB_CALL_CHARS + 1], int heard_n,
            long budget_ms, bool ident, hb_frame *out) {
    long room = (HB_SLOT_MS - 250 < budget_ms ? HB_SLOT_MS - 250 : budget_ms) - air(s, 7);
    int n = 1, announce = 0, kept = 0;
    hb_frame id = {.kind = 'i'};
    if (!s->beacon || !s->station_call[0] || room < 0) return 0;
    id.n = ident ? hb_build_ident(id.data, s->sender, s->slot, s->station_call) : 0;
    if (id.n && air(s, id.n) + GAP_MS + SETTLE_MS <= room) room -= air(s, id.n) + GAP_MS + SETTLE_MS;
    else id.n = 0;
    for (int i = 0; i < *queue_n; i++) {
        hb_frame *f = &out[n];
        f->n = hb_build_call(f->data, s->sender, s->slot, queue[i].target, queue[i].source);
        int cost = air(s, f->n) + GAP_MS + SETTLE_MS;
        if (f->n && queue[i].left > 0 && cost <= room) {
            room -= cost;
            queue[i].left--;
            f->kind = 'c';
            n++;
            announce |= ANNOUNCE_CALL;
        }
        if (f->n && queue[i].left > 0) queue[kept++] = queue[i];
    }
    *queue_n = kept;
    if (s->broadcast_min && heard_n && minute % (uint32_t)s->broadcast_min == 0) {
        hb_frame *f = &out[n];
        f->n = hb_build_broadcast(f->data, s->sender, s->slot, heard, heard_n);
        if (air(s, f->n) + GAP_MS + SETTLE_MS <= room) {
            f->kind = 'r';
            n++;
            announce |= ANNOUNCE_BROADCAST;
        }
    }
    if (id.n) out[n++] = id;
    out[0].kind = 'b';
    out[0].n = hb_build_beacon(out[0].data, s->sender, s->slot, minute, announce);
    return n;
}

bool hb_swr(float fwd_w, float rev_w, float *swr) {
    if (fwd_w < SWR_MIN_W) return false;
    if (rev_w >= fwd_w) {
        *swr = 99;
        return true;
    }
    float r = sqrtf(rev_w / fwd_w);
    *swr = (1 + r) / (1 - r);
    if (*swr > 99) *swr = 99;
    return true;
}

/* ---- what the unit says */
static void say(const char *body) {
    if (!u.linked || strlen(body) >= OUT_LEN) return;
    if (u.out_n == OUT_MAX) {                              /* the oldest gives way */
        memmove(u.out[0], u.out[1], (OUT_MAX - 1) * OUT_LEN);
        u.out_n--;
    }
    strcpy(u.out[u.out_n++], body);
}

static void say_ota(const char *state, const char *detail) {
    char body[160], safe[80];
    hb_js_escape(detail, safe, sizeof safe);
    snprintf(body, sizeof body, "{\"t\":\"ota\",\"state\":\"%s\",\"detail\":\"%s\"}", state, safe);
    say(body);
}

int hb_unit_said(char *out, int max) {
    if (!u.out_n) return -1;
    int n = snprintf(out, (size_t)max, "%s", u.out[0]);
    memmove(u.out[0], u.out[1], (OUT_MAX - 1) * OUT_LEN);
    u.out_n--;
    return n;
}

/* Switched on without a call sign is a fault of its own: it ends as soon as one is set. */
const char *hb_unit_fault(void) { return *u.fault ? u.fault : u.s.enabled && !u.s.station_call[0] ? "callsign" : ""; }

const char *hb_unit_state(void) {
    if (u.ota) return "updating";
    if (*hb_unit_fault()) return "fault";
    if (!u.s.enabled || u.stopped) return "off";
    return u.radio_ok && hal_now_ms() >= 0 ? "ready" : "starting";
}

static int level(void) { return u.reduced ? u.s.pa_level / 2 : u.s.pa_level; }

static int airtime_hour(int64_t now) {
    uint32_t minute = (uint32_t)(now / 60000);
    int sum = 0;
    for (int i = 0; i < 60; i++)
        if (minute - u.hour[i].minute < 60) sum += u.hour[i].ms;
    return sum;
}

static void airtime_add(int64_t at, int ms) {
    uint32_t minute = (uint32_t)(at / 60000);
    if (u.hour[minute % 60].minute != minute) u.hour[minute % 60].minute = minute, u.hour[minute % 60].ms = 0;
    u.hour[minute % 60].ms += ms;
}

static int opt(char *out, int max, bool have, const char *format, double v) {
    return have ? snprintf(out, (size_t)max, format, v) : snprintf(out, (size_t)max, "null");
}

int hb_unit_status(char *out, int max) {
    char late[16], fwd[16], rev[16], swr[16], temp[16], wifi[16];
    int64_t now = hal_now_ms();
    float t = 0;
    bool have_t = hal_temperature(&t);
    int dbm = hal_wifi_dbm();
    opt(late, sizeof late, u.have_late, "%.0f", u.late_ms);
    opt(fwd, sizeof fwd, u.have_power, "%.2f", u.fwd);
    opt(rev, sizeof rev, u.have_power, "%.2f", u.rev);
    opt(swr, sizeof swr, u.have_swr, "%.2f", u.swr);
    opt(temp, sizeof temp, have_t, "%.1f", t);
    opt(wifi, sizeof wifi, dbm != 0, "%.0f", dbm);
    int n = snprintf(out, (size_t)max, "{\"t\":\"status\",\"state\":\"%s\",\"fault\":\"%s\",\"clock_synced\":%s,\"next\":%lld,\"last_beacon\":%lld,\"last_ident\":%lld,"
                     "\"late_ms\":%s,\"fwd_w\":%s,\"rev_w\":%s,\"swr\":%s,\"temp_c\":%s,\"pa_level\":%d,\"counts\":{\"beacon\":%d,\"call\":%d,"
                     "\"broadcast\":%d,\"ident\":%d},\"airtime_hour\":%d,\"wifi_dbm\":%s,\"uptime\":%lld,\"queue\":[",
                     hb_unit_state(), hb_unit_fault(), now >= 0 ? "true" : "false", (long long)u.next, (long long)u.last_beacon,
                     (long long)u.last_ident, late, fwd, rev, swr,
                     temp, level(), u.counts[0], u.counts[1], u.counts[2], u.counts[3], now >= 0 ? airtime_hour(now) : 0, wifi,
                     (long long)((hal_mono_ms() - u.started) / 1000));
    for (int i = 0; i < u.queue_n && n < max - 80; i++)
        n += snprintf(out + n, (size_t)(max - n), "%s{\"target\":\"%s\",\"source\":\"%s\",\"left\":%d}", i ? "," : "", u.queue[i].target,
                      u.queue[i].source, u.queue[i].left);
    n += snprintf(out + n, (size_t)(max - n), "]}");
    return n;
}

/* ---- what the server says */
static void upper(char *text) {
    for (; *text; text++)
        if (*text >= 'a' && *text <= 'z') *text = (char)(*text - 32);
}

static void take_ota(hb_span msg) {
    hb_span files, item, x;
    char want[48], path[48], sum[80];
    long long size;
    snprintf(want, sizeof want, "bin/%s", hal_ota_name());
    if (u.ota || !hb_js_get(msg, "files", &files)) return say_ota("failed", "not accepted");
    while (hb_js_next(&files, &item)) {
        if (!hb_js_get(item, "path", &x) || hb_js_str(x, path, sizeof path) < 0 || strcmp(path, want)) continue;
        if (!hb_js_get(item, "size", &x) || !hb_js_int(x, &size) || size <= 0 || size > hal_ota_max()) return say_ota("failed", "size");
        if (!hb_js_get(item, "sha256", &x) || hb_js_str(x, sum, sizeof sum) != 64 || hb_unhex(sum, 64, u.ota_sha) != 32)
            return say_ota("failed", "checksum missing");
        if (!hb_js_get(msg, "version", &x) || hb_js_str(x, u.ota_version, sizeof u.ota_version) < 0) strcpy(u.ota_version, "?");
        strcpy(u.ota_path, want);
        u.ota_size = (int)size;
        u.ota = O_WAIT;
        u.ota_at = hal_mono_ms() + 4000;                  /* a frame that is going out ends first */
        return;
    }
    say_ota("failed", "no firmware for this board");
}

static void take_piece(hb_span msg) {
    static uint8_t data[1100];
    static char text[1500], path[48];
    hb_span x;
    long long offset;
    int n;
    if (u.ota != O_PIECE || !hb_js_get(msg, "path", &x) || hb_js_str(x, path, sizeof path) < 0 || strcmp(path, u.ota_path)) return;
    if (!hb_js_get(msg, "offset", &x) || !hb_js_int(x, &offset) || offset != u.ota_offset) return;
    if (!hb_js_get(msg, "data", &x) || (n = hb_js_str(x, text, sizeof text)) < 0 || (n = hb_base64_decode(text, n, data, sizeof data)) <= 0 ||
        u.ota_offset + n > u.ota_size || !hal_ota_write(u.ota_offset, data, n)) {
        say_ota("failed", "bad data");
        u.ota = O_NONE;
        return;
    }
    u.ota_offset += n;
    u.ota = O_ASK;
}

void hb_unit_handle(const char *body, int n) {
    hb_span msg = {body, n}, x, list, item;
    char t[16], target[24], source[24];
    if (!hb_js_get(msg, "t", &x) || hb_js_str(x, t, sizeof t) < 0) return;
    if (!strcmp(t, "ack")) {                               /* the server answered: a firmware on trial has proved itself */
        if (hal_ota_applied()) {
            hal_ota_clear();
            say_ota("done", HB_VERSION);
        }
        return;
    }
    if (!strcmp(t, "ota_data")) return take_piece(msg);
    if (!strcmp(t, "config")) {
        hb_settings old = u.s;
        static char text[640];
        if (!hb_settings_read(&u.s, msg)) return;          /* a value out of range: the old settings stay */
        u.radio_dirty |= old.frequency != u.s.frequency || old.sf != u.s.sf || old.bw != u.s.bw || old.cr != u.s.cr ||
                         old.preamble != u.s.preamble || old.net_id != u.s.net_id || old.drive_dbm != u.s.drive_dbm;
        u.stopped = u.reduced = false;
        if (strcmp(old.station_call, u.s.station_call)) u.last_ident = 0;      /* a new call sign goes out with the next beacon */
        if (!strcmp(u.fault, "swr") || !strcmp(u.fault, "contact")) u.fault = "";
        settings_json(&u.s, text, sizeof text);
        hal_settings_save(text);
    } else if (!strcmp(t, "call")) {
        long long repeats = 0;
        if (hb_js_get(msg, "target", &x) && hb_js_str(x, target, sizeof target) > 0 && hb_is_call(target) && hb_js_get(msg, "source", &x) &&
            hb_js_str(x, source, sizeof source) > 0 && hb_is_call(source)) {
            if (u.queue_n == QUEUE_MAX) memmove(u.queue, u.queue + 1, --u.queue_n * sizeof u.queue[0]);
            hb_call *c = &u.queue[u.queue_n++];
            upper(target);
            upper(source);
            strcpy(c->target, target);
            strcpy(c->source, source);
            c->left = hb_js_get(msg, "repeats", &x) && hb_js_int(x, &repeats) && repeats >= 1 && repeats <= 10 ? (int)repeats : u.s.call_repeats;
        }
    } else if (!strcmp(t, "heard")) {
        if (hb_js_get(msg, "calls", &list)) {
            u.heard_n = 0;
            while (u.heard_n < HB_LIST_MAX && hb_js_next(&list, &item))
                if (hb_js_str(item, target, sizeof target) > 0 && hb_is_call(target)) {
                    upper(target);
                    strcpy(u.heard[u.heard_n++], target);
                }
        }
    } else if (!strcmp(t, "stop")) {
        u.stopped = true;
        u.queue_n = 0;
    } else if (!strcmp(t, "ota"))
        take_ota(msg);
    u.status_due = true;
}

/* ---- the guards: called before every slot. Sets or clears the fault; true when this slot may be sent. */
bool hb_unit_guard(void) {
    const char *was = u.fault;
    float t;
    if (hal_temperature(&t)) {
        if (t > u.s.temp_limit) u.hot = true;
        else if (t < u.s.temp_limit - 10) u.hot = false;
    }
    bool silent = hal_mono_ms() - u.last_contact > (int64_t)u.s.lost_contact_s * 1000;
    if (silent) u.queue_n = 0;
    if (!strcmp(u.fault, "swr")) {
    }                                                      /* stays until the server sends its settings again */
    else if (!u.radio_ok) u.fault = "radio";
    else if (hal_now_ms() < 0) u.fault = "clock";
    else if (silent) u.fault = "contact";
    else if (u.hot) u.fault = "temperature";
    else u.fault = "";
    if (strcmp(was, u.fault)) u.status_due = true;
    return !*u.fault && u.s.enabled && !u.stopped && !u.ota;
}

/* ---- one frame, with the amplifier keyed for just that long */
static bool send_frame(const hb_frame *f, int64_t *start, float *fwd, float *rev, bool *measured) {
    int length = air(&u.s, f->n), flags;
    bool ok = true;
    *measured = false;
    hal_led(HB_LED_TX, true);
    hal_pa(level());
    hal_sleep_ms(SETTLE_MS);
    *start = hal_now_ms();
    hb_radio_transmit(f->data, f->n, length + 1000);
    int64_t end = hal_mono_ms() + length + 1500;
    for (;;) {                                             /* the bridge is read at least once, and the largest value kept */
        float a, b;
        if (hal_power(&a, &b) && (!*measured || a > *fwd)) *fwd = a, *rev = b, *measured = true;
        flags = hb_radio_irq();
        if (flags & (HB_IRQ_TX_DONE | HB_IRQ_TIMEOUT)) break;
        if (hal_mono_ms() > end) {
            ok = false;                                    /* the chip did not report the end of the frame */
            break;
        }
    }
    hal_pa(0);
    hb_radio_standby();
    hal_led(HB_LED_TX, false);
    return ok && (flags & HB_IRQ_TX_DONE);
}

static void slot_step(void) {
    static hb_frame frames[QUEUE_MAX + 3];
    const hb_settings *s = &u.s;
    int64_t mono = hal_mono_ms();
    if (mono < u.pause_until) return;
    if (u.radio_dirty && s->enabled && !u.stopped) {
        u.radio_ok = hb_radio_begin(s->frequency, s->sf, s->bw, s->cr, s->preamble, s->net_id, s->drive_dbm);
        u.radio_dirty = !u.radio_ok;
        u.status_due = true;
    }
    int64_t now = hal_now_ms();
    if (!hb_unit_guard() || now < 0) {
        u.next = 0;
        u.pause_until = mono + (u.radio_ok || !s->enabled ? 1000 : 15000);
        return;
    }
    uint32_t minute = (uint32_t)(now / 60000);
    int64_t due = (int64_t)minute * 60000 + s->slot * HB_SLOT_MS;
    if (due < now) minute++, due += 60000;                 /* this minute's slot is over: the next one */
    if (u.next != due) u.next = due, u.status_due = true;
    if (due - LEAD_MS > now) return;
    long budget = (long)(s->duty_limit * 36000) - airtime_hour(now);
    /* the call sign: with the first beacon, then when the time set has passed (half a minute of slack) */
    bool ident = !u.last_ident || due - u.last_ident >= (int64_t)s->ident_min * 60000 - 30000;
    int n = hb_plan(s, minute, u.queue, &u.queue_n, u.heard, u.heard_n, budget, ident, frames);
    while ((now = hal_now_ms()) < due - SETTLE_MS)         /* the first frame starts on the slot, its gate voltage before */
        if (due - SETTLE_MS - now > 20) hal_sleep_ms(5);
    for (int i = 0; i < n; i++) {
        int64_t start;
        float fwd = 0, rev = 0, swr = 0;
        bool measured, have_swr;
        char body[400], hex[2 * HB_FRAME_MAX + 1], f[16], w[16];
        int k = frames[i].kind == 'b' ? 0 : frames[i].kind == 'c' ? 1 : frames[i].kind == 'r' ? 2 : 3;
        hal_feed();
        if (!send_frame(&frames[i], &start, &fwd, &rev, &measured)) {
            u.radio_ok = false;
            u.radio_dirty = true;
            break;
        }
        have_swr = measured && hb_swr(fwd, rev, &swr);
        u.fwd = fwd, u.rev = rev, u.swr = swr, u.have_power = measured, u.have_swr = have_swr;
        airtime_add(start, air(s, frames[i].n));
        u.counts[k]++;
        if (k == 3) u.last_ident = start;
        if (i == 0) {
            u.last_beacon = start;
            u.late_ms = (int)(start - due);
            u.have_late = true;
            hal_led(HB_LED_BEACON, true);
            u.flash_until = hal_mono_ms() + 150;
        }
        hb_hex(frames[i].data, frames[i].n, hex);
        opt(f, sizeof f, measured, "%.2f", fwd);
        opt(w, sizeof w, have_swr, "%.2f", swr);
        snprintf(body, sizeof body, "{\"t\":\"frame\",\"ts\":%lld,\"kind\":\"%s\",\"hex\":\"%s\",\"airtime\":%d,\"fwd_w\":%s,\"swr\":%s}",
                 (long long)start, KIND[k], hex, air(s, frames[i].n), f, w);
        say(body);
        if (have_swr && swr > s->swr_limit) {
            if (u.reduced) {                               /* still too high at half the level: off */
                u.fault = "swr";
                break;
            }
            u.reduced = true;
        }
        hal_sleep_ms(GAP_MS);
    }
    u.status_due = true;
    u.pause_until = hal_mono_ms() + 50;
}

/* ---- the link: the server calls, the unit answers */
static void drop(void) {
    hal_tcp_close();
    u.linked = u.proven = false;
    u.link = L_WAITING;
    u.rx_n = u.out_n = 0;
    if (u.ota && u.ota != O_RESTART) u.ota = O_NONE;       /* the server is gone: nothing is changed */
}

static bool send_text(const char *text, int n) {
    static uint8_t frame[OUT_LEN + 600];
    int len = hb_ws_frame(frame, sizeof frame, 1, (const uint8_t *)text, n);
    return len > 0 && hal_tcp_write(frame, len);
}

static bool send_sealed(const char *body) {
    static char text[OUT_LEN + 500];
    long long before = u.seal.sent;
    int n = hb_seal_write(&u.seal, body, text, sizeof text);
    if (n > 0 && send_text(text, n)) return true;
    u.seal.sent = before;                                  /* not gone out: the counter is not used up */
    return false;
}

static void link_step(void) {
    static char body[3072];
    static char mine[33];
    int64_t mono = hal_mono_ms();
    int n, opcode, len;
    uint8_t *payload;
    if (!u.listening) {
        u.listening = hal_net_up() && hal_tcp_listen(u.conf.port);
        return;
    }
    if (hal_tcp_state() == 0) {
        if (u.link != L_WAITING) drop();
        return;
    }
    if (u.link == L_WAITING) {                             /* somebody called */
        u.link = L_HANDSHAKE;
        u.link_since = mono;
        u.rx_n = 0;
    }
    n = hal_tcp_read(u.rx + u.rx_n, RX_MAX - u.rx_n);
    if (n > 0) u.rx_n += n;
    if (u.link == L_HANDSHAKE) {
        for (int i = 0; i + 3 < u.rx_n; i++)
            if (!memcmp(u.rx + i, "\r\n\r\n", 4)) {
                uint8_t random[16];
                n = hb_ws_accept((const char *)u.rx, i + 4, body, sizeof body);
                if (n < 0 || !hal_tcp_write((const uint8_t *)body, n)) return drop();
                memmove(u.rx, u.rx + i + 4, (size_t)(u.rx_n -= i + 4));
                hal_random(random, sizeof random);         /* our half of what seals this conversation */
                hb_hex(random, sizeof random, mine);
                n = snprintf(body, sizeof body, "{\"t\":\"challenge\",\"nonce\":\"%s\"}", mine);
                if (!send_text(body, n)) return drop();
                u.link = L_CHALLENGE;
                break;
            }
        if (u.link != L_CHALLENGE) {
            if (mono - u.link_since > PROOF_MS || u.rx_n == RX_MAX) drop();
            return;
        }
    }
    while (u.link != L_WAITING && (n = hb_ws_parse(u.rx, u.rx_n, &opcode, &payload, &len)) != 0) {
        if (n < 0 || opcode == 8) return drop();
        if (opcode == 9) {                                 /* ping */
            static uint8_t pong[140];
            int m = hb_ws_frame(pong, sizeof pong, 10, payload, len > 125 ? 125 : len);
            if (m > 0) hal_tcp_write(pong, m);
        } else if (opcode == 1 && u.link == L_CHALLENGE) {
            hb_span x, msg = {(const char *)payload, len};
            char t[16], theirs[72], hello[320], board[48], cause[48];
            if (!hb_js_get(msg, "t", &x) || hb_js_str(x, t, sizeof t) < 0 || strcmp(t, "challenge") || !hb_js_get(msg, "nonce", &x) ||
                hb_js_str(x, theirs, sizeof theirs) < 16)
                return drop();
            memcpy(u.seal.key, u.conf.key, 32);
            snprintf(u.seal.nonce, sizeof u.seal.nonce, "%s%s", mine, theirs);
            u.seal.sent = u.seal.seen = 0;
            hb_js_escape(hal_board(), board, sizeof board);
            hb_js_escape(hal_reset_cause(), cause, sizeof cause);
            snprintf(hello, sizeof hello, "{\"t\":\"hello\",\"id\":\"%s\",\"board\":\"%s\",\"firmware\":\"" HB_VERSION "\",\"reset\":\"%s\","
                     "\"image\":\"%s\"}", u.conf.id, board, cause, hal_ota_name());
            if (!send_sealed(hello)) return drop();
            u.link = L_OPEN;
            u.out_n = 0;
            u.link_heard = mono;
        } else if (opcode == 1) {
            int got = hb_seal_read(&u.seal, (const char *)payload, len, body, sizeof body);
            if (got < 0) return drop();                    /* not sealed with our key, or an old message again */
            if (!u.proven) u.proven = u.linked = u.status_due = true;      /* only now is the caller the server */
            u.last_contact = u.link_heard = mono;
            hb_unit_handle(body, got);
        }
        memmove(u.rx, u.rx + n, (size_t)(u.rx_n -= n));
    }
    if (u.rx_n == RX_MAX) return drop();
    if (!u.proven && mono - u.link_since > PROOF_MS) return drop();
    if (u.link != L_OPEN || !u.proven) return;
    if (mono - u.link_heard > SILENT_MS) return drop();
    if (u.status_due || mono - u.status_at >= STATUS_MS) {
        u.status_due = false;
        u.status_at = mono;
        hb_unit_status(body, OUT_LEN);
        say(body);
    }
    while (u.out_n && send_sealed(u.out[0])) {
        memmove(u.out[0], u.out[1], (OUT_MAX - 1) * OUT_LEN);
        u.out_n--;
    }
}

/* ---- a new firmware: fetched piece by piece, checked, put in place, restart */
static void ota_step(void) {
    int64_t mono = hal_mono_ms();
    char body[160];
    switch (u.ota) {
    case O_WAIT:
        if (mono < u.ota_at) return;
        if (hal_ota_same(u.ota_size, u.ota_sha)) {
            snprintf(body, sizeof body, "already %s", u.ota_version);
            say_ota("done", body);
            u.ota = O_NONE;
        } else if (!hal_ota_begin(u.ota_size)) {
            say_ota("failed", "no room");
            u.ota = O_NONE;
        } else {
            say_ota("fetching", u.ota_version);
            u.ota_offset = 0;
            u.ota = O_ASK;
        }
        u.status_due = true;
        return;
    case O_ASK:
        if (u.ota_offset < u.ota_size) {
            snprintf(body, sizeof body, "{\"t\":\"ota_get\",\"path\":\"%s\",\"offset\":%d}", u.ota_path, u.ota_offset);
            say(body);
            u.ota = O_PIECE;
            u.ota_at = mono + OTA_WAIT_MS;
        } else if (!hal_ota_check(u.ota_size, u.ota_sha)) {
            say_ota("failed", "checksum");                 /* nothing is changed */
            u.ota = O_NONE;
            u.status_due = true;
        } else {
            say_ota("checked", u.ota_version);
            say_ota("restarting", u.ota_version);
            u.ota = O_RESTART;
            u.ota_at = mono + 2000;                        /* the report goes out first */
        }
        return;
    case O_PIECE:
        if (mono > u.ota_at) {
            say_ota("failed", "no data");
            u.ota = O_NONE;
            u.status_due = true;
        }
        return;
    case O_RESTART:
        if (mono < u.ota_at) return;
        hal_pa(0);
        hal_ota_apply(u.ota_size);                         /* does not return */
        u.ota = O_NONE;
        return;
    default:
        return;
    }
}

/* ---- LEDs */
static void watch(void) {
    int64_t mono = hal_mono_ms();
    if (u.flash_until && mono > u.flash_until) {
        hal_led(HB_LED_BEACON, false);
        u.flash_until = 0;
    }
    if (mono - u.watch_at < 500) return;
    u.watch_at = mono;
    if (mono - u.started > TRIAL_MS && hal_ota_applied()) {        /* the board brings the firmware before back, at once or after some starts */
        hal_pa(0);
        hal_restart();
    }
    u.blink = !u.blink;
    bool clock = hal_now_ms() >= 0;
    hal_led(HB_LED_ERROR, *u.fault && strcmp(u.fault, "contact") && u.linked ? true : !u.linked ? u.blink : false);
    hal_led(HB_LED_SYNC, clock && u.linked ? true : !clock ? u.blink : false);
}

void hb_unit_init(const hb_conf *conf) {
    static char text[640];
    memset(&u, 0, sizeof u);
    u.conf = *conf;
    hb_defaults(&u.s);
    u.fault = "";
    u.radio_dirty = u.status_due = true;
    u.last_contact = u.started = hal_mono_ms();
    int n = hal_settings_load(text, sizeof text);
    if (n > 0) hb_settings_read(&u.s, (hb_span){text, n});
    hal_pa(0);
}

void hb_unit_test_link(bool linked) { u.linked = linked; }

void hb_unit_step(void) {
    hal_feed();
    hal_net_poll();
    watch();
    link_step();
    ota_step();
    slot_step();
    hal_sleep_ms(2);
}
