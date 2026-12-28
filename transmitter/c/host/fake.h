#ifndef FAKE_H
#define FAKE_H
#include <stdbool.h>
#include <stdint.h>
struct fake_radio {
    bool dead, tx;
    int frames, last_n, level, level_at_start;             /* level: what hal_pa was told last */
    uint8_t last[256];
};
extern struct fake_radio fake_radio;
#endif
