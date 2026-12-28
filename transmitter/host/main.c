/* Runs the unit on a desk, for a HamBird server to call:
 *     hambird-unit-host <port> <key in hex> [SWR] [temperature]
 * In the dashboard the unit's address is then 127.0.0.1:<port>. Nothing is transmitted. With HAMBIRD_SIM_DIR set, the unit's files are kept in that folder, so a firmware
 * update can be followed over the restart: the program ends where a Pico would restart. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../core/hb.h"

void hal_host_init(const char *folder, float swr, float temp);

int main(int argc, char **argv) {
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
