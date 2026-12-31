#include "protocol.h"
#include <string.h>

namespace protocol {

// Digits: 0 = end, 1-26 = A-Z, 27-36 = 0-9, 37 = '/'. The first character is the most significant
// digit of a nine-digit number, so DL1XYZ packs to the digits 4 12 28 24 25 26 0 0 0.
static int digit(char c) {
  if (c >= 'a' && c <= 'z') c = (char)(c - 32);
  if (c >= 'A' && c <= 'Z') return c - 'A' + 1;
  if (c >= '0' && c <= '9') return c - '0' + 27;
  if (c == '/') return 37;
  return -1;
}
static char letter(unsigned d) {
  if (d >= 1 && d <= 26) return (char)('A' + d - 1);
  if (d >= 27 && d <= 36) return (char)('0' + d - 27);
  return d == 37 ? '/' : '\0';
}

bool packCall(const char *text, uint8_t out[CALL_BYTES]) {
  const size_t n = strlen(text);
  if (n == 0 || n > CALL_CHARS) return false;
  uint64_t v = 0;
  for (size_t i = 0; i < CALL_CHARS; i++) {
    int d = 0;
    if (i < n && (d = digit(text[i])) < 0) return false;
    v = v * 38 + (uint64_t)d;
  }
  for (size_t i = 0; i < CALL_BYTES; i++) out[i] = (uint8_t)(v >> (8 * (CALL_BYTES - 1 - i)));
  return true;
}

void unpackCall(const uint8_t in[CALL_BYTES], char out[CALL_CHARS + 1]) {
  uint64_t v = 0;
  for (size_t i = 0; i < CALL_BYTES; i++) v = (v << 8) | in[i];
  for (size_t i = CALL_CHARS; i-- > 0;) { out[i] = letter((unsigned)(v % 38)); v /= 38; }
  out[CALL_CHARS] = '\0';
  if (v) out[0] = '\0';               // not a nine-digit base-38 number
}

bool parse(const uint8_t *d, size_t n, Frame &f) {
  f = Frame();
  if (n < 2 || (d[0] & 0x0F) != VERSION) return false;
  const Type t = (Type)(d[0] >> 4);
  f.sender = d[1] >> 4;
  f.slot = d[1] & 0x0F;
  switch (t) {
    case BEACON:
      if (n != 7) return false;
      f.minute = ((uint32_t)d[2] << 24) | ((uint32_t)d[3] << 16) | ((uint32_t)d[4] << 8) | d[5];
      f.announce = d[6];
      break;
    case CALL:
      if (n != 2 + 2 * CALL_BYTES) return false;
      memcpy(f.target, d + 2, CALL_BYTES);
      memcpy(f.source, d + 2 + CALL_BYTES, CALL_BYTES);
      break;
    case BROADCAST:
      if (n < 3 || d[2] < 1 || d[2] > LIST_MAX || n != 3 + (size_t)d[2] * CALL_BYTES) return false;
      f.count = d[2];
      f.list = d + 3;
      break;
    case IDENT:                       // not announced by the beacon and last in the slot: nobody has to wait for it
      if (n != 2 + CALL_BYTES) return false;
      memcpy(f.source, d + 2, CALL_BYTES);
      break;
    case OTA_START:
    case OTA_DATA:
      f.body = d + 2;
      f.bodyLength = n - 2;
      break;
    default: return false;
  }
  f.type = t;
  return true;
}

uint32_t airtimeUs(size_t n, unsigned sf, uint32_t bwHz, unsigned cr, unsigned preamble) {
  const int32_t bits = 8 * (int32_t)n - 4 * (int32_t)sf + 28 + 16;
  const int32_t per = 4 * (int32_t)sf;
  const int32_t blocks = bits > 0 ? (bits + per - 1) / per : 0;
  // preamble + 4.25 symbols of sync, 8 symbols of header, then the coded payload; in quarter symbols
  const uint64_t quarters = 4ull * preamble + 17 + 32 + 4ull * (uint64_t)blocks * cr;
  return (uint32_t)(quarters * (1ull << sf) * 250000ull / bwHz);
}

static size_t head(Type t, uint8_t sender, uint8_t slot, uint8_t *out) {
  out[0] = (uint8_t)((t << 4) | VERSION);
  out[1] = (uint8_t)((sender << 4) | (slot & 0x0F));
  return 2;
}

size_t buildBeacon(uint8_t sender, uint8_t slot, uint32_t minute, uint8_t announce, uint8_t *out) {
  head(BEACON, sender, slot, out);
  out[2] = (uint8_t)(minute >> 24); out[3] = (uint8_t)(minute >> 16);
  out[4] = (uint8_t)(minute >> 8);  out[5] = (uint8_t)minute;
  out[6] = announce;
  return 7;
}

size_t buildCall(uint8_t sender, uint8_t slot, const char *target, const char *source, uint8_t *out) {
  head(CALL, sender, slot, out);
  if (!packCall(target, out + 2) || !packCall(source, out + 2 + CALL_BYTES)) return 0;
  return 2 + 2 * CALL_BYTES;
}

}
