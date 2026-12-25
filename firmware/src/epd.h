// 1.54" four-colour e-ink panel, 200 x 200, controller JD79660 (Good Display GDEM0154F51H).
// The panel is powered only while it refreshes (Q3); the image stays without power.
#pragma once
#include <Arduino.h>

namespace epd {

void begin();
// Powers the panel, sends a frame of gfx::Canvas::SIZE bytes and starts the refresh.
// Returns false if the panel does not answer. The refresh takes about 20 s; call poll() meanwhile.
bool show(const uint8_t *frame);
bool refreshing();
// Switches the panel off once the refresh has ended. Returns true while it is still refreshing.
bool poll();

}
