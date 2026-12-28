/* HamBird transmitter unit on the Raspberry Pi Pico 2 W. The unit's own settings (Wi-Fi and key) are given
 * once and kept in the flash; a firmware update leaves them alone. A unit without them opens a hotspot with a
 * page for them (setup_pico.c); they can also be typed over USB (a serial terminal, any speed): type `help`. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pico/stdlib.h"
#include "pico/unique_id.h"
#include "hardware/watchdog.h"
#include "../core/hb.h"
#include "board.h"

static bool running, hotspot;

static bool complete(void) { return config.ssid[0] && config.key_set; }

static void show(void) {
    printf("HamBird transmitter unit %s, %s\n  ssid      %s\n  password  %s\n  address   %s, port %d: enter this in the dashboard\n  key       %s\n"
           "  ntp       %s\n  id        %s\n  cal       %.1f %.1f dB (coupler and attenuator, forward and reflected)\n  state     %s %s\n",
           HB_VERSION, hal_reset_cause(), config.ssid[0] ? config.ssid : "(not set)", config.password[0] ? "(set)" : "(not set)",
           running ? board_address() : "(no Wi-Fi)", config.port ? config.port : UNIT_PORT, config.key_set ? "(set)" : "(not set)", config.ntp,
           config.id[0] ? config.id : "(from the board)",
           (double)config.cal_fwd_db, (double)config.cal_rev_db, running ? hb_unit_state() : "waiting for its settings", running ? hb_unit_fault() : "");
    printf("  hotspot   %s, password %s, page http://192.168.4.1/ : %s\n", setup_name(), setup_password(),
           hotspot ? "open now" : "opens without settings, or with the set-up button held at the start");
}

static void command(char *line) {
    char *value = strchr(line, ' ');
    if (value) *value++ = 0;
    else value = "";
#define TEXT(name, field) if (!strcmp(line, name)) { if (strlen(value) < sizeof config.field) { strcpy(config.field, value); puts("ok, not saved yet"); } else puts("too long"); return; }
    TEXT("ssid", ssid) TEXT("password", password) TEXT("ntp", ntp) TEXT("id", id)
    if (!strcmp(line, "port")) {
        if (atoi(value) < 1 || atoi(value) > 65535) puts("expected: port 8461");
        else config.port = (uint16_t)atoi(value), puts("ok, not saved yet");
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
        puts("commands: show | ssid <name> | password <text> | key <64 hex digits> | port <number, 8461 if not set> |\n"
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
    static char id[32];
    static hb_conf conf = {.id = id};
    board_init();                                          /* first: the amplifier off, and the way back from a bad update */
    stdio_init_all();
    watchdog_enable(8000, true);
    bool asked = board_setup_asked();
    if (asked || !complete()) hotspot = setup_start();
    else {
        conf.port = config.port ? config.port : UNIT_PORT;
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
        else {                                             /* waiting for its settings: say so, and blink */
            watchdog_update();
            sleep_ms(10);
            hal_led(hotspot ? HB_LED_BEACON : HB_LED_ERROR, hal_mono_ms() / (hotspot ? 500 : 250) % 2);
            if (hal_mono_ms() - hint > 5000) {
                hint = hal_mono_ms();
                if (hotspot) printf("HamBird transmitter unit: join the Wi-Fi %s and open http://192.168.4.1/ , or type help.\n", setup_name());
                else puts("HamBird transmitter unit: no settings yet and no hotspot. Type help.");
            }
            if (hotspot && setup_given()) {
                sleep_ms(1500);                            /* the page's answer is on its way */
                config_save();
                hal_restart();
            }
            if (asked && complete() && hal_mono_ms() > 600000) hal_restart();      /* nobody came: back to work */
        }
    }
}
