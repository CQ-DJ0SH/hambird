/* The unit on a desk: no radio, no amplifier, a made-up bridge and heat sink, but the real clock, the real
 * network and files in a folder. To try the unit against a HamBird server without hardware. */
#define _DARWIN_C_SOURCE
#define _DEFAULT_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "../core/hb.h"
#include "fake.h"

static char dir[400] = ".";
static const char *cause = "power on";
static float sim_swr = 1.25f, sim_temp = 31.5f;
static int sock = -1, state;
static FILE *staging;

static const char *at(const char *name) {
    static char path[4][500];
    static int i;
    i = (i + 1) % 4;
    snprintf(path[i], sizeof path[i], "%s/%s", dir, name);
    return path[i];
}

static bool file_sha(const char *path, int size, uint8_t out[32]) {
    uint8_t buf[4096];
    hb_sha256 c;
    size_t n, total = 0;
    FILE *f = fopen(path, "rb");
    if (!f) return false;
    hb_sha256_init(&c);
    while ((n = fread(buf, 1, sizeof buf, f)) > 0) hb_sha256_update(&c, buf, n), total += n;
    fclose(f);
    hb_sha256_final(&c, out);
    return (int)total == size;
}

void hal_host_init(const char *folder, float swr, float temp) {
    int tries = 0;
    FILE *f;
    if (folder) snprintf(dir, sizeof dir, "%s", folder);
    if (swr > 0) sim_swr = swr;
    if (temp > 0) sim_temp = temp;
    if ((f = fopen(at("trial"), "r"))) {                   /* a firmware on trial: count its starts */
        if (fscanf(f, "%d", &tries) != 1) tries = 0;
        fclose(f);
        if (++tries > 3) {
            rename(at("firmware.prev"), at("firmware.bin"));
            remove(at("trial"));
            cause = "firmware rolled back";
        } else {
            if ((f = fopen(at("trial"), "w"))) fprintf(f, "%d\n", tries), fclose(f);
            cause = "firmware on trial";
        }
    }
}

int64_t hal_mono_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}
int64_t hal_now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}
void hal_sleep_ms(int ms) { usleep((useconds_t)ms * 1000); }
void hal_feed(void) {}
void hal_led(int led, bool on) { (void)led; (void)on; }
void hal_random(uint8_t *out, int n) {
    FILE *f = fopen("/dev/urandom", "rb");
    if (!f || fread(out, 1, (size_t)n, f) != (size_t)n) memset(out, 7, (size_t)n);
    if (f) fclose(f);
}
const char *hal_board(void) { return "simulated board (C)"; }
const char *hal_reset_cause(void) { return cause; }
void hal_restart(void) { exit(0); }

void hal_pa(int level) { fake_radio.level = level; }
bool hal_power(float *fwd, float *rev) {                    /* 30 W at level 3200, the reflection from the SWR given */
    float x = fake_radio.level / 3200.0f, r = (sim_swr - 1) / (sim_swr + 1);
    *fwd = fake_radio.tx ? 0.1f + 30 * x * x : 0;
    *rev = *fwd * r * r;
    return true;
}
bool hal_temperature(float *celsius) { *celsius = sim_temp; return true; }
int hal_wifi_dbm(void) { return -55; }

int hal_settings_load(char *out, int max) {
    FILE *f = fopen(at("settings.json"), "r");
    int n = f ? (int)fread(out, 1, (size_t)max - 1, f) : 0;
    if (f) fclose(f);
    out[n] = 0;
    return n;
}
void hal_settings_save(const char *text) {
    FILE *f = fopen(at("settings.json"), "w");
    if (f) fputs(text, f), fclose(f);
}

/* ---- the network */
void hal_net_poll(void) {}
bool hal_net_up(void) { return true; }
bool hal_tcp_open(const char *host, int port) {
    struct addrinfo hints = {.ai_family = AF_INET, .ai_socktype = SOCK_STREAM}, *found;
    char service[8];
    hal_tcp_close();
    snprintf(service, sizeof service, "%d", port);
    if (getaddrinfo(host, service, &hints, &found)) return false;
    sock = socket(AF_INET, SOCK_STREAM, 0);
    fcntl(sock, F_SETFL, O_NONBLOCK);
    int r = connect(sock, found->ai_addr, found->ai_addrlen);
    freeaddrinfo(found);
    if (r && errno != EINPROGRESS) return hal_tcp_close(), false;
    state = 1;
    return true;
}
int hal_tcp_state(void) {
    if (state == 1) {
        struct pollfd p = {sock, POLLOUT, 0};
        int err = 0;
        socklen_t n = sizeof err;
        if (poll(&p, 1, 0) > 0) {
            getsockopt(sock, SOL_SOCKET, SO_ERROR, &err, &n);
            if (err || p.revents & (POLLERR | POLLHUP)) hal_tcp_close();
            else state = 2;
        }
    }
    return state;
}
int hal_tcp_read(uint8_t *out, int max) {
    if (state != 2 || max <= 0) return 0;
    ssize_t n = recv(sock, out, (size_t)max, 0);
    if (n == 0 || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK)) return hal_tcp_close(), 0;
    return n > 0 ? (int)n : 0;
}
bool hal_tcp_write(const uint8_t *data, int n) {
    if (state != 2) return false;
    return send(sock, data, (size_t)n, 0) == n;
}
void hal_tcp_close(void) {
    if (sock >= 0) close(sock);
    sock = -1;
    state = 0;
}

/* ---- a new firmware: a file in the folder stands for the flash */
const char *hal_ota_name(void) { return "hambird-unit-host.bin"; }
int hal_ota_max(void) { return 1 << 20; }
bool hal_ota_same(int size, const uint8_t sha[32]) {
    uint8_t have[32];
    return file_sha(at("firmware.bin"), size, have) && !memcmp(have, sha, 32);
}
bool hal_ota_begin(int size) {
    (void)size;
    if (staging) fclose(staging);
    return (staging = fopen(at("staging.bin"), "wb")) != NULL;
}
bool hal_ota_write(int offset, const uint8_t *data, int n) {
    return staging && ftell(staging) == offset && fwrite(data, 1, (size_t)n, staging) == (size_t)n;
}
bool hal_ota_check(int size, const uint8_t sha[32]) {
    uint8_t have[32];
    if (staging) fclose(staging), staging = NULL;
    return file_sha(at("staging.bin"), size, have) && !memcmp(have, sha, 32);
}
void hal_ota_apply(int size) {
    FILE *f;
    (void)size;
    rename(at("firmware.bin"), at("firmware.prev"));
    rename(at("staging.bin"), at("firmware.bin"));
    if ((f = fopen(at("trial"), "w"))) fputs("0\n", f), fclose(f);
    puts("restart");
    exit(0);
}
bool hal_ota_applied(void) { return access(at("trial"), F_OK) == 0; }
void hal_ota_clear(void) {
    remove(at("trial"));
    remove(at("firmware.prev"));
}
