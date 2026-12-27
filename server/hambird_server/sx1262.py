"""Semtech SX1262 / SX1268 on a Raspberry Pi, through the kernel's spidev and GPIO character devices.
Nothing to install: the SPI transfers and the GPIO lines are plain ioctls.

The pins are BCM numbers. A pin of -1 is not fitted. The interrupt line DIO1 is not used: the chip is asked
for its interrupt flags over SPI, which is exact enough for frames of a tenth of a second and more.
"""
from __future__ import annotations

import ctypes
import fcntl
import os
import struct
import time

# ---- GPIO: character device, uAPI v2 -------------------------------------------------------------------
_GET_LINE = 0xC250B407            # GPIO_V2_GET_LINE_IOCTL, struct gpio_v2_line_request (592 bytes)
_GET_VALUES = 0xC010B40E          # GPIO_V2_LINE_GET_VALUES_IOCTL
_SET_VALUES = 0xC010B40F          # GPIO_V2_LINE_SET_VALUES_IOCTL
_INPUT, _OUTPUT = 1 << 2, 1 << 3


class Pin:
    """One GPIO line, requested from the kernel for as long as the object lives."""

    def __init__(self, chip: str, line: int, output: bool, value: int = 0) -> None:
        req = bytearray(592)
        struct.pack_into("I", req, 0, line)
        req[256:256 + 7] = b"hambird"
        struct.pack_into("Q", req, 288, _OUTPUT if output else _INPUT)
        if output:                # the level the line takes at once: attribute 2, output values
            struct.pack_into("I", req, 296, 1)
            struct.pack_into("IIQQ", req, 320, 2, 0, value & 1, 1)
        struct.pack_into("I", req, 560, 1)
        fd = os.open(chip, os.O_RDONLY | os.O_CLOEXEC)
        try:
            fcntl.ioctl(fd, _GET_LINE, req)
        finally:
            os.close(fd)
        self.fd = struct.unpack_from("i", req, 588)[0]

    def set(self, value: int) -> None:
        fcntl.ioctl(self.fd, _SET_VALUES, struct.pack("QQ", value & 1, 1))

    def get(self) -> int:
        buf = bytearray(struct.pack("QQ", 0, 1))
        fcntl.ioctl(self.fd, _GET_VALUES, buf)
        return struct.unpack_from("Q", buf)[0] & 1

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1


# ---- SPI: spidev ----------------------------------------------------------------------------------------
_SPI_MESSAGE = 0x40206B00         # SPI_IOC_MESSAGE(1)
_SPI_WR_MODE = 0x40016B01
_SPI_WR_SPEED = 0x40046B04
SPI_HZ = 2_000_000


class Spi:
    def __init__(self, bus: int, device: int) -> None:
        self.fd = os.open(f"/dev/spidev{bus}.{device}", os.O_RDWR | os.O_CLOEXEC)
        fcntl.ioctl(self.fd, _SPI_WR_MODE, struct.pack("B", 0))
        fcntl.ioctl(self.fd, _SPI_WR_SPEED, struct.pack("I", SPI_HZ))

    def transfer(self, data: bytes) -> bytes:
        n = len(data)
        tx, rx = ctypes.create_string_buffer(bytes(data), n), ctypes.create_string_buffer(n)
        msg = struct.pack("QQIIHBBBBBB", ctypes.addressof(tx), ctypes.addressof(rx), n, SPI_HZ, 0, 8, 0, 0, 0, 0, 0)
        fcntl.ioctl(self.fd, _SPI_MESSAGE, msg)
        return rx.raw

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1


# ---- The chip -------------------------------------------------------------------------------------------
BANDWIDTHS = {7800: 0x00, 10400: 0x08, 15600: 0x01, 20800: 0x09, 31250: 0x02, 41700: 0x0A, 62500: 0x03,
              125000: 0x04, 250000: 0x05, 500000: 0x06}
TCXO_VOLTS = {1.6: 0, 1.7: 1, 1.8: 2, 2.2: 3, 2.4: 4, 2.7: 5, 3.0: 6, 3.3: 7}
IRQ_TX_DONE, IRQ_RX_DONE, IRQ_PREAMBLE, IRQ_HEADER_ERR, IRQ_CRC_ERR, IRQ_TIMEOUT = 1, 2, 4, 0x20, 0x40, 0x200
MODES = {2: "standby", 3: "standby (xosc)", 4: "synthesiser", 5: "receiving", 6: "transmitting"}
# image calibration, by band (data sheet 9.2.1)
_IMAGE = ((430e6, 440e6, 0x6B, 0x6F), (470e6, 510e6, 0x75, 0x81), (779e6, 787e6, 0xC1, 0xC5),
          (863e6, 870e6, 0xD7, 0xDB), (902e6, 928e6, 0xE1, 0xE9))
