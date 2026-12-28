/* The page a unit without settings shows in its own hotspot: Wi-Fi name, password and the key of the dashboard
 * are typed there once. This file makes the page and reads the form; the board brings the hotspot and the
 * connection (pico/setup_pico.c), the desk a plain socket (host/main.c). Nothing stored is ever shown. */
#include <stdio.h>
#include <string.h>
#include "hb.h"

/* How long the request is once it is complete; 0: more is to come; -1: not a request this page takes. */
int hb_setup_complete(const char *req, int n) {
    const char *end = NULL, *p;
    int body = 0;
    for (int i = 0; i + 3 < n; i++)
        if (!memcmp(req + i, "\r\n\r\n", 4)) {
            end = req + i + 4;
            break;
        }
    if (!end) return n >= HB_SETUP_REQUEST - 1 ? -1 : 0;
    for (p = req; p < end - 2; p++) {
        static const char name[] = "\ncontent-length:";
        size_t k = 0;
        while (k < sizeof name - 1 && p + k < end && (p[k] | (p[k] >= 'A' && p[k] <= 'Z' ? 32 : 0)) == name[k]) k++;
        if (k == sizeof name - 1) {
            for (p += k; *p == ' '; p++) {
            }
            for (; *p >= '0' && *p <= '9' && body < 100000; p++) body = body * 10 + (*p - '0');
            break;
        }
    }
    if ((int)(end - req) + body >= HB_SETUP_REQUEST) return -1;
    return (int)(end - req) + body <= n ? (int)(end - req) + body : 0;
}

static int hexval(char c) { return c >= '0' && c <= '9' ? c - '0' : (c | 32) >= 'a' && (c | 32) <= 'f' ? (c | 32) - 'a' + 10 : -1; }

/* One field of a form body (name=value&...), decoded; false if it is missing or does not fit. */
static bool field(const char *body, int n, char name, char *out, int max) {
    int o = 0;
    for (int i = 0; i < n;) {
        bool mine = i + 1 < n && body[i] == name && body[i + 1] == '=';
        int j = i;
        while (j < n && body[j] != '&') j++;
        if (mine) {
            for (i += 2; i < j; i++) {
                char c = body[i];
                if (c == '+') c = ' ';
                else if (c == '%' && i + 2 < j && hexval(body[i + 1]) >= 0 && hexval(body[i + 2]) >= 0) {
                    c = (char)(hexval(body[i + 1]) * 16 + hexval(body[i + 2]));
                    i += 2;
                }
                if (o >= max - 1 || !c) return false;
                out[o++] = c;
            }
            out[o] = 0;
            return true;
        }
        i = j + 1;
    }
    return false;
}

static int escape(const char *text, char *out, int max) {      /* for a place inside the page */
    int o = 0;
    for (; *text && o < max - 7; text++) {
        const char *as = *text == '&' ? "&amp;" : *text == '<' ? "&lt;" : *text == '>' ? "&gt;" : *text == '"' ? "&quot;" : NULL;
        if (as) o += snprintf(out + o, (size_t)(max - o), "%s", as);
        else out[o++] = *text;
    }
    out[o] = 0;
    return o;
}

static const char STYLE[] =
    "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
    "<title>HamBird unit</title><style>body{font:16px/1.45 system-ui,sans-serif;margin:0;background:#f3f1ec;color:#23262b}"
    "main{max-width:27rem;margin:0 auto;padding:1.4rem 1.1rem}h1{font-size:1.35rem;margin:0 0 .2rem}p{margin:.5rem 0}"
    "label{display:block;margin-top:1rem;font-weight:600}small{display:block;font-weight:400;color:#62666d}"
    "input{box-sizing:border-box;width:100%;font:inherit;padding:.55rem .6rem;margin-top:.3rem;border:1px solid #a9a59b;border-radius:6px;background:#fff}"
    "button{font:inherit;font-weight:600;margin-top:1.4rem;padding:.65rem 1.2rem;border:0;border-radius:6px;background:#e8731a;color:#fff}"
    ".e{background:#fbe3dc;border-left:4px solid #c0391b;padding:.55rem .7rem;margin-top:1rem}.n{color:#62666d;font-size:.9rem;margin-top:1.4rem}"
    "@media(prefers-color-scheme:dark){body{background:#1d1f23;color:#e9e7e2}input{background:#2a2d33;color:inherit;border-color:#555a63}"
    "small,.n{color:#a4a8b0}.e{background:#4a2018}}</style></head><body><main>";

