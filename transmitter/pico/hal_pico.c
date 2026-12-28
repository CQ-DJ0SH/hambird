/* The transmitter unit on a Raspberry Pi Pico 2 W (RP2350, Pico SDK 2.3): what core/hb.h asks of a board. */
#include <math.h>
#include <string.h>
#include "pico/stdlib.h"
#include "pico/bootrom.h"
#include "boot/picobin.h"
#include "boot/picoboot_constants.h"
#include "pico/cyw43_arch.h"
#include "pico/rand.h"
#include "hardware/adc.h"
#include "hardware/flash.h"
#include "hardware/spi.h"
#include "hardware/sync.h"
#include "hardware/watchdog.h"
#include "lwip/dns.h"
#include "lwip/tcp.h"
#include "lwip/udp.h"
#include "../core/hb.h"
#include "board.h"

unit_config config;
static const char *cause = "power on";
static int64_t epoch = -1;             /* ms since 1970 at the start; -1: the clock is not set */
static uint8_t sector[SECTOR];
const char version_mark[] = HB_VERSION_MARK;

/* ---- flash */
/* The flash by its own addresses: the running firmware sees its slot at XIP_BASE, wherever the slot is. */
#define AT(offset) ((const uint8_t *)(XIP_NOCACHE_NOALLOC_NOTRANSLATE_BASE + (offset)))

static void flash_put(uint32_t offset, const uint8_t *data) {      /* one sector */
    uint32_t irq = save_and_disable_interrupts();
    flash_range_erase(offset, SECTOR);
    flash_range_program(offset, data, SECTOR);
    restore_interrupts(irq);
}

static void flash_text(uint32_t offset, const void *data, size_t n) {
    memset(sector, 0xFF, SECTOR);
    memcpy(sector, data, n < SECTOR ? n : SECTOR);
    flash_put(offset, sector);
}

void config_save(void) {
    config.magic = CONFIG_MAGIC;
    flash_text(CONFIG_OFF, &config, sizeof config);
}

int hal_settings_load(char *out, int max) {
    const char *text = (const char *)AT(SETTINGS_OFF);
    int n = 0;
    if (text[0] != '{') return 0;
    while (n < max - 1 && n < (int)SECTOR && text[n] && (uint8_t)text[n] != 0xFF) n++;
    memcpy(out, text, (size_t)n);
    out[n] = 0;
    return n;
}

void hal_settings_save(const char *text) {
    size_t n = strlen(text) + 1;
    if (n <= SECTOR && memcmp(AT(SETTINGS_OFF), text, n)) flash_text(SETTINGS_OFF, text, n);      /* written only when changed */
}

/* ---- a new firmware. The flash holds two slots for it (pico/partitions.json), and the boot ROM of the RP2350
 * picks between them. A new firmware is written into the slot that does not run and checked there; the running
 * one is not touched, so a power failure costs nothing. Then the boot ROM starts the new one on trial: it is
 * built as "try before you buy" and stays only if it tells the boot ROM so, which it does when the server has
 * answered it. A restart before that, by a fault, by the watchdog or by the unit itself after three minutes
 * without the server, brings back the firmware before. */
#define STATE_MAGIC 0x48425332u
#define STATE_TRIAL 3u
typedef struct { uint32_t magic, state, slot; } ota_state;
static uint32_t work[1024];            /* what the boot ROM asks for as work area */
static uint32_t target_off, target_size;
static int ota_filled, ota_sector;
static bool trial;

static const ota_state *state(void) { return (const ota_state *)AT(STATE_OFF); }

static bool slot_place(int n, uint32_t *off, uint32_t *size) {
    uint32_t b[3], want = PT_INFO_PARTITION_LOCATION_AND_FLAGS | PT_INFO_SINGLE_PARTITION;
    int r = rom_get_partition_table_info(b, 3, want | ((uint32_t)n << 24));
    if (r < 0 && rom_load_partition_table((uint8_t *)work, sizeof work, false) == BOOTROM_OK)     /* not read yet, after a restart by the watchdog */
        r = rom_get_partition_table_info(b, 3, want | ((uint32_t)n << 24));
    if (r != 3 || b[0] != want) return false;
    uint32_t first = (b[1] >> PICOBIN_PARTITION_LOCATION_FIRST_SECTOR_LSB) & 0x1fffu;
    uint32_t last = (b[1] >> PICOBIN_PARTITION_LOCATION_LAST_SECTOR_LSB) & 0x1fffu;
    *off = first * SECTOR;
    *size = (last + 1 - first) * SECTOR;
    return last >= first && *off + *size <= STATE_OFF;
}

