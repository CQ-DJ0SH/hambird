// Pin assignment according to the schematic (../hardware/schematic_receiver.py), in brackets: pin of the UFQFPN48
#pragma once
#include <Arduino.h>

#define PIN_EPD_MOSI   PA7    // (15)
#define PIN_EPD_SCK    PA5    // (13)
#define PIN_EPD_CS     PA4    // (12)
#define PIN_EPD_DC     PA6    // (14)
#define PIN_EPD_RST    PA8    // (16)
#define PIN_EPD_BUSY   PB12   // (32) LOW = busy
#define PIN_EPD_PWR    PB2    // (31) LOW = display supply on (Q3)
#define PIN_LED        PB5    // (3)  LOW = on
#define PIN_BUTTON     PA0    // (7)  Contact button to ground
#define PIN_BUZZER_A   PA15   // (43) TIM2 CH1
#define PIN_BUZZER_B   PB3    // (1)  TIM2 CH2, antiphase
#define PIN_DEBUG_TX   PA2    // (9)  only in the debug build
#define PIN_DEBUG_RX   PA3    // (10) pad TP2 next to the SWD pads, not used by the firmware yet
