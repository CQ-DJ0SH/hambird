/* Runs the unit on a desk, for a HamBird server to call:
 *     hambird-unit-host <port> <key in hex> [SWR] [temperature]
 * In the dashboard the unit's address is then 127.0.0.1:<port>. Nothing is transmitted. With HAMBIRD_SIM_DIR set, the unit's files are kept in that folder, so a firmware
 * update can be followed over the restart: the program ends where a Pico would restart.
 *     hambird-unit-host setup <port>
 * shows the page of the unit's hotspot at http://127.0.0.1:<port>/ instead, and says what it would keep. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <arpa/inet.h>
#include <sys/socket.h>
#include <unistd.h>
#include "../core/hb.h"

void hal_host_init(const char *folder, float swr, float temp);

static int setup_page(int port) {
    static char req[HB_SETUP_REQUEST], resp[HB_SETUP_RESPONSE];
    struct sockaddr_in at = {.sin_family = AF_INET, .sin_port = htons((uint16_t)port), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    int waiting = socket(AF_INET, SOCK_STREAM, 0), yes = 1;
    setsockopt(waiting, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof yes);
    if (waiting < 0 || bind(waiting, (struct sockaddr *)&at, sizeof at) || listen(waiting, 4)) return perror("listen"), 1;
    setvbuf(stdout, NULL, _IOLBF, 0);
    char home[40];
    snprintf(home, sizeof home, "127.0.0.1:%d", port);
    printf("set-up page at http://%s/\n", home);
    for (bool key_set = false;;) {
        int c = accept(waiting, NULL, NULL), n = 0, full = 0, len = 0;
        hb_setup got;
        if (c < 0) continue;
        while (!(full = hb_setup_complete(req, n)) && n < (int)sizeof req - 1) {
            ssize_t r = read(c, req + n, sizeof req - 1 - (size_t)n);
            if (r <= 0) break;
            n += (int)r;
        }
        if (full > 0 && hb_setup_answer(req, full, "HamBird-Unit-SIM0", home, key_set, &got, resp, sizeof resp, &len)) {
            printf("would keep: ssid \"%s\", password %s, key %s\n", got.ssid, got.password[0] ? "given" : "none", got.key[0] ? "given" : "as it is");
            key_set = true;
        }
        if (len > 0 && write(c, resp, (size_t)len) < 0) perror("write");
        close(c);
    }
}

int main(int argc, char **argv) {
    if (argc == 3 && !strcmp(argv[1], "setup")) return setup_page(atoi(argv[2]));
    hb_conf conf = {.port = argc > 1 ? atoi(argv[1]) : 0, .id = "sim-c"};
    if (argc < 3 || conf.port < 1 || conf.port > 65535 || strlen(argv[2]) != 64 || hb_unhex(argv[2], 64, conf.key) != 32) {
        fprintf(stderr, "usage: %s <port> <key: 64 hex digits> [SWR] [temperature]\n", argv[0]);
        return 2;
    }
    hal_host_init(getenv("HAMBIRD_SIM_DIR"), argc > 3 ? (float)atof(argv[3]) : 0, argc > 4 ? (float)atof(argv[4]) : 0);
    setvbuf(stdout, NULL, _IOLBF, 0);
    printf("HamBird unit %s, %s\n", HB_VERSION, hal_reset_cause());
    hb_unit_init(&conf);
    for (;;) hb_unit_step();
}
