// Receive-only use of the sub-GHz radio inside the STM32WLE5
#pragma once
#include <Arduino.h>

namespace radio {

bool begin(uint8_t netId);
// Listens for one frame. timeoutMs runs until a frame header has been detected, 0 = no limit
// (then only untilTick or *abort, set by an interrupt routine together with lowpower::wake, ends
// the call). Returns the length of a frame with a valid CRC, 0 otherwise. endTick receives the
// RTC tick at which the reception ended.
size_t receive(uint8_t *buf, size_t max, uint32_t timeoutMs, uint32_t untilTick, volatile bool *abort, uint32_t *endTick);
void sleep();

}
