/* HamBird transmitter unit on the Raspberry Pi Pico W. The unit's own settings (Wi-Fi, server, key) are typed
 * once over USB (a serial terminal, any speed) and kept in the flash; a firmware update leaves them alone.
 * Type `help` there. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pico/stdlib.h"
#include "pico/unique_id.h"
#include "hardware/watchdog.h"
#include "../core/hb.h"
#include "board.h"

static bool running;

static bool complete(void) { return config.ssid[0] && config.key_set && !strncmp(config.server, "ws://", 5); }

static void show(void) {
    printf("HamBird transmitter unit %s, %s\n  ssid      %s\n  password  %s\n  server    %s\n  key       %s\n  ntp       %s\n  id        %s\n"
           "  cal       %.1f %.1f dB (coupler and attenuator, forward and reflected)\n  state     %s %s\n",
           HB_VERSION, hal_reset_cause(), config.ssid[0] ? config.ssid : "(not set)", config.password[0] ? "(set)" : "(not set)",
           config.server[0] ? config.server : "(not set)", config.key_set ? "(set)" : "(not set)", config.ntp, config.id[0] ? config.id : "(from the board)",
           (double)config.cal_fwd_db, (double)config.cal_rev_db, running ? hb_unit_state() : "waiting for its settings", running ? hb_unit_fault() : "");
}

static void command(char *line) {
    char *value = strchr(line, ' ');
    if (value) *value++ = 0;
    else value = "";
#define TEXT(name, field) if (!strcmp(line, name)) { if (strlen(value) < sizeof config.field) { strcpy(config.field, value); puts("ok, not saved yet"); } else puts("too long"); return; }
    TEXT("ssid", ssid) TEXT("password", password) TEXT("ntp", ntp) TEXT("id", id)
    if (!strcmp(line, "server")) {
        if (strncmp(value, "ws://", 5) || strlen(value) >= sizeof config.server) puts("expected: server ws://192.168.1.10:8460/ws/transmitter");
        else strcpy(config.server, value), puts("ok, not saved yet");
    } else if (!strcmp(line, "key")) {
        config.key_set = strlen(value) == 64 && hb_unhex(value, 64, config.key) == 32;
        puts(config.key_set ? "ok, not saved yet" : "expected: key and the 64 hex digits the dashboard showed");
    } else if (!strcmp(line, "cal")) {
        char *second = strchr(value, ' ');
        if (second) config.cal_fwd_db = (float)atof(value), config.cal_rev_db = (float)atof(second + 1), puts("ok, not saved yet");
        else puts("expected: cal 40.0 40.0");
    } else if (!strcmp(line, "save")) {
        hal_pa(0);
        config_save();
        puts("saved, restarting");
        sleep_ms(200);
        hal_restart();
    } else if (!strcmp(line, "restart"))
        hal_restart();
    else if (!strcmp(line, "show"))
        show();
    else
        puts("commands: show | ssid <name> | password <text> | server ws://host:8460/ws/transmitter | key <64 hex digits> |\n"
             "          ntp <host> | id <name> | cal <forward dB> <reflected dB> | save (and restart) | restart");
}

static void console(void) {
    static char line[200];
    static int n;
    for (int c; (c = getchar_timeout_us(0)) >= 0;) {
        if (c == '\r' || c == '\n') {
            line[n] = 0;
            putchar('\n');
            if (n) command(line);
            n = 0;
        } else if ((c == 8 || c == 127) && n)
            n--;
        else if (c >= 32 && c < 127 && n < (int)sizeof line - 1)
            line[n++] = (char)c;
    }
}

int main(void) {
    static char host[128], path[128] = "/", id[32];
    static hb_conf conf = {.host = host, .port = 80, .path = path, .id = id};
    board_init();                                          /* first: the amplifier off, and the way back from a bad update */
    stdio_init_all();
    watchdog_enable(8000, true);
    if (complete()) {
        const char *url = config.server + 5, *slash = strchr(url, '/');
        char *colon;
        if (slash) snprintf(path, sizeof path, "%s", slash);
        snprintf(host, sizeof host, "%.*s", (int)(slash ? slash - url : (int)strlen(url)), url);
        if ((colon = strchr(host, ':'))) conf.port = atoi(colon + 1), *colon = 0;
        if (config.id[0]) snprintf(id, sizeof id, "%s", config.id);
        else {
            char serial[2 * PICO_UNIQUE_BOARD_ID_SIZE_BYTES + 1];
            pico_get_unique_board_id_string(serial, sizeof serial);
            snprintf(id, sizeof id, "pico-%s", serial + strlen(serial) - 6);
        }
        memcpy(conf.key, config.key, 32);
        board_net_start();
        hb_unit_init(&conf);
        running = true;
    }
    for (int64_t hint = 0;;) {
        console();
        if (running) hb_unit_step();
        else {                                             /* no settings yet: say so, and blink */
            watchdog_update();
            sleep_ms(10);
            hal_led(HB_LED_ERROR, hal_mono_ms() / 250 % 2);
            if (hal_mono_ms() - hint > 5000) hint = hal_mono_ms(), puts("HamBird transmitter unit: no settings yet. Type help.");
        }
    }
}
