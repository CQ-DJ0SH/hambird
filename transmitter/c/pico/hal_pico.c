/* The transmitter unit on a Raspberry Pi Pico W (RP2040, Pico SDK 1.5): what core/hb.h asks of a board. */
#include <math.h>
#include <string.h>
#include "pico/stdlib.h"
#include "pico/cyw43_arch.h"
#include "pico/rand.h"
#include "hardware/adc.h"
#include "hardware/flash.h"
#include "hardware/spi.h"
#include "hardware/structs/psm.h"
#include "hardware/structs/watchdog.h"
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
#define AT(offset) ((const uint8_t *)(XIP_BASE + (offset)))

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

/* ---- a new firmware. It is fetched into a place of its own and checked there. Then the running firmware is
 * kept as the way back, and a routine in RAM writes the new one over it and restarts. The new firmware is on
 * trial until the server has answered it; after three starts without that, the one before comes back. If the
 * power fails while the routine writes (a few seconds), the unit needs a firmware over USB. */
#define STATE_MAGIC 0x4842534Fu
#define STATE_TRIAL 3u                 /* 3 -> 1 needs no erase */
#define STATE_ROLLED 1u
typedef struct { uint32_t magic, state, previous_size, tries; } ota_state;
extern char __flash_binary_end;
static int ota_filled, ota_sector;

static const ota_state *state(void) { return (const ota_state *)AT(STATE_OFF); }

static void state_program(const ota_state *s) {            /* clears bits only: no erase */
    static uint8_t page[FLASH_PAGE_SIZE];
    memset(page, 0xFF, sizeof page);
    memcpy(page, s, sizeof *s);
    uint32_t irq = save_and_disable_interrupts();
    flash_range_program(STATE_OFF, page, FLASH_PAGE_SIZE);
    restore_interrupts(irq);
}

/* Copies a firmware over the running one and restarts. Runs from RAM with interrupts off, and calls nothing
 * that lives in flash: the SDK's flash routines are in RAM as well. */
static void __no_inline_not_in_flash_func(replace_firmware)(uint32_t from, uint32_t size) {
    (void)save_and_disable_interrupts();
    hw_clear_bits(&watchdog_hw->ctrl, WATCHDOG_CTRL_ENABLE_BITS);
    for (uint32_t off = 0; off < size; off += SECTOR) {
        const volatile uint8_t *src = (const volatile uint8_t *)(XIP_BASE + from + off);
        for (uint32_t i = 0; i < SECTOR; i++) sector[i] = src[i];
        flash_range_erase(off, SECTOR);
        flash_range_program(off, sector, SECTOR);
    }
    psm_hw->wdsel = PSM_WDSEL_BITS & ~(PSM_WDSEL_ROSC_BITS | PSM_WDSEL_XOSC_BITS);
    hw_set_bits(&watchdog_hw->ctrl, WATCHDOG_CTRL_TRIGGER_BITS);
    for (;;) {
    }
}

static void ota_boot(void) {
    const ota_state *s = state();
    if (s->magic != STATE_MAGIC) return;
    if (s->state == STATE_ROLLED) {
        cause = "firmware rolled back";
        hal_ota_clear();
    } else if (s->state == STATE_TRIAL) {
        ota_state next = *s;
        int starts = 32 - __builtin_popcount(s->tries);
        if (starts >= 3 && s->previous_size && s->previous_size <= APP_MAX) {
            next.state = STATE_ROLLED;
            state_program(&next);
            replace_firmware(PREVIOUS_OFF, s->previous_size);
        }
        next.tries = s->tries << 1;
        state_program(&next);
        cause = "firmware on trial";
    }
}

static void sha_flash(uint32_t offset, int size, uint8_t out[32]) {
    hb_sha256 c;
    hb_sha256_init(&c);
    hb_sha256_update(&c, AT(offset), (size_t)size);
    hb_sha256_final(&c, out);
}

