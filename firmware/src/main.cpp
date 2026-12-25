// HamBird receiver: sleeps, opens the radio once a minute for the beacon of its transmitter,
// follows announced frames (call, broadcast, firmware) and shows calls on the e-ink display.
#include <Arduino.h>
#include "canvas.h"
#include "config.h"
#include "epd.h"
#include "lowpower.h"
#include "pins.h"
#include "protocol.h"
#include "radio.h"
#include "screens.h"
#include "settings.h"
#include "update.h"

using lowpower::now;
using lowpower::ticks;

static constexpr uint32_t MINUTE = 60 * lowpower::TICKS_PER_S;
static constexpr uint32_t BEACON_AIR = (uint32_t)(123904ull * lowpower::TICKS_PER_S / 1000000);   // 7 bytes at SF9/125 kHz
static constexpr uint32_t RADIO_LEAD_MS = 10;        // crystal start and commands before the radio listens
static constexpr uint32_t HEADER_MS = 95;            // preamble, sync and header at SF9/125 kHz

static inline bool reached(uint32_t tick) { return (int32_t)(tick - now()) <= 0; }

// ---- State ---------------------------------------------------------------------------------
static const settings::Data *cfg = nullptr;
static char myCall[protocol::CALL_CHARS + 1] = "?";
static uint8_t myPacked[protocol::CALL_BYTES] = {0};

static bool synced = false;
static uint8_t sender = 0;
static uint32_t beaconTick = 0;      // expected start of the next beacon
static uint32_t utcMinute = 0;       // minute that beacon will carry
static unsigned missed = 0;
static bool firstSearch = true;      // the search right after power-on is longer

static char heard[protocol::LIST_MAX][protocol::CALL_CHARS + 1];
static const char *heardList[protocol::LIST_MAX];
static int heardCount = 0;

static char callSource[protocol::CALL_CHARS + 1] = "";
static uint8_t callSourcePacked[protocol::CALL_BYTES] = {0};
static uint32_t callMinute = 0;
static bool haveCall = false;

enum Screen : uint8_t { SCREEN_START, SCREEN_CALL, SCREEN_CONTACT };
static Screen wanted = SCREEN_START;
static const char *startStatus = "";
static bool dirty = false;
static gfx::Canvas canvas;

static volatile bool button = false;
static uint32_t buttonAt = 0;
static uint32_t nextLed = 0;

static void onButton() { button = true; lowpower::wake = true; }

// ---- Display, LED, buzzer --------------------------------------------------------------------
static void draw() {
  switch (wanted) {
    case SCREEN_CALL: {
      const screens::Call c = {callSource, callMinute, myCall, heardList, heardCount};
      screens::call(canvas, c);
      break;
    }
    case SCREEN_CONTACT: {
      const char *lines[screens::CONTACT_LINES] = {nullptr};
      for (int i = 0; cfg && i < screens::CONTACT_LINES; i++) lines[i] = cfg->contact[i];
      screens::contact(canvas, myCall, lines);
      break;
    }
    default: screens::start(canvas, myCall, FW_VERSION, startStatus);
  }
}

static void show(Screen s) { wanted = s; dirty = true; }

static void beep() {
  HardwareTimer timer(TIM2);
  timer.setMode(1, TIMER_OUTPUT_COMPARE_PWM1, PIN_BUZZER_A);
  timer.setMode(2, TIMER_OUTPUT_COMPARE_PWM2, PIN_BUZZER_B);    // inverted: the piezo sees twice the swing
  timer.setOverflow(BUZZER_HZ, HERTZ_FORMAT);
  timer.setCaptureCompare(1, 50, PERCENT_COMPARE_FORMAT);
  timer.setCaptureCompare(2, 50, PERCENT_COMPARE_FORMAT);
  for (int i = 0; i < BEEPS; i++) {
    timer.resume();
    lowpower::idleFor(BEEP_MS);
    timer.pause();
    lowpower::idleFor(BEEP_MS);
  }
  timer.timerHandleDeinit();
  pinMode(PIN_BUZZER_A, INPUT_ANALOG);
  pinMode(PIN_BUZZER_B, INPUT_ANALOG);
}

