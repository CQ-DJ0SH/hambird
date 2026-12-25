#include "lowpower.h"
#include "config.h"
#include "stm32wlxx_ll_exti.h"
#include "stm32wlxx_ll_pwr.h"

extern "C" __IO uint32_t uwTick;

static RTC_HandleTypeDef rtc;
static volatile bool alarmFired = false;
static constexpr uint32_t MSI_RANGE = RCC_MSIRANGE_8;   // 16 MHz

// Replaces the clock setup of the board variant: MSI at 16 MHz and the 32.768 kHz crystal
extern "C" void SystemClock_Config(void) {
  RCC_OscInitTypeDef osc = {};
  RCC_ClkInitTypeDef clk = {};
  HAL_PWR_EnableBkUpAccess();
  // Y1 (NX2012SA, 7 pF, 80 kOhm max) needs about 0.9 uA/V: low and medium-low drive are too weak
  __HAL_RCC_LSEDRIVE_CONFIG(RCC_LSEDRIVE_MEDIUMHIGH);
  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);
  osc.OscillatorType = RCC_OSCILLATORTYPE_MSI | RCC_OSCILLATORTYPE_LSE;
  osc.LSEState = RCC_LSE_ON;
  osc.MSIState = RCC_MSI_ON;
  osc.MSICalibrationValue = RCC_MSICALIBRATION_DEFAULT;
  osc.MSIClockRange = MSI_RANGE;
  osc.PLL.PLLState = RCC_PLL_NONE;
  if (HAL_RCC_OscConfig(&osc) != HAL_OK) Error_Handler();
  clk.ClockType = RCC_CLOCKTYPE_HCLK3 | RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
  clk.SYSCLKSource = RCC_SYSCLKSOURCE_MSI;
  clk.AHBCLKDivider = RCC_SYSCLK_DIV1;
  clk.APB1CLKDivider = RCC_HCLK_DIV1;
  clk.APB2CLKDivider = RCC_HCLK_DIV1;
  clk.AHBCLK3Divider = RCC_SYSCLK_DIV1;
  if (HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_0) != HAL_OK) Error_Handler();
}

extern "C" void RTC_Alarm_IRQHandler(void) { HAL_RTC_AlarmIRQHandler(&rtc); }
extern "C" void HAL_RTC_AlarmAEventCallback(RTC_HandleTypeDef *) { alarmFired = true; }

// 32-bit RTC counter, counts down and keeps running in Stop mode
static uint32_t counter() {
  uint32_t a, b = RTC->SSR;
  do { a = b; b = RTC->SSR; } while (a != b);
  return b;
}

namespace lowpower {

volatile bool wake = false;

void begin() {
  HAL_PWR_EnableBkUpAccess();
  RCC_PeriphCLKInitTypeDef clk = {};
  clk.PeriphClockSelection = RCC_PERIPHCLK_RTC;
  clk.RTCClockSelection = RCC_RTCCLKSOURCE_LSE;
  if (HAL_RCCEx_PeriphCLKConfig(&clk) != HAL_OK) Error_Handler();
  __HAL_RCC_RTC_ENABLE();
  __HAL_RCC_RTCAPB_CLK_ENABLE();

  rtc.Instance = RTC;
  rtc.Init.HourFormat = RTC_HOURFORMAT_24;
  rtc.Init.AsynchPrediv = 32768 / TICKS_PER_S - 1;
  rtc.Init.SynchPrediv = 0x7FFF;
  rtc.Init.OutPut = RTC_OUTPUT_DISABLE;
  rtc.Init.OutPutRemap = RTC_OUTPUT_REMAP_NONE;
  rtc.Init.OutPutPolarity = RTC_OUTPUT_POLARITY_HIGH;
  rtc.Init.OutPutType = RTC_OUTPUT_TYPE_OPENDRAIN;
  rtc.Init.OutPutPullUp = RTC_OUTPUT_PULLUP_NONE;
  rtc.Init.BinMode = RTC_BINARY_ONLY;
  if (HAL_RTC_Init(&rtc) != HAL_OK) Error_Handler();
  HAL_RTCEx_EnableBypassShadow(&rtc);
  HAL_NVIC_SetPriority(RTC_Alarm_IRQn, 5, 0);
  HAL_NVIC_EnableIRQ(RTC_Alarm_IRQn);

  LL_EXTI_EnableIT_32_63(LL_EXTI_LINE_44);          // allow the radio to wake the CPU from Stop 2
#if RADIO_SMPS
  LL_PWR_SMPS_SetMode(LL_PWR_SMPS_STEP_DOWN);       // needs L3 between VLXSMPS and VFBSMPS
#endif
#ifndef HB_DEBUG
  // A previously attached debugger may leave the clocks enabled in Stop mode
  HAL_DBGMCU_DisableDBGStopMode();
  HAL_DBGMCU_DisableDBGSleepMode();
  HAL_DBGMCU_DisableDBGStandbyMode();
#endif
}

uint32_t now() { return ~counter(); }

bool sleepUntil(uint32_t target) {
  const uint32_t msStart = uwTick;
  const uint32_t start = now();
  auto left = [&] { return (int32_t)(target - now()); };

#ifdef HB_DEBUG
  Serial.flush();
#endif
  if (left() > 16) {
    RTC_AlarmTypeDef a = {};
    a.Alarm = RTC_ALARM_A;
    a.AlarmTime.SubSeconds = ~target;
    a.AlarmMask = RTC_ALARMMASK_NONE;
    a.AlarmSubSecondMask = RTC_ALARMSUBSECONDBINMASK_NONE;
    a.BinaryAutoClr = RTC_ALARMSUBSECONDBIN_AUTOCLR_NO;
    alarmFired = false;
    if (HAL_RTC_SetAlarm_IT(&rtc, &a, RTC_FORMAT_BIN) == HAL_OK) {
      HAL_SuspendTick();
      for (;;) {
        // Check and fall asleep with interrupts disabled so that no wake-up signal is lost:
        // WFI also ends on a pending interrupt that has not been handled yet.
        __disable_irq();
        const bool done = alarmFired || wake || left() <= 8;
        if (!done) {
          HAL_PWREx_EnterSTOP2Mode(PWR_STOPENTRY_WFI);
          if (__HAL_RCC_GET_SYSCLK_SOURCE() != RCC_SYSCLKSOURCE_STATUS_MSI || __HAL_RCC_GET_MSI_RANGE() != MSI_RANGE) {
            SystemClock_Config();
            HAL_SuspendTick();
          }
        }
        __enable_irq();
        __ISB();
        if (done) break;
      }
      HAL_RTC_DeactivateAlarm(&rtc, RTC_ALARM_A);
      HAL_ResumeTick();
    }
  }
  // Wait out the remainder (a few milliseconds at most) unless there was a wake-up signal
  while (!wake && left() > 0) {}
  uwTick = msStart + (uint32_t)((uint64_t)(now() - start) * 1000 / TICKS_PER_S);
  return left() <= 0;
}

void idleFor(uint32_t ms) {
  const uint32_t t = millis();
  while (millis() - t < ms) HAL_PWR_EnterSLEEPMode(PWR_MAINREGULATOR_ON, PWR_SLEEPENTRY_WFI);
}

uint32_t batteryMillivolts() {
  analogReadResolution(12);
  const uint32_t raw = analogRead(AVREF);
  return raw ? __LL_ADC_CALC_VREFANALOG_VOLTAGE(raw, LL_ADC_RESOLUTION_12B) : 0;
}

}