const char *hal_ota_name(void) { return "hambird-unit-pico_w.bin"; }
int hal_ota_max(void) { return APP_MAX; }
bool hal_ota_same(int size, const uint8_t sha[32]) {
    uint8_t have[32];
    sha_flash(0, size, have);
    return !memcmp(have, sha, 32);
}
bool hal_ota_begin(int size) {
    ota_filled = ota_sector = 0;
    return size > 0 && size <= (int)APP_MAX;
}
static void ota_flush(void) {
    if (!ota_filled) return;
    memset(sector + ota_filled, 0xFF, SECTOR - (size_t)ota_filled);
    flash_put(STAGING_OFF + (uint32_t)ota_sector * SECTOR, sector);
    ota_sector++;
    ota_filled = 0;
}
bool hal_ota_write(int offset, const uint8_t *data, int n) {
    if (offset != ota_sector * (int)SECTOR + ota_filled || offset + n > (int)APP_MAX) return false;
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
    sha_flash(STAGING_OFF, size, have);
    return !memcmp(have, sha, 32);
}
void hal_ota_apply(int size) {
    uint32_t running = (uint32_t)((uintptr_t)&__flash_binary_end - XIP_BASE);
    ota_state s = {STATE_MAGIC, STATE_TRIAL, running, 0xFFFFFFFFu};
    if (running > APP_MAX) return;
    for (uint32_t off = 0; off < running; off += SECTOR) {         /* the way back */
        memcpy(sector, AT(off), SECTOR);
        flash_put(PREVIOUS_OFF + off, sector);
        watchdog_update();
    }
    flash_text(STATE_OFF, &s, sizeof s);
    replace_firmware(STAGING_OFF, (uint32_t)size);
}
bool hal_ota_applied(void) { return state()->magic == STATE_MAGIC && state()->state == STATE_TRIAL; }
void hal_ota_clear(void) {
    uint32_t irq = save_and_disable_interrupts();
    flash_range_erase(STATE_OFF, SECTOR);
    restore_interrupts(irq);
}

/* ---- time */
int64_t hal_mono_ms(void) { return (int64_t)(time_us_64() / 1000); }
int64_t hal_now_ms(void) { return epoch < 0 ? -1 : epoch + hal_mono_ms(); }
void hal_sleep_ms(int ms) { sleep_ms((uint32_t)ms); }
void hal_feed(void) { watchdog_update(); }
void hal_random(uint8_t *out, int n) {
    for (int i = 0; i < n; i++) out[i] = (uint8_t)get_rand_32();
}
const char *hal_board(void) { return "Raspberry Pi Pico W (C)"; }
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
        config.cal_fwd_db = config.cal_rev_db = 40;
    }
}

/* ---- the network: Wi-Fi, the time by SNTP, one TCP connection */
static bool wifi_ready;
static int64_t wifi_tried, synced_at = -1, asked_at;
static struct udp_pcb *ntp;
static struct tcp_pcb *pcb;
static int tcp_state, tcp_port;
static uint8_t ring[8192];
static volatile uint32_t ring_in, ring_out;

void board_net_start(void) {
    if (cyw43_arch_init()) return;
    cyw43_arch_enable_sta_mode();
    wifi_ready = true;
    wifi_tried = -60000;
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
    if (!p) {                                              /* the server closed */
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
static err_t on_connected(void *arg, struct tcp_pcb *t, err_t err) {
    (void)arg, (void)t;
    if (err == ERR_OK) tcp_state = 2;
    return ERR_OK;
}
static void tcp_start(const char *name, const ip_addr_t *address, void *arg) {
    (void)name, (void)arg;
    if (tcp_state != 1 || pcb) return;
    if (!address || !(pcb = tcp_new())) return tcp_gone();
    tcp_recv(pcb, on_data);
    tcp_err(pcb, on_error);
    tcp_nagle_disable(pcb);
    if (tcp_connect(pcb, address, (u16_t)tcp_port, on_connected) != ERR_OK) {
        tcp_abort(pcb);
        tcp_gone();
    }
}

bool hal_tcp_open(const char *host, int port) {
    ip_addr_t address;
    hal_tcp_close();
    tcp_port = port;
    tcp_state = 1;
    ring_in = ring_out = 0;
    cyw43_arch_lwip_begin();
    err_t r = dns_gethostbyname(host, &address, tcp_start, NULL);
    if (r == ERR_OK) tcp_start(NULL, &address, NULL);
    else if (r != ERR_INPROGRESS) tcp_gone();
    cyw43_arch_lwip_end();
    return tcp_state != 0;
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