// Everything that has to happen besides the radio. Called before every sleep.
static void service() {
  if (button) {
    button = false;
    if (millis() - buttonAt > 400) {                 // debounce
      buttonAt = millis();
      show(wanted == SCREEN_CONTACT ? (haveCall ? SCREEN_CALL : SCREEN_START) : SCREEN_CONTACT);
    }
  }
  if (epd::refreshing()) epd::poll();
  if (dirty && !epd::refreshing()) {
    draw();
    if (epd::show(canvas.data())) dirty = false;
    else dirty = false;                              // no panel: do not try again every 250 ms
  }
#if LED_FLASH_S
  if (reached(nextLed)) {
    digitalWrite(PIN_LED, LOW);
    delay(LED_FLASH_MS);
    digitalWrite(PIN_LED, HIGH);
    nextLed = now() + LED_FLASH_S * lowpower::TICKS_PER_S;
  }
#endif
  // A new firmware waits in the download area: the bootloader installs it after the reset
  if (update::ready() && !epd::refreshing()) NVIC_SystemReset();
}

static void waitUntil(uint32_t target) {
  while (!reached(target)) {
    service();
    uint32_t t = target;
#if LED_FLASH_S
    if ((int32_t)(nextLed - t) < 0) t = nextLed;
#endif
    if (epd::refreshing() && (int32_t)(now() + ticks(250) - t) < 0) t = now() + ticks(250);
    lowpower::wake = false;
    if (button) continue;
    lowpower::sleepUntil(t);
  }
}

// ---- Frames ------------------------------------------------------------------------------------
static void onCall(const protocol::Frame &f) {
  if (memcmp(f.target, myPacked, protocol::CALL_BYTES) != 0) return;
  // The transmitter repeats a call in the following minutes instead of waiting for a receipt
  if (haveCall && !memcmp(f.source, callSourcePacked, protocol::CALL_BYTES) && utcMinute - callMinute < CALL_REPEAT_MIN) return;
  memcpy(callSourcePacked, f.source, protocol::CALL_BYTES);
  protocol::unpackCall(f.source, callSource);
  callMinute = utcMinute;
  haveCall = true;
  show(SCREEN_CALL);
  beep();
}

static void onBroadcast(const protocol::Frame &f) {
  heardCount = f.count;
  for (int i = 0; i < heardCount; i++) {
    protocol::unpackCall(f.list + i * protocol::CALL_BYTES, heard[i]);
    heardList[i] = heard[i];
  }
}

static void onBeacon(const protocol::Frame &f, uint32_t endTick) {
  synced = true;
  sender = f.sender;
  missed = 0;
  beaconTick = endTick - BEACON_AIR + MINUTE;
  utcMinute = f.minute + 1;
}

// Listens to what the beacon announced until the channel has been quiet for a while
static void follow(uint8_t announce) {
  bool firmware = (announce & protocol::ANNOUNCE_OTA) && cfg && lowpower::batteryMillivolts() >= UPDATE_MIN_MV;
  if (!firmware && !(announce & (protocol::ANNOUNCE_CALL | protocol::ANNOUNCE_BROADCAST))) return;
  const uint32_t limit = now() + FOLLOW_MAX_S * lowpower::TICKS_PER_S;
  uint8_t buf[128];
  while (!reached(limit)) {
    const size_t n = radio::receive(buf, sizeof buf, FOLLOW_QUIET_MS, now() + ticks(FOLLOW_QUIET_MS + 800), nullptr, nullptr);
    protocol::Frame f;
    if (n == 0) break;
    if (!protocol::parse(buf, n, f) || f.sender != sender) continue;
    switch (f.type) {
      case protocol::CALL: onCall(f); break;
      case protocol::BROADCAST: onBroadcast(f); break;
      case protocol::OTA_START: if (firmware) update::start(f.body, f.bodyLength); break;
      case protocol::OTA_DATA: if (firmware) update::data(f.body, f.bodyLength); break;
      default: break;
    }
  }
}

