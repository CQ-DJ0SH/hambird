"""The hardware of the transmitter unit, as in hardware/kicad/hambird-transmitter-pico: Raspberry Pi Pico W or
Pico 2 W, E22-400M22S on SPI0, MCP4921 on SPI1 for the PA's gate voltage, two AD8307 behind the coupler,
an NTC on the heat sink, four LEDs. MicroPython only."""
import asyncio
import math
import os
import socket
import struct
import time

import machine
import network
from machine import ADC, SPI, Pin

from .sx126x import SX126x

# GPIO numbers, not pin numbers of the board
LED = {"error": 2, "sync": 3, "tx": 4, "beacon": 5}
DAC_SCK, DAC_SDI, PA_INHIBIT, DAC_CS = 10, 11, 12, 13
TXEN, RXEN, MISO, NSS, SCK, MOSI, NRST, BUSY = 14, 15, 16, 17, 18, 19, 20, 21
ADC_FWD, ADC_REV, ADC_TEMP = 26, 27, 28
NTP_DELTA = 2208988800            # seconds from 1900 to 1970
RESETS = {machine.PWRON_RESET: "power on", machine.WDT_RESET: "watchdog"}


class Board:
    def __init__(self, ssid, password, cal_fwd_db=40.0, cal_rev_db=40.0, watchdog=True):
        self.ssid, self.password, self.cal = ssid, password, (cal_fwd_db, cal_rev_db)
        self.inhibit = Pin(PA_INHIBIT, Pin.IN)                 # released: R8 holds Q1 on, the gate voltage at ground
        self.dac_cs = Pin(DAC_CS, Pin.OUT, value=1)
        self.dac = SPI(1, baudrate=1000000, polarity=0, phase=0, sck=Pin(DAC_SCK), mosi=Pin(DAC_SDI))
        self._dac(0)
        self.leds = {name: Pin(n, Pin.OUT, value=0) for name, n in LED.items()}
        self.off_at = {}
        self.nss, self.nrst, self.busy = Pin(NSS, Pin.OUT, value=1), Pin(NRST, Pin.OUT, value=1), Pin(BUSY, Pin.IN)
        self.txen, self.rxen = Pin(TXEN, Pin.OUT, value=0), Pin(RXEN, Pin.OUT, value=0)
        self.spi = SPI(0, baudrate=2000000, polarity=0, phase=0, sck=Pin(SCK), mosi=Pin(MOSI), miso=Pin(MISO))
        self.radio = SX126x(self._cmd, self._reset, self._switch, tcxo=1.8)
        self.adc = (ADC(ADC_FWD), ADC(ADC_REV), ADC(ADC_TEMP))
        self.wlan = network.WLAN(network.STA_IF)
        self.wdt = machine.WDT(timeout=8000) if watchdog else None
        self.epoch = None                                      # ms since 1970 at mono_ms() == 0

    # -- time
    def mono_ms(self):
        return time.time_ns() // 1000000

    def now_ms(self):
        return None if self.epoch is None else self.epoch + self.mono_ms()

    async def sync_time(self, host):
        """Asks a time server once (SNTP). True when the clock is set."""
        s = None
        try:
            address = socket.getaddrinfo(host, 123)[0][-1]
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setblocking(False)
            sent = self.mono_ms()
            s.sendto(b"\x1b" + bytes(47), address)
            for _ in range(100):
                await asyncio.sleep(0.02)
                try:
                    data = s.recv(48)
                except OSError:
                    continue
                got = self.mono_ms()
                if len(data) < 48 or data[1] == 0:             # stratum 0: the server itself has no time
                    return False
                seconds, fraction = struct.unpack("!II", data[40:48])
                at = (seconds - NTP_DELTA) * 1000 + (fraction * 1000 >> 32) + (got - sent) // 2
                self.epoch = at - got
                return True
        except OSError:
            pass
        finally:
            if s:
                s.close()
        return False

    # -- network
    def online(self):
        return self.wlan.isconnected()

    async def network(self):
        """Returns once the Wi-Fi is up; tries for ever."""
        self.wlan.active(True)
        while not self.wlan.isconnected():
            self.wlan.connect(self.ssid, self.password)
            for _ in range(40):
                if self.wlan.isconnected():
                    break
                await asyncio.sleep(0.5)
            else:
                self.wlan.disconnect()
                await asyncio.sleep(5)

    def wifi_dbm(self):
        try:
            return self.wlan.status("rssi")
        except (OSError, ValueError):
            return None

    # -- the radio chip's bus
    def _cmd(self, data):
        end = time.ticks_add(time.ticks_ms(), 1000)
        while self.busy.value():
            if time.ticks_diff(end, time.ticks_ms()) < 0:
                raise OSError("the chip stays busy")
        out = bytearray(len(data))
        self.nss.value(0)
        try:
            self.spi.write_readinto(data, out)
        finally:
            self.nss.value(1)
        return out

    def _reset(self):
        self.nrst.value(0)
        time.sleep_ms(2)
        self.nrst.value(1)
        time.sleep_ms(10)

    def _switch(self, tx, rx):
        self.txen.value(tx)
        self.rxen.value(rx)

    # -- the power amplifier
    def _dac(self, level):
        word = 0x3000 | (max(0, min(4095, level)) & 0x0FFF)    # unbuffered, gain 1, output on
        self.dac_cs.value(0)
        self.dac.write(bytes((word >> 8, word & 0xFF)))
        self.dac_cs.value(1)

    def pa(self, level):
        """level > 0: gate voltage on at that value of the D/A converter. 0: off and held at ground."""
        if level > 0:
            self._dac(level)
            self.inhibit.init(Pin.OUT, value=0)
        else:
            self.inhibit.init(Pin.IN)
            self._dac(0)

    def _watts(self, adc, cal_db):
        volts = adc.read_u16() * 3.3 / 65535
        dbm = volts / 0.025 - 84 + cal_db                      # AD8307: 25 mV/dB, intercept -84 dBm
        return math.pow(10, (dbm - 30) / 10)

    def power(self):
        """Forward and reflected power at the socket in watts."""
        return self._watts(self.adc[0], self.cal[0]), self._watts(self.adc[1], self.cal[1])

    def temperature(self):
        """Heat sink in degrees C from the 10k NTC (B 3950) against 10k to 3.3 V; None when it is not fitted."""
        raw = self.adc[2].read_u16()
        if raw < 600 or raw > 64900:
            return None
        r = 10000 * raw / (65535 - raw)
        return 1 / (1 / 298.15 + math.log(r / 10000) / 3950) - 273.15

    # -- LEDs, watchdog, names
    def led(self, name, on):
        if name not in self.off_at or time.ticks_diff(self.off_at[name], time.ticks_ms()) < 0:
            self.leds[name].value(on)

    def flash(self, name):
        self.leds[name].value(1)
        self.off_at[name] = time.ticks_add(time.ticks_ms(), 150)

    def feed(self):
        if self.wdt:
            self.wdt.feed()
        for name, at in self.off_at.items():
            if time.ticks_diff(at, time.ticks_ms()) < 0:
                self.leds[name].value(0)

    def name(self):
        return os.uname().machine[:40]

    def restart(self):
        self.pa(0)
        machine.reset()

    def reset_cause(self):
        return RESETS.get(machine.reset_cause(), "reset")
