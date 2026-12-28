/* A radio chip that is not there: answers the bus like an SX1268 and reports a frame as sent after its time
 * on air. For the desk (host/) and the tests. */
#include <string.h>
#include "../core/hb.h"
#include "fake.h"

struct fake_radio fake_radio;
static int sf = 9, cr = 5, preamble = 8, length;
static long bw = 125000;
static int64_t done_at;
static bool sending, done;

bool hal_spi(const uint8_t *tx, uint8_t *rx, int n) {
    static const long widths[] = {7800, 15600, 31250, 62500, 125000, 250000, 500000, 0, 10400, 20800, 41700};
    memset(rx, 0, (size_t)n);
    if (fake_radio.dead) return false;
    switch (tx[0]) {
    case 0xC0: rx[1] = 0x22; break;                        /* standby */
    case 0x8B: sf = tx[1]; bw = widths[tx[2] <= 10 ? tx[2] : 4]; cr = tx[3] + 4; break;
    case 0x8C: preamble = tx[1] << 8 | tx[2]; length = tx[4]; break;
    case 0x0E:
        fake_radio.last_n = n - 2;
        memcpy(fake_radio.last, tx + 2, (size_t)(n - 2));
        break;
    case 0x83:
        sending = true;
        done = false;
        done_at = hal_mono_ms() + hb_airtime_ms(length, sf, (int)bw, cr, preamble);
        fake_radio.frames++;
        fake_radio.level_at_start = fake_radio.level;
        break;
    case 0x12:
        if (sending && hal_mono_ms() >= done_at) sending = false, done = true;
        rx[3] = done ? 1 : 0;
        break;
    case 0x02: done = false; break;
    case 0x80: sending = false; break;
    default: break;
    }
    return true;
}

void hal_radio_reset(void) { sending = done = false; }
void hal_radio_switch(bool tx, bool rx) { fake_radio.tx = tx; (void)rx; }
