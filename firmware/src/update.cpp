#include "update.h"
#include "config.h"
#include "flash_pages.h"
#include "layout.h"
#include "ota.h"

static_assert(FLASH_PAGE_SIZE == LAYOUT_PAGE, "page size mismatch");

struct FlashSlot : ota::Slot {
  bool erase(uint32_t size) override {
    return flash::erase(MARK_ADDRESS, 1) && flash::erase(DOWNLOAD_START, (size + LAYOUT_PAGE - 1) / LAYOUT_PAGE);
  }
  bool write(uint32_t offset, const uint8_t *d, size_t n) override { return flash::write(DOWNLOAD_START + offset, d, n); }
  const uint8_t *data() override { return (const uint8_t *)DOWNLOAD_START; }
  bool markForInstall(uint32_t size, uint32_t crc) override {
    const ota::Mark m = ota::mark(size, crc);
    return flash::write(MARK_ADDRESS, (const uint8_t *)&m, sizeof m) && !memcmp((const void *)MARK_ADDRESS, &m, sizeof m);
  }
};

// A double word whose write was interrupted raises an ECC error as NMI when read.
// Acknowledge it; the checksum then rejects the image.
extern "C" void NMI_Handler(void) {
  if (FLASH->ECCR & FLASH_ECCR_ECCD) FLASH->ECCR |= FLASH_ECCR_ECCD;
}

static FlashSlot slot;
static ota::Receiver *rx = nullptr;

namespace update {

void begin(const uint8_t *key) {
  static const ota::Config cfg = {FW_VERSION, HW_VARIANT, IMAGE_MAX, key};
  static ota::Receiver receiver(slot, cfg);
  rx = &receiver;
}
void start(const uint8_t *body, size_t n) { if (rx) rx->start(body, n); }
void data(const uint8_t *body, size_t n) { if (rx) rx->data(body, n); }
bool ready() { return rx && rx->state() == ota::READY; }

}
