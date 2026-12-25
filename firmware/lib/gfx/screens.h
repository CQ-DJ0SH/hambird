// The three screens of the receiver, drawn into a Canvas. Independent of the hardware.
#pragma once
#include "canvas.h"

namespace screens {

constexpr int HEARD_MAX = 16;
constexpr int CONTACT_LINES = 5;

struct Call {
  const char *source;          // relay or calling station
  uint32_t minute;             // minutes since 1970-01-01 UTC, 0 = unknown
  const char *target;          // the call sign that was called
  const char *const *heard;    // last heard, newest first
  int heardCount;
};

void call(gfx::Canvas &c, const Call &d);
// Shown at the push of the Contact button: who owns this key ring
void contact(gfx::Canvas &c, const char *callsign, const char *const lines[CONTACT_LINES]);
// After power-on. status is a short line such as "suche Beacon"
void start(gfx::Canvas &c, const char *callsign, unsigned version, const char *status);

}
