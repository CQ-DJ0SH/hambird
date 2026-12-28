/* Semtech SX1262 / SX1268 (here: Ebyte E22-400M22S, TCXO 1.8 V on DIO3). Mirrors server/hambird_server/sx1262.py. */
#include <string.h>
#include "hb.h"

static int preamble_symbols = 8;

static bool cmd(const uint8_t *tx, uint8_t *rx, int n) {
    uint8_t unused[280];
    return hal_spi(tx, rx ? rx : unused, n);
}
#define CMD(...) cmd((const uint8_t[]){__VA_ARGS__}, NULL, (int)sizeof((const uint8_t[]){__VA_ARGS__}))

static void write_reg(int address, uint8_t a, int n, uint8_t b) {
    uint8_t tx[5] = {0x0D, (uint8_t)(address >> 8), (uint8_t)address, a, b};
    cmd(tx, NULL, 3 + n);
}

static uint8_t read_reg(int address) {
    uint8_t tx[5] = {0x1D, (uint8_t)(address >> 8), (uint8_t)address, 0, 0}, rx[5] = {0};
    cmd(tx, rx, 5);
    return rx[4];
}

static void packet(int length) { CMD(0x8C, (uint8_t)(preamble_symbols >> 8), (uint8_t)preamble_symbols, 0x00, (uint8_t)length, 0x01, 0x00); }

void hb_radio_standby(void) {
    CMD(0x80, 0x00);
    hal_radio_switch(false, false);
}

int hb_radio_irq(void) {
    uint8_t tx[4] = {0x12}, rx[4] = {0};
    cmd(tx, rx, 4);
    return rx[2] << 8 | rx[3];
}

bool hb_radio_begin(long frequency, int sf, int bw, int cr, int preamble, int net_id, int power) {
    static const struct { long bw; uint8_t code; } widths[] = {{7800, 0x00}, {10400, 0x08}, {15600, 0x01}, {20800, 0x09}, {31250, 0x02},
                                                               {41700, 0x0A}, {62500, 0x03}, {125000, 0x04}, {250000, 0x05}, {500000, 0x06}};
    static const struct { int low, high; uint8_t a, b; } image[] = {{430, 440, 0x6B, 0x6F}, {470, 510, 0x75, 0x81}, {779, 787, 0xC1, 0xC5},
                                                                    {863, 870, 0xD7, 0xDB}, {902, 928, 0xE1, 0xE9}};
    uint8_t status_tx[2] = {0xC0}, status[2] = {0}, code = 0x04;
    hal_radio_reset();
    hb_radio_standby();
    if (!cmd(status_tx, status, 2)) return false;
    int mode = (status[1] >> 4) & 7;
    if (mode != 2 && mode != 3) return false;              /* no SX126x answers */
    CMD(0x97, 0x02, 0x00, 0x01, 0x40);                      /* TCXO on DIO3: 1.8 V, 5 ms */
    hal_sleep_ms(10);
    CMD(0x07, 0, 0);                                        /* clear device errors */
    CMD(0x96, 0x01);                                        /* DC-DC regulator */
    CMD(0x89, 0x7F);                                        /* calibrate everything */
    hal_sleep_ms(10);
    for (size_t i = 0; i < sizeof image / sizeof image[0]; i++)
        if (frequency / 1000000 >= image[i].low - 5 && frequency / 1000000 <= image[i].high + 5) CMD(0x98, image[i].a, image[i].b);
    CMD(0x9D, 0x00);                                        /* DIO2 is not the antenna switch: TXEN and RXEN are */
    CMD(0x8A, 0x01);                                        /* LoRa */
    uint32_t rf = (uint32_t)((uint64_t)frequency * 33554432u / 32000000u);
    CMD(0x86, (uint8_t)(rf >> 24), (uint8_t)(rf >> 16), (uint8_t)(rf >> 8), (uint8_t)rf);
    CMD(0x8F, 0x00, 0x80);
    CMD(0x95, 0x04, 0x07, 0x00, 0x01);                      /* PA of the SX1262/SX1268, up to +22 dBm */
    write_reg(0x08E7, 0x38, 1, 0);                          /* over-current protection 140 mA */
    write_reg(0x08D8, read_reg(0x08D8) | 0x1E, 1, 0);
    if (power < -9) power = -9;
    if (power > 22) power = 22;
    CMD(0x8E, (uint8_t)power, 0x04);                        /* ramp 200 us */
    for (size_t i = 0; i < sizeof widths / sizeof widths[0]; i++)
        if (widths[i].bw == bw) code = widths[i].code;
    CMD(0x8B, (uint8_t)sf, code, (uint8_t)(cr - 4), (1L << sf) * 1000 > 16L * bw ? 1 : 0);
    preamble_symbols = preamble;
    packet(255);
    write_reg(0x0740, (uint8_t)((net_id & 0xF0) | 0x04), 2, (uint8_t)(((net_id & 0x0F) << 4) | 0x04));
    uint8_t quality = read_reg(0x0889);
    write_reg(0x0889, bw == 500000 ? quality & 0xFB : quality | 0x04, 1, 0);
    write_reg(0x0736, read_reg(0x0736) | 0x04, 1, 0);
    CMD(0x08, 0x02, 0x01, 0, 0, 0, 0, 0, 0);                /* interrupts: TX done and timeout */
    CMD(0x02, 0xFF, 0xFF);
    return true;
}

void hb_radio_transmit(const uint8_t *data, int n, int timeout_ms) {
    uint8_t tx[2 + HB_FRAME_MAX] = {0x0E, 0x00};
    uint32_t ticks = (uint32_t)timeout_ms * 64;
    if (n > HB_FRAME_MAX) n = HB_FRAME_MAX;
    CMD(0x80, 0x00);
    packet(n);
    memcpy(tx + 2, data, (size_t)n);
    cmd(tx, NULL, 2 + n);
    CMD(0x02, 0xFF, 0xFF);
    hal_radio_switch(true, false);
    if (ticks > 0xFFFFFF) ticks = 0xFFFFFF;
    CMD(0x83, (uint8_t)(ticks >> 16), (uint8_t)(ticks >> 8), (uint8_t)ticks);
}
