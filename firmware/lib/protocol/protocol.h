// HamBird air protocol (draft v0.9 on hambird.de), independent of the hardware.
// Payload of a LoRa frame; the net ID is the LoRa sync word and the CRC-16 comes from the LoRa PHY.
//   byte 0  message type << 4 | protocol version
//   byte 1  sender ID << 4 | time slot (the minute has 16 slots of 3.75 s)
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace protocol {

constexpr uint8_t VERSION = 0;
constexpr uint32_t SLOT_MS = 3750;
constexpr size_t CALL_BYTES = 6;      // call sign, up to 9 characters packed base-38
constexpr size_t CALL_CHARS = 9;
constexpr size_t LIST_MAX = 16;       // call signs in a broadcast

enum Type : uint8_t { NONE = 0, BEACON = 1, CALL = 2, BROADCAST = 3, OTA_START = 4, OTA_DATA = 5, IDENT = 6 };

// Announce byte of the beacon: what else follows in this minute. Bits 0 and 1 follow the site's
// description; bit 2 is this firmware's proposal for updates over the air.
constexpr uint8_t ANNOUNCE_CALL = 0x01, ANNOUNCE_BROADCAST = 0x02, ANNOUNCE_OTA = 0x04;

struct Frame {
  Type type = NONE;
  uint8_t sender = 0, slot = 0;
  uint32_t minute = 0;                // BEACON: minutes since 1970-01-01 00:00 UTC
  uint8_t announce = 0;               // BEACON
  uint8_t target[CALL_BYTES] = {0};   // CALL
  uint8_t source[CALL_BYTES] = {0};   // CALL; IDENT: the call sign of the transmitter's station
  uint8_t count = 0;                  // BROADCAST
  const uint8_t *list = nullptr;      // BROADCAST: count * CALL_BYTES, points into the frame
  const uint8_t *body = nullptr;      // OTA_START, OTA_DATA: bytes after the two header bytes
  size_t bodyLength = 0;
};

// Returns false for anything that is not a well-formed frame of this protocol version.
bool parse(const uint8_t *d, size_t n, Frame &f);

// Call signs: A-Z, 0-9 and '/', at most 9 characters. Lower case is accepted.
bool packCall(const char *text, uint8_t out[CALL_BYTES]);
void unpackCall(const uint8_t in[CALL_BYTES], char out[CALL_CHARS + 1]);

// Time on air of a frame with n payload bytes in microseconds (explicit header, CRC on)
uint32_t airtimeUs(size_t n, unsigned sf = 9, uint32_t bwHz = 125000, unsigned cr = 5, unsigned preamble = 8);

// Builders, used by the tests and as the reference for the transmitter
size_t buildBeacon(uint8_t sender, uint8_t slot, uint32_t minute, uint8_t announce, uint8_t *out);
size_t buildCall(uint8_t sender, uint8_t slot, const char *target, const char *source, uint8_t *out);

}
