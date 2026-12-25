// Stop 2 with RTC wake-up and the time base of the receiver. The Arduino clock millis() stays
// correct during sleep. Derived from the cybersnip firmware.
#pragma once
#include <Arduino.h>

namespace lowpower {

constexpr uint32_t TICKS_PER_S = 4096;                 // 32768 Hz / 8
constexpr uint32_t ticks(uint32_t ms) { return (uint32_t)((uint64_t)ms * TICKS_PER_S / 1000); }

// Set by interrupt routines (radio, button) to end sleepUntil() early
extern volatile bool wake;

void begin();
uint32_t now();                                        // RTC ticks, wraps after about 12 days
// Sleeps until the tick count is reached or wake is set. Returns true if the time was reached.
bool sleepUntil(uint32_t tick);
inline bool sleepFor(uint32_t ms) { return sleepUntil(now() + ticks(ms)); }
// Pause with the CPU halted but timers running (buzzer)
void idleFor(uint32_t ms);
uint32_t batteryMillivolts();

}