/* The slot the running firmware is in, 0 or 1; -1 if the flash has no two slots. */
static int slot_running(void) {
    intptr_t home = rom_flash_runtime_to_storage_addr(XIP_BASE);
    uint32_t off, size;
    for (int n = 0; n < 2; n++)
        if (slot_place(n, &off, &size) && home >= 0 && (uint32_t)home == off) return n;
    return -1;
}

static void state_erase(void) {
    uint32_t irq = save_and_disable_interrupts();
    flash_range_erase(STATE_OFF, SECTOR);
    restore_interrupts(irq);
}

static void ota_boot(void) {
    boot_info_t info;
    bool pending = rom_get_boot_info(&info) && (info.tbyb_and_update_info & BOOT_TBYB_AND_UPDATE_FLAG_BUY_PENDING);
    const ota_state *s = state();
    if (s->magic == STATE_MAGIC && s->state == STATE_TRIAL) {
        if ((int)s->slot != slot_running()) {
            cause = "firmware rolled back";
            state_erase();
        } else if (pending) {
            cause = "firmware on trial";
            trial = true;
        } else {
            state_erase();                                 /* confirmed already, the note was left over */
        }
    } else if (pending) {
        rom_explicit_buy((uint8_t *)work, sizeof work);    /* put on over USB: nothing to wait for */
    }
}

static void sha_flash(const uint8_t *from, int size, uint8_t out[32]) {
    hb_sha256 c;
    hb_sha256_init(&c);
    hb_sha256_update(&c, from, (size_t)size);
    hb_sha256_final(&c, out);
}

const char *hal_ota_name(void) { return "hambird-unit-pico2_w.bin"; }
int hal_ota_max(void) { return APP_MAX; }
bool hal_ota_same(int size, const uint8_t sha[32]) {
    uint8_t have[32];
    sha_flash((const uint8_t *)XIP_BASE, size, have);
    return !memcmp(have, sha, 32);
}
bool hal_ota_begin(int size) {
    int running = slot_running();
    ota_filled = ota_sector = 0;
    target_size = 0;
    if (running < 0 || !slot_place(1 - running, &target_off, &target_size)) return false;      /* no two slots in this flash */
    if (target_size > APP_MAX) target_size = APP_MAX;
    return size > 0 && (uint32_t)size <= target_size;
}
static void ota_flush(void) {
    if (!ota_filled) return;
    memset(sector + ota_filled, 0xFF, SECTOR - (size_t)ota_filled);
    flash_put(target_off + (uint32_t)ota_sector * SECTOR, sector);
    ota_sector++;
    ota_filled = 0;
}
bool hal_ota_write(int offset, const uint8_t *data, int n) {
    if (offset != ota_sector * (int)SECTOR + ota_filled || (uint32_t)(offset + n) > target_size) return false;
    while (n) {
        int take = (int)SECTOR - ota_filled < n ? (int)SECTOR - ota_filled : n;
        memcpy(sector + ota_filled, data, (size_t)take);
        ota_filled += take;
        data += take;
        n -= take;
        if (ota_filled == (int)SECTOR) ota_flush();
    }
    return true;
}
bool hal_ota_check(int size, const uint8_t sha[32]) {
    uint8_t have[32];
    ota_flush();
    if (!target_size || (uint32_t)size > target_size) return false;
    sha_flash(AT(target_off), size, have);
    return !memcmp(have, sha, 32);
}
void hal_ota_apply(int size) {
    int running = slot_running();
    ota_state s = {STATE_MAGIC, STATE_TRIAL, (uint32_t)(1 - running)};
    (void)size;
    if (running < 0 || !target_size) return;
    flash_text(STATE_OFF, &s, sizeof s);
    rom_reboot(REBOOT2_FLAG_REBOOT_TYPE_FLASH_UPDATE | REBOOT2_FLAG_NO_RETURN_ON_SUCCESS, 100, XIP_BASE + target_off, 0);
    for (;;) {
    }
}
bool hal_ota_applied(void) { return trial; }
void hal_ota_clear(void) {                                 /* the server has answered: this firmware stays */
    if (!trial) return;
    rom_explicit_buy((uint8_t *)work, sizeof work);
    state_erase();
    trial = false;
}

