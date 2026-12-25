#include "ota.h"
#include <string.h>
#include "sha256.h"

namespace ota {

static uint32_t be32(const uint8_t *d) {
  return ((uint32_t)d[0] << 24) | ((uint32_t)d[1] << 16) | ((uint32_t)d[2] << 8) | d[3];
}

void Receiver::start(const uint8_t *d, size_t n) {
  if (n != START_LENGTH) return;
  // The START of the running transfer is repeated with every round of the carousel
  if (st == RECEIVING && !memcmp(head, d, sizeof head) && !memcmp(tag, d + 12, TAG_LENGTH)) return;
  if (st == READY) return;               // an image is waiting for the restart
  // A transfer that was rejected is announced again and again: do not wear out the flash
  if (st == FAILED && !memcmp(head, d, sizeof head) && !memcmp(tag, d + 12, TAG_LENGTH)) return;

  memcpy(head, d, sizeof head);
  memcpy(tag, d + 12, TAG_LENGTH);
  target = (uint16_t)((d[8] << 8) | d[9]);
  have = 0;
  count = 0;
  const uint32_t newSize = be32(d);
  const uint8_t frag = d[11];
  if (frag < 8 || frag > FRAGMENT_MAX || frag % 8 != 0 || newSize == 0) return fail(ERR_FORMAT);
  if (newSize > cfg.maxSize) return fail(ERR_TOO_LARGE);
  if ((newSize + frag - 1) / frag > FRAGMENTS_MAX) return fail(ERR_FORMAT);
  if (d[10] != cfg.variant) return fail(ERR_VARIANT);
  if (target <= cfg.version) return fail(ERR_VERSION);     // no return to older firmware
  uint8_t any = 0;
  for (size_t i = 0; cfg.key && i < 32; i++) any |= cfg.key[i];
  if (!any) return fail(ERR_SIGNATURE);
  if (++starts > START_LIMIT) return fail(ERR_TOO_MANY);

  size = newSize;
  crc = be32(d + 4);
  fragment = frag;
  count = (uint16_t)((size + frag - 1) / frag);
  memset(map, 0, sizeof map);
  if (!slot.erase(size)) return fail(ERR_WRITE);
  st = RECEIVING;
  err = ERR_NONE;
}

void Receiver::data(const uint8_t *d, size_t n) {
  if (st != RECEIVING || n < 5) return;
  if ((uint16_t)((d[0] << 8) | d[1]) != (uint16_t)crc) return;      // fragment of another transfer
  const uint16_t index = (uint16_t)((d[2] << 8) | d[3]);
  if (index >= count || (map[index / 8] & (1u << (index % 8)))) return;
  const uint32_t offset = (uint32_t)index * fragment;
  const size_t length = n - 4;
  const size_t expected = size - offset < fragment ? size - offset : fragment;
  if (length != expected) return;

  uint8_t padded[FRAGMENT_MAX];
  memset(padded, 0xFF, sizeof padded);
  memcpy(padded, d + 4, length);
  if (!slot.write(offset, padded, (length + 7) & ~(size_t)7)) return fail(ERR_WRITE);
  if (memcmp(slot.data() + offset, d + 4, length)) return fail(ERR_WRITE);
  map[index / 8] |= (uint8_t)(1u << (index % 8));
  if (++have == count) finish();
}

void Receiver::finish() {
  if (crc32(slot.data(), size) != crc) return fail(ERR_CHECKSUM);
  Hmac mac(cfg.key, 32);
  mac.update(head, sizeof head);
  mac.update(slot.data(), size);
  uint8_t full[32];
  mac.finish(full);
  uint8_t diff = 0;
  for (size_t i = 0; i < TAG_LENGTH; i++) diff |= full[i] ^ tag[i];
  if (diff) return fail(ERR_SIGNATURE);
  if (!slot.markForInstall(size, crc)) return fail(ERR_WRITE);
  st = READY;
}

}
