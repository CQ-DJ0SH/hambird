// Command sequence after the Good Display example for the GDEM0154F51H as used in GxEPD2
// (GxEPD2_154c_GDEM0154F51H). Pixel format: 2 bits, 00 black, 01 white, 10 yellow, 11 red.
#include "epd.h"
#include "canvas.h"
#include "config.h"
#include "pins.h"

static bool active = false;
static uint32_t started = 0;

// Bit-banged SPI, mode 0, MSB first: 10 KB per image do not justify a peripheral that would
// have to be switched off again for Stop 2.
static void transfer(uint8_t b) {
  for (int i = 0; i < 8; i++) {
    digitalWriteFast(digitalPinToPinName(PIN_EPD_MOSI), (b & 0x80) ? HIGH : LOW);
    digitalWriteFast(digitalPinToPinName(PIN_EPD_SCK), HIGH);
    b <<= 1;
    digitalWriteFast(digitalPinToPinName(PIN_EPD_SCK), LOW);
  }
}
static void command(uint8_t c) {
  digitalWrite(PIN_EPD_DC, LOW);
  digitalWrite(PIN_EPD_CS, LOW);
  transfer(c);
  digitalWrite(PIN_EPD_CS, HIGH);
  digitalWrite(PIN_EPD_DC, HIGH);
}
static void data(uint8_t d) {
  digitalWrite(PIN_EPD_CS, LOW);
  transfer(d);
  digitalWrite(PIN_EPD_CS, HIGH);
}
static void command(uint8_t c, std::initializer_list<uint8_t> args) {
  command(c);
  for (uint8_t a : args) data(a);
}
static bool waitReady(uint32_t ms) {
  const uint32_t t = millis();
  while (digitalRead(PIN_EPD_BUSY) == LOW) {
    if (millis() - t > ms) return false;
    delay(1);
  }
  return true;
}

// With the supply off, no pin may feed the panel through its protection diodes
static void pinsOff() {
  for (uint32_t p : {PIN_EPD_MOSI, PIN_EPD_SCK, PIN_EPD_CS, PIN_EPD_DC, PIN_EPD_RST}) {
    digitalWrite(p, LOW);
    pinMode(p, OUTPUT);
  }
  pinMode(PIN_EPD_BUSY, INPUT_PULLDOWN);
  digitalWrite(PIN_EPD_PWR, HIGH);
  active = false;
}

namespace epd {

void begin() {
  digitalWrite(PIN_EPD_PWR, HIGH);
  pinMode(PIN_EPD_PWR, OUTPUT);
  pinsOff();
}

bool show(const uint8_t *frame) {
  if (active) return false;
  digitalWrite(PIN_EPD_PWR, LOW);
  delay(10);
  pinMode(PIN_EPD_BUSY, INPUT);
  digitalWrite(PIN_EPD_CS, HIGH);
  digitalWrite(PIN_EPD_DC, HIGH);
  digitalWrite(PIN_EPD_RST, HIGH); delay(20);
  digitalWrite(PIN_EPD_RST, LOW);  delay(2);
  digitalWrite(PIN_EPD_RST, HIGH); delay(20);
  if (!waitReady(500)) { pinsOff(); return false; }

  command(0x4D, {0x78});
  command(0x00, {0x0F, 0x29});                                  // panel setting
  command(0x06, {0x0D, 0x12, 0x30, 0x20, 0x19, 0x2A, 0x22});    // booster soft start
  command(0x50, {0x37});                                        // VCOM and data interval
  command(0x61, {0, gfx::WIDTH, 0, gfx::HEIGHT});               // resolution
  command(0xE9, {0x01});
  command(0x30, {0x08});                                        // PLL
#if EPD_FAST
  command(0xE0, {0x02});
  command(0xE6, {0x5D});
  command(0xA5, {0x00});
  if (!waitReady(500)) { pinsOff(); return false; }
#endif
  command(0x04);                                                // power on
  if (!waitReady(500)) { pinsOff(); return false; }

  command(0x10);
  digitalWrite(PIN_EPD_CS, LOW);
  for (size_t i = 0; i < gfx::Canvas::SIZE; i++) transfer(frame[i]);
  digitalWrite(PIN_EPD_CS, HIGH);

  command(0x50, {0x37});
  command(0x12, {0x00});                                        // refresh
  delay(2);
  active = true;
  started = millis();
  return true;
}

bool refreshing() { return active; }

bool poll() {
  if (!active) return false;
  if (digitalRead(PIN_EPD_BUSY) == LOW && millis() - started < EPD_REFRESH_MAX_S * 1000UL) return true;
  command(0x02, {0x00});                                        // power off
  waitReady(500);
  command(0x07, {0xA5});                                        // deep sleep
  pinsOff();
  return false;
}

}
