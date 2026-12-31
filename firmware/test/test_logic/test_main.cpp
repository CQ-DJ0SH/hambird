// Logic tests on the computer: pio test -e test
#include <string.h>
#include <vector>
#include <unity.h>
#include "canvas.h"
#include "ota.h"
#include "protocol.h"
#include "screens.h"
#include "sha256.h"
using namespace protocol;

void setUp() {}
void tearDown() {}

// ---- Call signs and frames -------------------------------------------------------------------
void test_callsign_packing() {
  uint8_t p[CALL_BYTES];
  char text[CALL_CHARS + 1];
  TEST_ASSERT_TRUE(packCall("DL1XYZ", p));
  // hambird.de: DL1XYZ is the digit sequence 4 12 28 24 25 26, padded with the end digit 0
  uint64_t v = 0;
  for (unsigned d : {4u, 12u, 28u, 24u, 25u, 26u, 0u, 0u, 0u}) v = v * 38 + d;
  for (size_t i = 0; i < CALL_BYTES; i++) TEST_ASSERT_EQUAL_HEX8((uint8_t)(v >> (8 * (5 - i))), p[i]);
  unpackCall(p, text);
  TEST_ASSERT_EQUAL_STRING("DL1XYZ", text);

  for (const char *c : {"A", "DB2XA/P", "DK0ABC/P", "ZZ9ZZZ/MM", "dl1xyz"}) {
    TEST_ASSERT_TRUE(packCall(c, p));
    unpackCall(p, text);
    TEST_ASSERT_EQUAL_INT(0, strcasecmp(c, text));
  }
  TEST_ASSERT_FALSE(packCall("", p));
  TEST_ASSERT_FALSE(packCall("DL1XYZ/MMM", p));      // ten characters
  TEST_ASSERT_FALSE(packCall("DL1 XYZ", p));
  TEST_ASSERT_FALSE(packCall("DL1-XYZ", p));
  const uint8_t tooLarge[CALL_BYTES] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
  unpackCall(tooLarge, text);
  TEST_ASSERT_EQUAL_STRING("", text);
}

void test_beacon() {
  uint8_t b[16];
  TEST_ASSERT_EQUAL(7, buildBeacon(3, 5, 29876543, ANNOUNCE_CALL | ANNOUNCE_OTA, b));
  Frame f;
  TEST_ASSERT_TRUE(parse(b, 7, f));
  TEST_ASSERT_EQUAL(BEACON, f.type);
  TEST_ASSERT_EQUAL(3, f.sender);
  TEST_ASSERT_EQUAL(5, f.slot);
  TEST_ASSERT_EQUAL_UINT32(29876543, f.minute);
  TEST_ASSERT_EQUAL_HEX8(0x05, f.announce);
  TEST_ASSERT_FALSE(parse(b, 6, f));
  TEST_ASSERT_FALSE(parse(b, 8, f));
  b[0] |= 1;                                         // another protocol version
  TEST_ASSERT_FALSE(parse(b, 7, f));
  TEST_ASSERT_EQUAL(NONE, f.type);
}

void test_call_and_broadcast() {
  uint8_t b[128];
  TEST_ASSERT_EQUAL(14, buildCall(1, 2, "DL1XYZ", "DB0SP", b));
  Frame f;
  TEST_ASSERT_TRUE(parse(b, 14, f));
  TEST_ASSERT_EQUAL(CALL, f.type);
  char text[CALL_CHARS + 1];
  unpackCall(f.target, text); TEST_ASSERT_EQUAL_STRING("DL1XYZ", text);
  unpackCall(f.source, text); TEST_ASSERT_EQUAL_STRING("DB0SP", text);
  TEST_ASSERT_FALSE(parse(b, 13, f));
  TEST_ASSERT_EQUAL(0, buildCall(1, 2, "DL1XYZ", "not a call", b));

  b[0] = BROADCAST << 4; b[1] = 0x10; b[2] = 2;
  packCall("DM2ABC", b + 3); packCall("DO5QRZ", b + 9);
  TEST_ASSERT_TRUE(parse(b, 15, f));
  TEST_ASSERT_EQUAL(2, f.count);
  unpackCall(f.list + CALL_BYTES, text); TEST_ASSERT_EQUAL_STRING("DO5QRZ", text);
  TEST_ASSERT_FALSE(parse(b, 14, f));                // length does not match the count
  b[2] = 0;  TEST_ASSERT_FALSE(parse(b, 3, f));
  b[2] = 17; TEST_ASSERT_FALSE(parse(b, 3 + 17 * 6, f));
  b[0] = IDENT << 4; packCall("DK5XYZ", b + 2);
  TEST_ASSERT_TRUE(parse(b, 8, f));
  TEST_ASSERT_EQUAL(IDENT, f.type);
  unpackCall(f.source, text); TEST_ASSERT_EQUAL_STRING("DK5XYZ", text);
  TEST_ASSERT_FALSE(parse(b, 14, f));
  b[0] = 0x70; TEST_ASSERT_FALSE(parse(b, 15, f));   // unknown type
  TEST_ASSERT_FALSE(parse(b, 1, f));
}

