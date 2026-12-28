/* The transmitter unit's hardware as in hardware/kicad/hambird-transmitter-pico, and what of the flash is
 * used for what. GPIO numbers, not pin numbers of the board. */
#ifndef BOARD_H
#define BOARD_H
#include <stdbool.h>
#include <stdint.h>

enum { PIN_LED_ERROR = 2, PIN_LED_SYNC, PIN_LED_TX, PIN_LED_BEACON };
enum { PIN_DAC_SCK = 10, PIN_DAC_SDI, PIN_PA_INHIBIT, PIN_DAC_CS, PIN_TXEN, PIN_RXEN, PIN_MISO, PIN_NSS, PIN_SCK, PIN_MOSI, PIN_NRST, PIN_BUSY };
enum { PIN_ADC_FWD = 26, PIN_ADC_REV, PIN_ADC_TEMP };
enum { PIN_SETUP = 6 };                /* a button to ground: held at the start, the unit opens its hotspot */

/* The 4 MB of flash of the Pico 2 W, as pico/partitions.json divides them:
 *   the table of partitions at the start
 *   slot A and slot B, 1 MB each: the firmware that runs and the one before, or one on its way in
 *   0x3E0000  what an update left to confirm
 *   0x3E1000  the settings the server sent last
 *   0x3E2000  this unit's own settings: Wi-Fi, key, port. An update never touches them.
 * Where the slots are is asked of the boot ROM, not written here. */
#define APP_MAX 0x100000u
#define STATE_OFF 0x3E0000u
#define SETTINGS_OFF 0x3E1000u
#define CONFIG_OFF 0x3E2000u
#define SECTOR 4096u

#define CONFIG_MAGIC 0x48424347u
#define UNIT_PORT 8461
typedef struct {
    uint32_t magic;
    char ssid[33], password[65], ntp[64], id[24];
    uint16_t port;                     /* where the unit waits for the server's call; 0: 8461 */
    uint8_t key[32];
    bool key_set;
    float cal_fwd_db, cal_rev_db;
} unit_config;

extern unit_config config;
void board_init(void);                 /* pins, the amplifier off, an update's unfinished business */
void board_net_start(void);            /* Wi-Fi with the settings in `config` */
void config_save(void);
const char *board_address(void);       /* the unit's IP address, for the console */
bool board_setup_asked(void);          /* the set-up button is held */
bool setup_start(void);                /* the hotspot with its page (setup_pico.c) */
bool setup_given(void);                /* the page was filled in: `config` holds it now */
const char *setup_name(void);
const char *setup_password(void);
#endif