/* ---- time */
int64_t hal_mono_ms(void) { return (int64_t)(time_us_64() / 1000); }
int64_t hal_now_ms(void) { return epoch < 0 ? -1 : epoch + hal_mono_ms(); }
void hal_sleep_ms(int ms) { sleep_ms((uint32_t)ms); }
void hal_feed(void) { watchdog_update(); }
void hal_random(uint8_t *out, int n) {
    for (int i = 0; i < n; i++) out[i] = (uint8_t)get_rand_32();
}
const char *hal_board(void) { return "Raspberry Pi Pico 2 W"; }
const char *hal_reset_cause(void) { return cause; }
void hal_restart(void) {
    hal_pa(0);
    watchdog_reboot(0, 0, 0);
    for (;;) {
    }
}

/* ---- LEDs, the radio chip's bus, the amplifier, what is measured */
void hal_led(int led, bool on) { gpio_put((uint)(PIN_LED_ERROR + led), on); }

bool hal_spi(const uint8_t *tx, uint8_t *rx, int n) {
    absolute_time_t end = make_timeout_time_ms(1000);
    while (gpio_get(PIN_BUSY))
        if (time_reached(end)) return false;               /* the chip stays busy */
    gpio_put(PIN_NSS, 0);
    spi_write_read_blocking(spi0, tx, rx, (size_t)n);
    gpio_put(PIN_NSS, 1);
    return true;
}
void hal_radio_reset(void) {
    gpio_put(PIN_NRST, 0);
    sleep_ms(2);
    gpio_put(PIN_NRST, 1);
    sleep_ms(10);
}
void hal_radio_switch(bool tx, bool rx) {
    gpio_put(PIN_TXEN, tx);
    gpio_put(PIN_RXEN, rx);
}

static void dac(int level) {                               /* MCP4921: unbuffered, gain 1, output on */
    uint16_t word = (uint16_t)(0x3000 | (level < 0 ? 0 : level > 4095 ? 4095 : level));
    uint8_t two[2] = {(uint8_t)(word >> 8), (uint8_t)word};
    gpio_put(PIN_DAC_CS, 0);
    spi_write_blocking(spi1, two, 2);
    gpio_put(PIN_DAC_CS, 1);
}

/* level > 0: the gate voltage on at that value of the D/A converter. 0: off and held at ground: released,
 * R8 keeps Q1 on. */
void hal_pa(int level) {
    if (level > 0) {
        dac(level);
        gpio_put(PIN_PA_INHIBIT, 0);
        gpio_set_dir(PIN_PA_INHIBIT, GPIO_OUT);
    } else {
        gpio_set_dir(PIN_PA_INHIBIT, GPIO_IN);
        dac(0);
    }
}

static float watts(uint input, float cal_db) {             /* AD8307: 25 mV/dB, intercept -84 dBm */
    adc_select_input(input);
    float volts = adc_read() * 3.3f / 4095, dbm = volts / 0.025f - 84 + cal_db;
    return powf(10, (dbm - 30) / 10);
}
bool hal_power(float *fwd_w, float *rev_w) {
    *fwd_w = watts(0, config.cal_fwd_db);
    *rev_w = watts(1, config.cal_rev_db);
    return true;
}
/* The heat sink from the 10k NTC (B 3950) against 10k to 3.3 V; false when it is not fitted. */
bool hal_temperature(float *celsius) {
    adc_select_input(2);
    uint16_t raw = adc_read();
    if (raw < 38 || raw > 4055) return false;
    float r = 10000.0f * raw / (4095 - raw);
    *celsius = 1 / (1 / 298.15f + logf(r / 10000) / 3950) - 273.15f;
    return true;
}