/* The value of the request's Host line, without spaces; empty if there is none. */
static void host_of(const char *req, int n, char *out, int max) {
    static const char name[] = "\nhost:";
    out[0] = 0;
    for (int i = 0; i + (int)sizeof name < n; i++) {
        size_t k = 0;
        if (req[i] == '\r' && req[i + 1] == '\n' && req[i + 2] == '\r') return;       /* the headers end here */
        while (k < sizeof name - 1 && (req[i + (int)k] | (req[i + (int)k] >= 'A' && req[i + (int)k] <= 'Z' ? 32 : 0)) == name[k]) k++;
        if (k < sizeof name - 1) continue;
        int o = 0;
        for (i += (int)k; i < n && req[i] == ' '; i++) {
        }
        for (; i < n && req[i] > ' ' && o < max - 1; i++) out[o++] = req[i];
        out[o] = 0;
        return;
    }
}

/* Answers a complete request. Returns true if the form was filled in properly: `out` then holds what to keep
 * (an empty key: keep the one there is), and the answer says that the unit restarts. `home` is the unit's own
 * address in the hotspot: a request for any other host is sent there. A phone that has just joined asks for a
 * page of its maker to see whether it is online; sent to this page instead, it opens it by itself. */
bool hb_setup_answer(const char *req, int n, const char *name, const char *home, bool key_set, hb_setup *out, char *resp, int max, int *resp_len) {
    static char page[HB_SETUP_PAGE];
    char ssid[200] = "";
    const char *error = NULL, *body = NULL;
    bool saved = false;
    int o = 0;
    char host[80];
    memset(out, 0, sizeof *out);
    host_of(req, n, host, sizeof host);
    if (host[0] && strcmp(host, home)) {
        *resp_len = snprintf(resp, (size_t)max, "HTTP/1.1 302 Found\r\nLocation: http://%s/\r\nCache-Control: no-store\r\n"
                                                "Connection: close\r\nContent-Length: 0\r\n\r\n", home);
        return false;
    }
    if (n > 5 && !memcmp(req, "POST ", 5)) {
        for (int i = 0; i + 3 < n; i++)
            if (!memcmp(req + i, "\r\n\r\n", 4)) {
                body = req + i + 4;
                break;
            }
        int len = body ? n - (int)(body - req) : 0;
        uint8_t raw[32];
        if (!body || !field(body, len, 's', out->ssid, sizeof out->ssid) || !out->ssid[0])
            error = "WLAN-Name fehlt oder ist l&auml;nger als 32 Zeichen &middot; Wi-Fi name missing or longer than 32 characters";
        else if (!field(body, len, 'p', out->password, sizeof out->password) || (out->password[0] && strlen(out->password) < 8))
            error = "Das WLAN-Passwort hat 8 bis 63 Zeichen &middot; the Wi-Fi password has 8 to 63 characters";
        else if (!field(body, len, 'k', out->key, sizeof out->key) || (out->key[0] ? strlen(out->key) != 64 || hb_unhex(out->key, 64, raw) != 32 : !key_set))
            error = "Der Schl&uuml;ssel hat 64 Hex-Ziffern &middot; the key has 64 hex digits";
        else
            saved = true;
        escape(out->ssid, ssid, sizeof ssid);
    }
#define ADD(...) o += snprintf(page + o, sizeof page - (size_t)o, __VA_ARGS__)
    ADD("%s<h1>HamBird</h1><p>Sendeeinheit &middot; transmitter unit <b>%s</b></p>", STYLE, name);
    if (saved)
        ADD("<p><b>Gespeichert.</b> Die Einheit startet neu und meldet sich im WLAN &bdquo;%s&ldquo;. Dieser Hotspot verschwindet. "
            "Im Dashboard des HamBird-Servers jetzt die Adresse der Einheit eintragen; im Netz hei&szlig;t sie <b>hambird-unit</b>.</p>"
            "<p><b>Saved.</b> The unit restarts and joins the Wi-Fi &ldquo;%s&rdquo;. This hotspot disappears. "
            "Now enter the unit's address in the dashboard of the HamBird server; in the network it is called <b>hambird-unit</b>.</p>", ssid, ssid);
    else {
        if (error) ADD("<p class=\"e\">%s</p>", error);
        ADD("<form method=\"post\" action=\"/save\" autocomplete=\"off\">"
            "<label>WLAN-Name<small>Wi-Fi name (2,4 GHz)</small><input name=\"s\" maxlength=\"32\" required value=\"%s\"></label>"
            "<label>WLAN-Passwort<small>Wi-Fi password</small><input name=\"p\" type=\"password\" maxlength=\"63\"></label>"
            "<label>Schl&uuml;ssel<small>Key: 64 Hex-Ziffern aus dem Dashboard, Einstellungen &rarr; CSS-Sender%s</small>"
            "<input name=\"k\" maxlength=\"64\" spellcheck=\"false\" autocapitalize=\"off\"%s></label>"
            "<button>Speichern &middot; Save</button></form>"
            "<p class=\"n\">Die Einheit sendet nicht, solange dieser Hotspot l&auml;uft. Gespeichertes wird hier nicht angezeigt.<br>"
            "The unit does not transmit while this hotspot is up. Nothing stored is shown here.</p>",
            ssid, key_set ? " &middot; leer lassen: der vorhandene bleibt &middot; leave empty to keep the one there is" : "", key_set ? "" : " required");
    }
    ADD("</main></body></html>");
#undef ADD
    if (o >= (int)sizeof page) o = (int)sizeof page - 1;
    *resp_len = snprintf(resp, (size_t)max, "HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\n"
                                            "Connection: close\r\nContent-Length: %d\r\n\r\n", o);
    if (*resp_len + o > max) {
        *resp_len = 0;
        return false;
    }
    memcpy(resp + *resp_len, page, (size_t)o);
    *resp_len += o;
    return saved;
}

