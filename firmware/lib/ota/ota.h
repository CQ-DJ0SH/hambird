// Firmware update over the air, independent of the hardware (testable on the computer).
// Derived from the cybersnip update (request and answer over LoRaWAN). A HamBird receiver cannot
// transmit, so here the transmitter repeats all fragments as a carousel and the receiver keeps a
// map of the fragments it already has. The complete image is checked (CRC-32 and HMAC-SHA-256 with
// the update key of the network) before it is marked for installation by the bootloader.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace ota {

// Bodies of the frames protocol::OTA_START and protocol::OTA_DATA (after the two header bytes):
//   START  size(4) crc32(4) version(2) variant(1) fragment size(1) tag(16), big-endian
//   DATA   transfer ID(2) = low half of the CRC-32, index(2), data
constexpr size_t START_LENGTH = 28;
constexpr size_t TAG_LENGTH = 16;
constexpr size_t FRAGMENT_MAX = 96;      // as long as the largest broadcast
constexpr size_t FRAGMENTS_MAX = 2048;

enum State : uint8_t { IDLE = 0, RECEIVING = 1, READY = 2, FAILED = 3 };
enum Error : uint8_t { ERR_NONE = 0, ERR_FORMAT = 1, ERR_TOO_LARGE = 2, ERR_VARIANT = 3, ERR_VERSION = 4, ERR_CHECKSUM = 5,
                       ERR_SIGNATURE = 6, ERR_WRITE = 7, ERR_TOO_MANY = 8 };

constexpr uint32_t START_LIMIT = 8;      // new transfers accepted between two resets (protects the flash)

// Install mark, written behind the download area once an image has been accepted. The bootloader
// copies the image when it finds a valid mark.
struct Mark { uint32_t magic, size, crc, check; };
constexpr uint32_t MARK_MAGIC = 0x48424F54;   // "HBOT"
inline Mark mark(uint32_t size, uint32_t crc) { return {MARK_MAGIC, size, crc, ~(size ^ crc)}; }
inline bool valid(const Mark &m, uint32_t maxSize) {
  return m.magic == MARK_MAGIC && m.size != 0 && m.size <= maxSize && m.check == ~(m.size ^ m.crc);
}

// Download area in flash
struct Slot {
  virtual bool erase(uint32_t size) = 0;                                  // also removes an install mark
  virtual bool write(uint32_t offset, const uint8_t *d, size_t n) = 0;    // n is a multiple of 8
  virtual const uint8_t *data() = 0;
  virtual bool markForInstall(uint32_t size, uint32_t crc) = 0;
};

struct Config {
  uint16_t version;      // running firmware
  uint8_t variant;       // hardware variant of the running firmware
  uint32_t maxSize;
  const uint8_t *key;    // update key, 32 bytes; nullptr or all zero = updates switched off
};

class Receiver {
 public:
  Receiver(Slot &s, const Config &c) : slot(s), cfg(c) {}
  void start(const uint8_t *body, size_t n);
  void data(const uint8_t *body, size_t n);
  State state() const { return st; }
  Error error() const { return err; }
  uint16_t version() const { return target; }
  uint16_t received() const { return have; }
  uint16_t fragments() const { return count; }

 private:
  Slot &slot;
  const Config cfg;
  State st = IDLE;
  Error err = ERR_NONE;
  uint32_t size = 0, crc = 0, starts = 0;
  uint16_t target = 0, count = 0, have = 0;
  uint8_t fragment = 0;
  uint8_t head[12] = {0}, tag[TAG_LENGTH] = {0};
  uint8_t map[FRAGMENTS_MAX / 8] = {0};

  void fail(Error e) { st = FAILED; err = e; }
  void finish();
};

}