void board_init(void) {
    static const uint8_t outputs[] = {PIN_LED_ERROR, PIN_LED_SYNC, PIN_LED_TX, PIN_LED_BEACON, PIN_TXEN, PIN_RXEN};
    gpio_init(PIN_PA_INHIBIT);                             /* an input: the amplifier's gate stays at ground */
    for (size_t i = 0; i < sizeof outputs; i++) {
        gpio_init(outputs[i]);
        gpio_put(outputs[i], 0);
        gpio_set_dir(outputs[i], GPIO_OUT);
    }
    for (uint pin = PIN_DAC_CS; pin == PIN_DAC_CS || pin == PIN_NSS || pin == PIN_NRST; pin = pin == PIN_DAC_CS ? PIN_NSS : pin == PIN_NSS ? PIN_NRST : 0) {
        gpio_init(pin);
        gpio_put(pin, 1);
        gpio_set_dir(pin, GPIO_OUT);
    }
    gpio_init(PIN_BUSY);
    spi_init(spi1, 1000000);
    gpio_set_function(PIN_DAC_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_DAC_SDI, GPIO_FUNC_SPI);
    dac(0);
    spi_init(spi0, 2000000);
    gpio_set_function(PIN_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_MOSI, GPIO_FUNC_SPI);
    gpio_set_function(PIN_MISO, GPIO_FUNC_SPI);
    adc_init();
    adc_gpio_init(PIN_ADC_FWD);
    adc_gpio_init(PIN_ADC_REV);
    adc_gpio_init(PIN_ADC_TEMP);
    if (watchdog_enable_caused_reboot()) cause = "watchdog";
    ota_boot();
    memcpy(&config, AT(CONFIG_OFF), sizeof config);
    if (config.magic != CONFIG_MAGIC) {
        memset(&config, 0, sizeof config);
        strcpy(config.ntp, "pool.ntp.org");
        config.cal_fwd_db = config.cal_rev_db = 45;
    }
}

/* ---- the network: Wi-Fi, the time by SNTP, and the one TCP connection the server makes to the unit */
static bool wifi_ready;
static int64_t wifi_tried, synced_at = -1, asked_at;
static struct udp_pcb *ntp;
static struct tcp_pcb *pcb;
static int tcp_state;
static uint8_t ring[8192];
static volatile uint32_t ring_in, ring_out;

void board_net_start(void) {
    if (cyw43_arch_init()) return;
    cyw43_arch_enable_sta_mode();
    wifi_ready = true;
    wifi_tried = -60000;
}

bool board_setup_asked(void) {
    gpio_init(PIN_SETUP);
    gpio_pull_up(PIN_SETUP);
    sleep_ms(20);
    for (int i = 0; i < 50; i++, sleep_ms(10))             /* held for half a second, not a glitch */
        if (gpio_get(PIN_SETUP)) return false;
    return true;
}

const char *board_address(void) {
    return hal_net_up() ? ip4addr_ntoa(netif_ip4_addr(netif_default)) : "(no Wi-Fi)";
}

bool hal_net_up(void) { return wifi_ready && cyw43_tcpip_link_status(&cyw43_state, CYW43_ITF_STA) == CYW43_LINK_UP; }

int hal_wifi_dbm(void) {
    int32_t rssi = 0;
    return hal_net_up() && !cyw43_wifi_get_rssi(&cyw43_state, &rssi) ? (int)rssi : 0;
}

static void ntp_answer(void *arg, struct udp_pcb *u, struct pbuf *p, const ip_addr_t *from, u16_t port) {
    uint8_t b[48];
    (void)arg, (void)u, (void)from, (void)port;
    if (p->tot_len >= 48 && pbuf_copy_partial(p, b, 48, 0) == 48 && b[1] != 0) {      /* stratum 0: the server itself has no time */
        int64_t got = hal_mono_ms();
        uint32_t seconds = (uint32_t)b[40] << 24 | (uint32_t)b[41] << 16 | (uint32_t)b[42] << 8 | b[43];
        uint32_t fraction = (uint32_t)b[44] << 24 | (uint32_t)b[45] << 16 | (uint32_t)b[46] << 8 | b[47];
        int64_t at = ((int64_t)seconds - 2208988800LL) * 1000 + (int64_t)(((uint64_t)fraction * 1000) >> 32) + (got - asked_at) / 2;
        if (got - asked_at < 2000) {
            epoch = at - got;
            synced_at = got;
        }
    }
    pbuf_free(p);
}

static void ntp_ask(const char *name, const ip_addr_t *address, void *arg) {
    (void)name, (void)arg;
    if (!address) return;
    struct pbuf *p = pbuf_alloc(PBUF_TRANSPORT, 48, PBUF_RAM);
    if (!p) return;
    memset(p->payload, 0, 48);
    ((uint8_t *)p->payload)[0] = 0x1B;
    asked_at = hal_mono_ms();
    udp_sendto(ntp, p, address, 123);
    pbuf_free(p);
}