/* The hotspot's password, made from the board's serial number: ten characters that are not mistaken for each other. */
void hb_setup_password(const uint8_t *serial, int n, char out[11]) {
    static const char letters[] = "abcdefghjkmnpqrstuvwxyz23456789";
    static const char salt[] = "hambird-setup:";
    uint8_t sum[32];
    hb_sha256 c;
    hb_sha256_init(&c);
    hb_sha256_update(&c, (const uint8_t *)salt, sizeof salt - 1);
    hb_sha256_update(&c, serial, (size_t)n);
    hb_sha256_final(&c, sum);
    for (int i = 0; i < 10; i++) out[i] = letters[sum[i] % (sizeof letters - 1)];
    out[10] = 0;
}

/* The answer to a question for a name's address: whatever the name, it is `ip`. Questions for anything else
 * than an IPv4 address get an empty answer. Returns the answer's length, 0 if the query is none. */
int hb_setup_dns(const uint8_t *query, int n, const uint8_t ip[4], uint8_t *out, int max) {
    int i = 12;
    if (n < 17 || (query[2] & 0xF8) || query[4] != 0 || query[5] != 1) return 0;        /* a standard query with one question */
    while (i < n && query[i]) {
        if (query[i] & 0xC0) return 0;
        i += 1 + query[i];
    }
    i += 5;                                                /* the root label, type and class */
    if (i > n || i + 16 > max) return 0;
    bool address = query[i - 4] == 0 && query[i - 3] == 1 && query[i - 2] == 0 && query[i - 1] == 1;
    memcpy(out, query, (size_t)i);
    out[2] = (uint8_t)(0x84 | (query[2] & 1));             /* an answer, authoritative, recursion as asked */
    out[3] = 0;
    out[6] = 0, out[7] = address ? 1 : 0;
    memset(out + 8, 0, 4);
    if (!address) return i;
    static const uint8_t head[] = {0xC0, 0x0C, 0, 1, 0, 1, 0, 0, 0, 30, 0, 4};       /* the name asked, A, IN, 30 s, four bytes */
    memcpy(out + i, head, sizeof head);
    memcpy(out + i + sizeof head, ip, 4);
    return i + (int)sizeof head + 4;
}
