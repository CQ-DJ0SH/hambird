// Firmware update over the air: download area in flash, see lib/ota
#pragma once
#include <Arduino.h>

namespace update {
void begin(const uint8_t *key);               // update key from the settings or nullptr
void start(const uint8_t *body, size_t n);    // body of a protocol::OTA_START frame
void data(const uint8_t *body, size_t n);     // body of a protocol::OTA_DATA frame
bool ready();                                 // an image has been accepted and waits for the restart
}
