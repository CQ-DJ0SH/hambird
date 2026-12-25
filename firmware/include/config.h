#pragma once
#include <stdint.h>

#define FW_VERSION          1      // raise with every release; an update must carry a higher number
#define HW_VARIANT          0      // 0 = STM32WLE5CC with the 1.54" four-colour panel

// Radio, see hambird.de: 434.900 MHz, SF9, 125 kHz, CR 4/5, 8 preamble symbols
#define RADIO_FREQUENCY_HZ  434900000UL
#define RADIO_SF            9
#define RADIO_BW_HZ         125000UL
#define RADIO_CR            5
#define RADIO_PREAMBLE      8
#define RADIO_NET_ID        0x2B   // LoRa sync word; default if the settings do not name one
#define RADIO_SMPS          1      // 1 = L3 fitted: radio and MCU use the switching regulator
#define RADIO_RX_BOOST      1      // about 0.6 mA more while receiving, better sensitivity

// Receive windows
#define WINDOW_GUARD_MS     20     // open this much before the expected beacon
#define WINDOW_GUARD_STEP   4      // widen by this for every minute without a beacon (covers about 65 ppm of drift)
// Transmitter lost: keep the minute raster for 10 hours and listen less often, then search.
#define WINDOW_MISS_LIMIT   10     // up to this many minutes without a beacon: listen every minute
#define WINDOW_SLOW_MIN     5      // then every 5 minutes ...
#define WINDOW_SLOW_UNTIL   60     // ... up to this many minutes without a beacon (1 hour),
#define WINDOW_LOST_MIN     10     // then every 10 minutes ...
#define WINDOW_LOST_UNTIL   600    // ... up to this many minutes (10 hours); after that search
#define SEARCH_S            65     // one search: continuous listening for a whole minute and a little more
#define SEARCH_FIRST_S      300    // the first search after power-on lasts 5 minutes
#define SEARCH_EVERY_MIN    60     // after that, and after a lost transmitter, one search an hour
#define FOLLOW_QUIET_MS     1500   // after an announced frame: listen until it has been quiet this long
#define FOLLOW_MAX_S        30     // upper limit for one minute's train of frames

// Behaviour
#define CALL_REPEAT_MIN     5      // the transmitter repeats calls: ignore the same caller for this long
#define LED_FLASH_S         10     // blue LED, 0 = off
#define LED_FLASH_MS        2
#define BUZZER_HZ           4000
#define BEEPS               3
#define BEEP_MS             150
#define UPDATE_MIN_MV       2600   // below this battery voltage no firmware is received
#define EPD_FAST            1      // shorter refresh; 0 for the extended (cold) temperature range
#define EPD_REFRESH_MAX_S   40