void hal_net_poll(void) {
    int64_t mono = hal_mono_ms();
    if (!wifi_ready) return;
    if (!hal_net_up()) {
        if (mono - wifi_tried > 30000) {                   /* not up after half a minute: ask again */
            wifi_tried = mono;
            cyw43_arch_wifi_connect_async(config.ssid, config.password, config.password[0] ? CYW43_AUTH_WPA2_AES_PSK : CYW43_AUTH_OPEN);
        }
        return;
    }
    /* the clock: at the start every ten seconds until it is set, then once an hour */
    static int64_t ntp_tried = -60000;
    if ((synced_at < 0 && mono - ntp_tried > 10000) || (synced_at >= 0 && mono - synced_at > 3600000 && mono - ntp_tried > 60000)) {
        ip_addr_t address;
        ntp_tried = mono;
        cyw43_arch_lwip_begin();
        if (!ntp && (ntp = udp_new())) udp_recv(ntp, ntp_answer, NULL);
        if (ntp && dns_gethostbyname(config.ntp, &address, ntp_ask, NULL) == ERR_OK) ntp_ask(NULL, &address, NULL);
        cyw43_arch_lwip_end();
    }
}

static void tcp_gone(void) {
    pcb = NULL;
    tcp_state = 0;
}
static err_t on_data(void *arg, struct tcp_pcb *t, struct pbuf *p, err_t err) {
    (void)arg, (void)err;
    if (!p) {                                              /* the caller hung up */
        tcp_arg(t, NULL), tcp_recv(t, NULL), tcp_err(t, NULL);
        tcp_close(t);
        tcp_gone();
        return ERR_OK;
    }
    if (p->tot_len > sizeof ring - (ring_in - ring_out)) return ERR_MEM;      /* no room yet: lwIP offers it again */
    for (struct pbuf *q = p; q; q = q->next)
        for (u16_t i = 0; i < q->len; i++) ring[ring_in++ % sizeof ring] = ((uint8_t *)q->payload)[i];
    tcp_recved(t, p->tot_len);
    pbuf_free(p);
    return ERR_OK;
}
static void on_error(void *arg, err_t err) { (void)arg, (void)err; tcp_gone(); }
static err_t on_call(void *arg, struct tcp_pcb *caller, err_t err) {
    (void)arg;
    if (err != ERR_OK || !caller) return ERR_VAL;
    if (pcb) {                                             /* one caller at a time */
        tcp_abort(caller);
        return ERR_ABRT;
    }
    pcb = caller;
    ring_in = ring_out = 0;
    tcp_recv(pcb, on_data);
    tcp_err(pcb, on_error);
    tcp_nagle_disable(pcb);
    tcp_state = 2;
    return ERR_OK;
}

bool hal_tcp_listen(int port) {
    bool ok = false;
    cyw43_arch_lwip_begin();
    struct tcp_pcb *waiting = tcp_new_ip_type(IPADDR_TYPE_ANY);
    if (waiting && tcp_bind(waiting, IP_ANY_TYPE, (u16_t)port) == ERR_OK && (waiting = tcp_listen_with_backlog(waiting, 1))) {
        tcp_accept(waiting, on_call);
        ok = true;
    }
    cyw43_arch_lwip_end();
    return ok;
}
int hal_tcp_state(void) { return tcp_state; }
int hal_tcp_read(uint8_t *out, int max) {
    int n = 0;
    while (n < max && ring_out != ring_in) out[n++] = ring[ring_out++ % sizeof ring];
    return n;
}
bool hal_tcp_write(const uint8_t *data, int n) {
    bool ok = false;
    cyw43_arch_lwip_begin();
    if (tcp_state == 2 && pcb && tcp_sndbuf(pcb) >= n && tcp_write(pcb, data, (u16_t)n, TCP_WRITE_FLAG_COPY) == ERR_OK) {
        tcp_output(pcb);
        ok = true;
    }
    cyw43_arch_lwip_end();
    return ok;
}
void hal_tcp_close(void) {
    cyw43_arch_lwip_begin();
    if (pcb) {
        tcp_arg(pcb, NULL), tcp_recv(pcb, NULL), tcp_err(pcb, NULL);
        tcp_abort(pcb);
    }
    tcp_gone();
    cyw43_arch_lwip_end();
}
