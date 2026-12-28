/* Runs the unit on a desk against a HamBird server:
 *     hambird-unit-host ws://127.0.0.1:8460/ws/transmitter <key in hex> [SWR] [temperature]
 * Nothing is transmitted. With HAMBIRD_SIM_DIR set, the unit's files are kept in that folder, so a firmware
 * update can be followed over the restart: the program ends where a Pico would restart. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../core/hb.h"

void hal_host_init(const char *folder, float swr, float temp);

int main(int argc, char **argv) {
    static char host[128], path[128] = "/";
    hb_conf conf = {.host = host, .port = 80, .path = path, .id = "sim-c"};
    const char *url = argc > 1 ? argv[1] : "", *slash, *colon;
    if (argc < 3 || strncmp(url, "ws://", 5) || strlen(argv[2]) != 64 || hb_unhex(argv[2], 64, conf.key) != 32) {
        fprintf(stderr, "usage: %s ws://host:port/path <key: 64 hex digits> [SWR] [temperature]\n", argv[0]);
        return 2;
    }
    url += 5;
    slash = strchr(url, '/');
    if (slash) snprintf(path, sizeof path, "%s", slash);
    snprintf(host, sizeof host, "%.*s", (int)(slash ? slash - url : (long)strlen(url)), url);
    if ((colon = strchr(host, ':'))) {
        conf.port = atoi(colon + 1);
        host[colon - host] = 0;
    }
    hal_host_init(getenv("HAMBIRD_SIM_DIR"), argc > 3 ? (float)atof(argv[3]) : 0, argc > 4 ? (float)atof(argv[4]) : 0);
    setvbuf(stdout, NULL, _IOLBF, 0);
    printf("HamBird unit %s, %s\n", HB_VERSION, hal_reset_cause());
    hb_unit_init(&conf);
    for (;;) hb_unit_step();
}