void test_airtime() {
  // hambird.de: beacon about 0.12 s, call about 0.17 s, full broadcast about 0.53 s
  TEST_ASSERT_EQUAL_UINT32(123904, airtimeUs(7));
  TEST_ASSERT_EQUAL_UINT32(164864, airtimeUs(14));
  TEST_ASSERT_UINT32_WITHIN(30000, 530000, airtimeUs(3 + 16 * 6));
}

// ---- Firmware update ---------------------------------------------------------------------------
struct RamSlot : ota::Slot {
  std::vector<uint8_t> mem = std::vector<uint8_t>(8192, 0xFF);
  ota::Mark m = {0, 0, 0, 0};
  int erased = 0;
  bool failWrites = false;
  bool erase(uint32_t size) override {
    if (size > mem.size()) return false;
    std::fill(mem.begin(), mem.end(), 0xFF);
    m = {0, 0, 0, 0};
    erased++;
    return true;
  }
  bool write(uint32_t offset, const uint8_t *d, size_t n) override {
    if (failWrites || n % 8 || offset + n > mem.size()) return false;
    for (size_t i = 0; i < n; i++) mem[offset + i] &= d[i];      // flash can only clear bits
    return true;
  }
  const uint8_t *data() override { return mem.data(); }
  bool markForInstall(uint32_t size, uint32_t crc) override { m = ota::mark(size, crc); return true; }
};

static const uint8_t KEY[32] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32};

struct Sender {
  std::vector<uint8_t> image, start;
  uint8_t fragment;
  uint32_t crc;
  Sender(size_t size, uint16_t version, uint8_t variant, const uint8_t *key, uint8_t frag = 96) : image(size), fragment(frag) {
    for (size_t i = 0; i < size; i++) image[i] = (uint8_t)(i * 31 + (i >> 8) + version);
    crc = ota::crc32(image.data(), size);
    start = {(uint8_t)(size >> 24), (uint8_t)(size >> 16), (uint8_t)(size >> 8), (uint8_t)size,
             (uint8_t)(crc >> 24), (uint8_t)(crc >> 16), (uint8_t)(crc >> 8), (uint8_t)crc,
             (uint8_t)(version >> 8), (uint8_t)version, variant, frag};
    ota::Hmac mac(key, 32);
    mac.update(start.data(), 12);
    mac.update(image.data(), size);
    uint8_t tag[32];
    mac.finish(tag);
    start.insert(start.end(), tag, tag + 16);
  }
  size_t count() const { return (image.size() + fragment - 1) / fragment; }
  std::vector<uint8_t> data(size_t i) const {
    std::vector<uint8_t> d = {(uint8_t)(crc >> 8), (uint8_t)crc, (uint8_t)(i >> 8), (uint8_t)i};
    const size_t from = i * fragment, to = std::min(from + fragment, image.size());
    d.insert(d.end(), image.begin() + from, image.begin() + to);
    return d;
  }
};

