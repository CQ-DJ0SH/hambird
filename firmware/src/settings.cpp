#include "settings.h"
#include "layout.h"
#include "sha256.h"

namespace settings {

const Data *get() {
  const Data *d = (const Data *)SETTINGS_ADDRESS;
  if (d->magic != 0x31534248) return nullptr;                    // "HBS1", little-endian
  if (ota::crc32((const uint8_t *)d, offsetof(Data, crc)) != d->crc) return nullptr;
  if (d->callsign[sizeof d->callsign - 1] != 0) return nullptr;
  return d;
}

}
