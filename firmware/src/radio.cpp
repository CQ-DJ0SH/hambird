#include "radio.h"
#include <RadioLib.h>
#include "config.h"
#include "lowpower.h"

static STM32WLx lora(new STM32WLx_Module());
static volatile bool irq = false;

// The board has no antenna switch. RadioLib still wants to know which amplifier exists before it
// accepts an output power, so name the low-power one without any pins. Nothing is ever transmitted.
static const uint32_t rfSwitchPins[] = {RADIOLIB_NC, RADIOLIB_NC, RADIOLIB_NC, RADIOLIB_NC, RADIOLIB_NC};
static const Module::RfSwitchMode_t rfSwitch[] = {
  {STM32WLx::MODE_IDLE, {LOW, LOW}},
  {STM32WLx::MODE_RX, {LOW, LOW}},
  {STM32WLx::MODE_TX_LP, {LOW, LOW}},
  END_OF_MODE_TABLE,
};

static void onRadio() { irq = true; lowpower::wake = true; }

namespace radio {

bool begin(uint8_t netId) {
  lora.setRfSwitchTable(rfSwitchPins, rfSwitch);
  lora.tcxoVoltage = VoltageNone;      // X1 is a crystal, PB0-VDD_TCXO stays unused
  lora.useRegulatorLDO = !RADIO_SMPS;
  ConfigLoRa_t cfg;
  cfg.frequency = RADIO_FREQUENCY_HZ;
  cfg.bandwidth = RADIO_BW_HZ;
  cfg.spreadingFactor = RADIO_SF;
  cfg.codingRate = RADIO_CR;
  cfg.syncWord = netId;
  cfg.power = 0;
  cfg.preambleLength = RADIO_PREAMBLE;
  int16_t s = lora.begin(cfg);
#ifdef HB_DEBUG
  Serial.printf("Radio: %d\n", s);
#endif
  if (s != RADIOLIB_ERR_NONE) return false;
  lora.setCRC(2);
  lora.setRxBoostedGainMode(RADIO_RX_BOOST);
  lora.setDio1Action(onRadio);
  lora.sleep();
  return true;
}

size_t receive(uint8_t *buf, size_t max, uint32_t timeoutMs, uint32_t untilTick, volatile bool *abort, uint32_t *endTick) {
  irq = false;
  const uint32_t raw = timeoutMs ? timeoutMs * 64UL : RADIOLIB_SX126X_RX_TIMEOUT_INF;    // units of 15.625 us
  if (lora.startReceive(raw) != RADIOLIB_ERR_NONE) { lora.sleep(); return 0; }
  // The radio ends the reception by itself; the tick limit is the safety net and the search limit.
  // The interrupt routine sets irq before wake, so clearing wake first cannot lose the interrupt.
  while (!irq && !(abort && *abort)) {
    lowpower::wake = false;
    if (irq || (abort && *abort) || lowpower::sleepUntil(untilTick)) break;
  }
  const uint32_t end = lowpower::now();
  size_t n = 0;
  if (irq) {
    const uint32_t flags = lora.getIrqFlags();
    const bool bad = flags & ((1UL << RADIOLIB_IRQ_CRC_ERR) | (1UL << RADIOLIB_IRQ_HEADER_ERR) | (1UL << RADIOLIB_IRQ_TIMEOUT));
    if ((flags & (1UL << RADIOLIB_IRQ_RX_DONE)) && !bad) {
      n = lora.getPacketLength();
      if (n > max || lora.readData(buf, n) != RADIOLIB_ERR_NONE) n = 0;
    }
  }
  lora.sleep();
  if (endTick) *endTick = end;
  return n;
}

void sleep() { lora.sleep(); }

}