void test_ota_complete_transfer() {
  RamSlot slot;
  ota::Receiver rx(slot, {1, 0, 8192, KEY});
  Sender tx(5003, 2, 0, KEY);
  TEST_ASSERT_EQUAL(53, tx.count());
  rx.start(tx.start.data(), tx.start.size());
  TEST_ASSERT_EQUAL(ota::RECEIVING, rx.state());
  // First round: every third fragment is lost, some arrive twice, the order is reversed
  for (size_t i = tx.count(); i-- > 0;) {
    if (i % 3 == 0) continue;
    auto d = tx.data(i);
    rx.data(d.data(), d.size());
    if (i % 5 == 0) rx.data(d.data(), d.size());
  }
  TEST_ASSERT_EQUAL(ota::RECEIVING, rx.state());
  TEST_ASSERT_EQUAL(35, rx.received());
  // Second round with the START repeated: nothing is erased, the gaps are filled
  rx.start(tx.start.data(), tx.start.size());
  TEST_ASSERT_EQUAL(1, slot.erased);
  for (size_t i = 0; i < tx.count(); i++) { auto d = tx.data(i); rx.data(d.data(), d.size()); }
  TEST_ASSERT_EQUAL(ota::READY, rx.state());
  TEST_ASSERT_EQUAL_MEMORY(tx.image.data(), slot.mem.data(), tx.image.size());
  TEST_ASSERT_TRUE(ota::valid(slot.m, 8192));
  TEST_ASSERT_EQUAL_UINT32(5003, slot.m.size);
  TEST_ASSERT_EQUAL_UINT32(tx.crc, slot.m.crc);
  // A further START does not disturb the image that waits for the restart
  Sender newer(100, 3, 0, KEY);
  rx.start(newer.start.data(), newer.start.size());
  TEST_ASSERT_EQUAL(ota::READY, rx.state());
  TEST_ASSERT_EQUAL(1, slot.erased);
}

static ota::Error rejected(const Sender &tx, const ota::Config &cfg, bool send = false, bool corrupt = false) {
  RamSlot slot;
  ota::Receiver rx(slot, cfg);
  rx.start(tx.start.data(), tx.start.size());
  for (size_t i = 0; send && i < tx.count(); i++) {
    auto d = tx.data(i);
    if (corrupt && i == 1) d[10] ^= 1;
    rx.data(d.data(), d.size());
  }
  TEST_ASSERT_FALSE(ota::valid(slot.m, 8192));
  return rx.state() == ota::FAILED ? rx.error() : ota::ERR_NONE;
}

void test_ota_rejections() {
  static const uint8_t zero[32] = {0};
  uint8_t other[32];
  memcpy(other, KEY, 32);
  other[31] ^= 1;
  TEST_ASSERT_EQUAL(ota::ERR_VERSION, rejected(Sender(500, 1, 0, KEY), {1, 0, 8192, KEY}));       // same version
  TEST_ASSERT_EQUAL(ota::ERR_VERSION, rejected(Sender(500, 1, 0, KEY), {2, 0, 8192, KEY}));       // older
  TEST_ASSERT_EQUAL(ota::ERR_VARIANT, rejected(Sender(500, 2, 1, KEY), {1, 0, 8192, KEY}));
  TEST_ASSERT_EQUAL(ota::ERR_TOO_LARGE, rejected(Sender(8200, 2, 0, KEY), {1, 0, 8192, KEY}));
  TEST_ASSERT_EQUAL(ota::ERR_FORMAT, rejected(Sender(500, 2, 0, KEY, 100), {1, 0, 8192, KEY}));   // fragment not 8n, too long
  TEST_ASSERT_EQUAL(ota::ERR_SIGNATURE, rejected(Sender(500, 2, 0, KEY), {1, 0, 8192, zero}));    // updates switched off
  TEST_ASSERT_EQUAL(ota::ERR_SIGNATURE, rejected(Sender(500, 2, 0, KEY), {1, 0, 8192, nullptr}));
  TEST_ASSERT_EQUAL(ota::ERR_SIGNATURE, rejected(Sender(500, 2, 0, other), {1, 0, 8192, KEY}, true));   // foreign key
  TEST_ASSERT_EQUAL(ota::ERR_CHECKSUM, rejected(Sender(500, 2, 0, KEY), {1, 0, 8192, KEY}, true, true));
}

