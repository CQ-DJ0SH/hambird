// Personal data of the receiver: written once over SWD (tools/make_settings.py), never part of a
// firmware image. Updates travel unencrypted over the air, so the update key must not be in them.
#pragma once
#include <Arduino.h>

namespace settings {

struct Data {
  uint32_t magic;            // "HBS1"
  char callsign[10];         // zero-terminated, upper case
  uint8_t netId;             // LoRa sync word, 0 = default from config.h
  uint8_t reserved;
  char contact[5][24];       // zero-terminated lines for the Contact screen, UTF-8
  uint8_t updateKey[32];     // all zero = no updates over the air
  uint32_t crc;              // CRC-32 over everything before it
};
static_assert(sizeof(Data) == 172, "the layout is shared with tools/make_settings.py");

// nullptr if the device has not been set up
const Data *get();

}
