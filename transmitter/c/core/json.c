/* Reading JSON without allocating: enough for the messages of the HamBird server. */
#include <stdlib.h>
#include <string.h>
#include "hb.h"

static const char *space(const char *p, const char *end) {
    while (p < end && (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r')) p++;
    return p;
}

/* The end of the value that starts at p; NULL if the text is not sound. */
static const char *skip(const char *p, const char *end) {
    if (p >= end) return NULL;
    if (*p == '"') {
        for (p++; p < end; p++) {
            if (*p == '\\') p++;
            else if (*p == '"') return p + 1;
        }
        return NULL;
    }
    if (*p == '{' || *p == '[') {
        char close = *p == '{' ? '}' : ']';
        p = space(p + 1, end);
        if (p < end && *p == close) return p + 1;
        while (p < end) {
            if (close == '}') {
                if (*p != '"' || !(p = skip(p, end))) return NULL;
                p = space(p, end);
                if (p >= end || *p != ':') return NULL;
                p = space(p + 1, end);
            }
            if (!(p = skip(p, end))) return NULL;
            p = space(p, end);
            if (p < end && *p == close) return p + 1;
            if (p >= end || *p != ',') return NULL;
            p = space(p + 1, end);
        }
        return NULL;
    }
    const char *start = p;
    while (p < end && *p != ',' && *p != '}' && *p != ']' && *p != ' ' && *p != '\n' && *p != '\r' && *p != '\t') p++;
    return p > start ? p : NULL;
}

bool hb_js_get(hb_span object, const char *key, hb_span *value) {
    const char *end = object.p + object.n, *p = space(object.p, end);
    size_t key_n = strlen(key);
    if (p >= end || *p != '{') return false;
    p = space(p + 1, end);
    while (p < end && *p == '"') {
        const char *name = p + 1, *after = skip(p, end);
        if (!after) return false;
        p = space(after, end);
        if (p >= end || *p != ':') return false;
        p = space(p + 1, end);
        const char *stop = skip(p, end);
        if (!stop) return false;
        if ((size_t)(after - 1 - name) == key_n && !memcmp(name, key, key_n)) {
            value->p = p;
            value->n = (int)(stop - p);
            return true;
        }
        p = space(stop, end);
        if (p < end && *p == ',') p = space(p + 1, end);
    }
    return false;
}

bool hb_js_num(hb_span v, double *out) {
    char text[32], *stop;
    if (v.n <= 0 || v.n >= (int)sizeof text || !(v.p[0] == '-' || (v.p[0] >= '0' && v.p[0] <= '9'))) return false;
    memcpy(text, v.p, (size_t)v.n);
    text[v.n] = 0;
    *out = strtod(text, &stop);
    return *stop == 0;
}

bool hb_js_int(hb_span v, long long *out) {
    double d;
    if (!hb_js_num(v, &d) || d != (double)(long long)d) return false;
    *out = (long long)d;
    return true;
}

bool hb_js_bool(hb_span v, bool *out) {
    if (v.n == 4 && !memcmp(v.p, "true", 4)) *out = true;
    else if (v.n == 5 && !memcmp(v.p, "false", 5)) *out = false;
    else return false;
    return true;
}

int hb_js_str(hb_span v, char *out, int max) {
    int n = 0;
    if (v.n < 2 || v.p[0] != '"' || v.p[v.n - 1] != '"') return -1;
    for (int i = 1; i < v.n - 1; i++) {
        char c = v.p[i];
        if (c == '\\' && i + 1 < v.n - 1) {
            c = v.p[++i];
            if (c == 'n') c = '\n';
            else if (c == 't') c = '\t';
            else if (c == 'r') c = '\r';
            else if (c == 'b') c = '\b';
            else if (c == 'f') c = '\f';
            else if (c == 'u') {                          /* only what fits a byte is expected here */
                if (i + 4 >= v.n - 1) return -1;
                uint8_t two[2];
                if (hb_unhex(v.p + i + 1, 4, two) < 0) return -1;
                c = two[0] ? '?' : (char)two[1];
                i += 4;
            }
        }
        if (n + 1 >= max) return -1;
        out[n++] = c;
    }
    out[n] = 0;
    return n;
}

bool hb_js_next(hb_span *array, hb_span *item) {
    const char *end = array->p + array->n, *p = space(array->p, end);
    if (p < end && (*p == '[' || *p == ',')) p = space(p + 1, end);
    if (p >= end || *p == ']') return false;
    const char *stop = skip(p, end);
    if (!stop) return false;
    item->p = p;
    item->n = (int)(stop - p);
    array->p = space(stop, end);
    array->n = (int)(end - array->p);
    return true;
}

int hb_js_escape(const char *text, char *out, int max) {
    int n = 0;
    for (; *text; text++) {
        unsigned char c = (unsigned char)*text;
        if (n + 7 >= max) return -1;
        if (c == '"' || c == '\\') {
            out[n++] = '\\';
            out[n++] = (char)c;
        } else if (c < 0x20) {
            out[n++] = '\\'; out[n++] = 'u'; out[n++] = '0'; out[n++] = '0';
            out[n++] = "0123456789abcdef"[c >> 4];
            out[n++] = "0123456789abcdef"[c & 15];
        } else
            out[n++] = (char)c;
    }
    out[n] = 0;
    return n;
}