DEFAULT_PINS = {"spi_bus": 0, "spi_device": 0, "gpio_chip": "/dev/gpiochip0", "cs": 21, "reset": 18, "busy": 20,
                "txen": 13, "rxen": 12, "tcxo": 0.0, "dio2_rf": False}       # the Waveshare SX1262 HAT


def sync_bytes(net_id: int) -> tuple[int, int]:
    """The one-byte LoRa sync word as the two register bytes of an SX126x, as RadioLib maps it (0x12 -> 0x14 0x24)."""
    return (net_id & 0xF0) | 0x04, ((net_id & 0x0F) << 4) | 0x04


class RadioError(RuntimeError):
    pass


class SX1262:
    def __init__(self, pins: dict) -> None:
        p = {**DEFAULT_PINS, **pins}
        self.p, self.lines = p, {}
        self.spi = Spi(int(p["spi_bus"]), int(p["spi_device"]))
        try:
            for name, output, value in (("cs", True, 1), ("reset", True, 1), ("txen", True, 0), ("rxen", True, 0),
                                        ("busy", False, 0)):
                if int(p[name]) >= 0:
                    self.lines[name] = Pin(p["gpio_chip"], int(p[name]), output, value)
        except Exception:
            self.close()
            raise
        self.bw = 125000

    def close(self) -> None:
        try:
            if self.spi.fd >= 0 and "reset" in self.lines:
                self.standby()
        except Exception:  # noqa: BLE001 - closing anyway
            pass
        for line in self.lines.values():
            line.close()
        self.lines = {}
        self.spi.close()

    # -- transport
    def _wait(self) -> None:
        busy = self.lines.get("busy")
        if not busy:
            time.sleep(0.001)
            return
        end = time.monotonic() + 1.0
        while busy.get():
            if time.monotonic() > end:
                raise RadioError("the chip stays busy: no answer on the BUSY line")
            time.sleep(0.0002)

    def cmd(self, *data: int) -> bytes:
        self._wait()
        cs = self.lines.get("cs")
        if cs:
            cs.set(0)
        try:
            return self.spi.transfer(bytes(data))
        finally:
            if cs:
                cs.set(1)

    def write_reg(self, address: int, *values: int) -> None:
        self.cmd(0x0D, address >> 8, address & 0xFF, *values)

    def read_reg(self, address: int, n: int = 1) -> bytes:
        return self.cmd(0x1D, address >> 8, address & 0xFF, 0, *([0] * n))[4:]

    def _switch(self, tx: int, rx: int) -> None:
        if "txen" in self.lines:
            self.lines["txen"].set(tx)
        if "rxen" in self.lines:
            self.lines["rxen"].set(rx)

    # -- set-up
    def reset(self) -> None:
        if "reset" in self.lines:
            self.lines["reset"].set(0)
            time.sleep(0.002)
            self.lines["reset"].set(1)
        time.sleep(0.01)
        self._wait()

    def begin(self, frequency: int, sf: int, bw: int, cr: int, preamble: int, net_id: int, power: int) -> str:
        """Resets and configures the chip for LoRa. Returns the version text it reports; raises RadioError
        when nothing answers."""
        self.reset()
        self.standby()
        status = self.status()
        if status["mode_code"] not in (2, 3):
            raise RadioError(f"no SX126x answers on the SPI bus (status 0x{status['raw']:02x})")
        version = bytes(b for b in self.read_reg(0x0320, 16) if 32 <= b < 127).decode().strip()
        tcxo = float(self.p["tcxo"])
        if tcxo:
            self.cmd(0x97, TCXO_VOLTS[min(TCXO_VOLTS, key=lambda v: abs(v - tcxo))], 0x00, 0x01, 0x40)   # 5 ms
            time.sleep(0.01)
        self.cmd(0x07, 0, 0)                               # clear device errors
        self.cmd(0x96, 0x01)                               # DC-DC regulator
        self.cmd(0x89, 0x7F)                               # calibrate everything
        time.sleep(0.01)
        for low, high, a, b in _IMAGE:
            if low - 5e6 <= frequency <= high + 5e6:
                self.cmd(0x98, a, b)
                break
        self.cmd(0x9D, 1 if self.p["dio2_rf"] else 0)
        self.cmd(0x8A, 0x01)                               # LoRa
        self.cmd(0x86, *int(frequency * 33554432 / 32000000).to_bytes(4, "big"))
        self.cmd(0x8F, 0x00, 0x80)                         # buffer: TX at 0, RX at 0x80
        self.cmd(0x95, 0x04, 0x07, 0x00, 0x01)             # PA of the SX1262/SX1268, up to +22 dBm
        self.write_reg(0x08E7, 0x38)                       # over-current protection 140 mA
        self.write_reg(0x08D8, self.read_reg(0x08D8)[0] | 0x1E)      # antenna mismatch workaround (15.2)
        self.cmd(0x8E, max(-9, min(22, power)) & 0xFF, 0x04)         # ramp 200 us
        self.bw = bw
        ldro = 1 if (1 << sf) / bw > 0.016 else 0
        self.cmd(0x8B, sf, BANDWIDTHS[bw], cr - 4, ldro)
        self.preamble = preamble
        self._packet(255)
        self.write_reg(0x0740, *sync_bytes(net_id))
        self.write_reg(0x08AC, 0x96)                       # boosted receive gain
        quality = self.read_reg(0x0889)[0]                 # modulation quality workaround at 500 kHz (15.1)
        self.write_reg(0x0889, quality & 0xFB if bw == 500000 else quality | 0x04)
        self.write_reg(0x0736, self.read_reg(0x0736)[0] | 0x04)      # standard IQ (15.4)
        mask = IRQ_TX_DONE | IRQ_RX_DONE | IRQ_HEADER_ERR | IRQ_CRC_ERR | IRQ_TIMEOUT
        self.cmd(0x08, mask >> 8, mask & 0xFF, 0, 0, 0, 0, 0, 0)
        self.clear_irq()
        return version

    def _packet(self, length: int) -> None:
        self.cmd(0x8C, self.preamble >> 8, self.preamble & 0xFF, 0x00, length, 0x01, 0x00)

    # -- state
    def status(self) -> dict:
        raw = self.cmd(0xC0, 0)[1]
        return {"raw": raw, "mode_code": (raw >> 4) & 7, "mode": MODES.get((raw >> 4) & 7, "?"), "command": (raw >> 1) & 7}

    def errors(self) -> int:
        r = self.cmd(0x17, 0, 0, 0)
        return (r[2] << 8) | r[3]

    def irq(self) -> int:
        r = self.cmd(0x12, 0, 0, 0)
        return (r[2] << 8) | r[3]

    def clear_irq(self) -> None:
        self.cmd(0x02, 0xFF, 0xFF)

    def rssi(self) -> float:
        """The level on the channel right now in dBm; only meaningful while receiving."""
        return -self.cmd(0x15, 0, 0)[2] / 2

    # -- operation
    def standby(self) -> None:
        self.cmd(0x80, 0x00)
        self._switch(0, 0)

    def transmit(self, data: bytes, timeout_s: float) -> None:
        """Starts sending; done when irq() shows IRQ_TX_DONE. The chip gives up by itself after timeout_s."""
        self.cmd(0x80, 0x00)
        self._packet(len(data))
        self.cmd(0x0E, 0x00, *data)
        self.clear_irq()
        self._switch(1, 0)
        self.cmd(0x83, *min(0xFFFFFF, int(timeout_s * 64000)).to_bytes(3, "big"))

    def receive(self) -> None:
        """Listens until told otherwise."""
        self.cmd(0x80, 0x00)
        self._packet(255)
        self.clear_irq()
        self._switch(0, 1)
        self.cmd(0x82, 0xFF, 0xFF, 0xFF)

    def read_packet(self) -> tuple[bytes, float, float]:
        """The frame just received, with its level in dBm and its signal-to-noise ratio in dB."""
        r = self.cmd(0x13, 0, 0, 0)
        length, start = r[2], r[3]
        data = self.cmd(0x1E, start, 0, *([0] * length))[3:] if length else b""
        s = self.cmd(0x14, 0, 0, 0, 0)
        snr = (s[3] - 256 if s[3] > 127 else s[3]) / 4
        return bytes(data), -s[2] / 2, snr