// One receive window around the expected beacon. "missed" counts the minutes since the last beacon:
// the window grows with it, and fewer minutes are tried (every one, then every fifth, after an hour
// every tenth). After 10 hours without a beacon the raster is given up and search() takes over.
static void window() {
  if (missed >= WINDOW_LOST_UNTIL) { synced = false; return; }
  const uint32_t guard = WINDOW_GUARD_MS + (uint32_t)WINDOW_GUARD_STEP * missed;
  waitUntil(beaconTick - ticks(guard + RADIO_LEAD_MS));
  const uint32_t deadline = beaconTick + ticks(guard + HEADER_MS);
  uint8_t buf[128];
  // A wide window may catch other frames first: keep listening until the beacon or the deadline
  while (!reached(deadline)) {
    uint32_t ms = (uint32_t)((uint64_t)(deadline - now()) * 1000 / lowpower::TICKS_PER_S);
    if (ms == 0) ms = 1;
    uint32_t end = 0;
    const size_t n = radio::receive(buf, sizeof buf, ms, deadline + ticks(300), nullptr, &end);
    protocol::Frame f;
    if (n && protocol::parse(buf, n, f) && f.type == protocol::BEACON && f.sender == sender) {
      onBeacon(f, end);
      follow(f.announce);
      return;
    }
  }
  const unsigned skip = missed < WINDOW_MISS_LIMIT ? 1 : missed < WINDOW_SLOW_UNTIL ? WINDOW_SLOW_MIN : WINDOW_LOST_MIN;
  beaconTick += skip * MINUTE;
  utcMinute += skip;
  missed += skip;
}

// Listens for a whole minute, which catches a beacon whatever the drift: 5 minutes right after
// power-on, then once an hour; once an hour too when the transmitter has been gone for 10 hours.
static void search() {
  const uint32_t begin = now();
  const uint32_t limit = begin + (firstSearch ? SEARCH_FIRST_S : SEARCH_S) * lowpower::TICKS_PER_S;
  firstSearch = false;
  uint8_t buf[128];
  while (!reached(limit) && !synced) {
    service();
    uint32_t end = 0;
    const size_t n = radio::receive(buf, sizeof buf, 0, limit, &button, &end);
    protocol::Frame f;
    if (n && protocol::parse(buf, n, f) && f.type == protocol::BEACON) {
      onBeacon(f, end);
      follow(f.announce);
    }
  }
  if (synced) return;
  waitUntil(begin + SEARCH_EVERY_MIN * MINUTE);
}

// ---- Start ---------------------------------------------------------------------------------------
void setup() {
#ifdef HB_DEBUG
  Serial.begin(115200);
  Serial.printf("HamBird firmware %u\n", FW_VERSION);
#endif
  digitalWrite(PIN_LED, HIGH);
  pinMode(PIN_LED, OUTPUT);
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  lowpower::begin();
  epd::begin();

  cfg = settings::get();
  if (cfg && protocol::packCall(cfg->callsign, myPacked)) protocol::unpackCall(myPacked, myCall);
  update::begin(cfg ? cfg->updateKey : nullptr);
  attachInterrupt(digitalPinToInterrupt(PIN_BUTTON), onButton, FALLING);

  const bool radioOk = radio::begin(cfg && cfg->netId ? cfg->netId : RADIO_NET_ID);
#ifdef HB_LANG_EN
  startStatus = !radioOk ? "radio fault" : cfg ? "looking for beacon" : "not set up";
#else
  startStatus = !radioOk ? "Funk-Fehler" : cfg ? "suche Beacon" : "nicht eingerichtet";
#endif
  show(SCREEN_START);
  nextLed = now();
  if (!radioOk) for (;;) waitUntil(now() + MINUTE);   // the display and the Contact button still work
}

void loop() {
  if (synced) window();
  else search();
}