void test_ota_ignores_foreign_and_malformed_data() {
  RamSlot slot;
  ota::Receiver rx(slot, {1, 0, 8192, KEY});
  Sender tx(1000, 2, 0, KEY), foreign(1000, 5, 0, KEY);
  auto d = tx.data(0);
  rx.data(d.data(), d.size());                       // before any START
  TEST_ASSERT_EQUAL(ota::IDLE, rx.state());
  rx.start(tx.start.data(), tx.start.size() - 1);    // wrong length
  TEST_ASSERT_EQUAL(ota::IDLE, rx.state());
  rx.start(tx.start.data(), tx.start.size());
  auto f = foreign.data(0);
  rx.data(f.data(), f.size());                       // other transfer ID
  d = tx.data(3); d.pop_back();
  rx.data(d.data(), d.size());                       // too short
  d = tx.data(0); d[2] = 0x7F;
  rx.data(d.data(), d.size());                       // index out of range
  TEST_ASSERT_EQUAL(0, rx.received());
  TEST_ASSERT_EQUAL(ota::RECEIVING, rx.state());
  // A rejected transfer that is announced again and again does not erase the flash each time
  RamSlot slot2;
  ota::Receiver rx2(slot2, {1, 0, 8192, KEY});
  slot2.failWrites = true;
  rx2.start(tx.start.data(), tx.start.size());
  d = tx.data(0);
  rx2.data(d.data(), d.size());
  TEST_ASSERT_EQUAL(ota::ERR_WRITE, rx2.error());
  for (int i = 0; i < 5; i++) rx2.start(tx.start.data(), tx.start.size());
  TEST_ASSERT_EQUAL(1, slot2.erased);
}

void test_sha256_and_crc() {
  uint8_t out[32];
  ota::Sha256 s;
  s.update((const uint8_t *)"abc", 3);
  s.finish(out);
  const uint8_t abc[4] = {0xBA, 0x78, 0x16, 0xBF};
  TEST_ASSERT_EQUAL_HEX8_ARRAY(abc, out, 4);
  // RFC 4231, test case 2
  ota::Hmac h((const uint8_t *)"Jefe", 4);
  h.update((const uint8_t *)"what do ya want for nothing?", 28);
  h.finish(out);
  const uint8_t jefe[4] = {0x5B, 0xDC, 0xC1, 0x46};
  TEST_ASSERT_EQUAL_HEX8_ARRAY(jefe, out, 4);
  TEST_ASSERT_EQUAL_HEX32(0xCBF43926, ota::crc32((const uint8_t *)"123456789", 9));
}

// ---- Display ----------------------------------------------------------------------------------
void test_canvas() {
  gfx::Canvas c;
  TEST_ASSERT_EQUAL(10000, gfx::Canvas::SIZE);
  TEST_ASSERT_EQUAL_HEX8(0x55, c.data()[0]);         // white
  c.pixel(0, 0, gfx::RED);
  c.pixel(3, 0, gfx::BLACK);
  c.pixel(199, 199, gfx::YELLOW);
  c.pixel(200, 0, gfx::BLACK);                       // outside: ignored
  c.pixel(-1, 5, gfx::BLACK);
  TEST_ASSERT_EQUAL_HEX8(0xD4, c.data()[0]);         // red white white black
  TEST_ASSERT_EQUAL_HEX8(0x56, c.data()[9999]);
  TEST_ASSERT_EQUAL(gfx::RED, c.at(0, 0));
  TEST_ASSERT_EQUAL(5, gfx::Canvas::textWidth("A", 1));
  TEST_ASSERT_EQUAL(34, gfx::Canvas::textWidth("ABC", 2));
  TEST_ASSERT_EQUAL(11, gfx::Canvas::textWidth("\xC3\xB6" "a", 1));     // one umlaut is one character
}

void test_screens_stay_inside() {
  gfx::Canvas c;
  const char *heard[16];
  for (int i = 0; i < 16; i++) heard[i] = "ZZ9ZZZ/MM";
  screens::call(c, {"ZZ9ZZZ/MM", 1439, "ZZ9ZZZ/MM", heard, 16});
  // The longest call sign must not touch the edges of its band
  for (int y = 52; y < 104; y++) {
    TEST_ASSERT_EQUAL(gfx::WHITE, c.at(0, y));
    TEST_ASSERT_EQUAL(gfx::WHITE, c.at(199, y));
  }
  const char *lines[screens::CONTACT_LINES] = {"A line of 23 characters", nullptr, "", "x", "y"};
  screens::contact(c, "ZZ9ZZZ/MM", lines);
  screens::start(c, "?", 65535, "nicht eingerichtet");
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_callsign_packing);
  RUN_TEST(test_beacon);
  RUN_TEST(test_call_and_broadcast);
  RUN_TEST(test_airtime);
  RUN_TEST(test_ota_complete_transfer);
  RUN_TEST(test_ota_rejections);
  RUN_TEST(test_ota_ignores_foreign_and_malformed_data);
  RUN_TEST(test_sha256_and_crc);
  RUN_TEST(test_canvas);
  RUN_TEST(test_screens_stay_inside);
  return UNITY_END();
}
