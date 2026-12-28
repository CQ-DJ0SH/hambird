"""Semtech SX1262 / SX1268 (here: Ebyte E22-400M22S). Mirrors server/hambird_server/sx1262.py; the bus is
handed in, so the same code runs on the Pico and in the tests.

cmd(data) sends a command and returns what came back (it waits for BUSY and drives NSS); reset() pulses NRST;
switch(tx, rx) sets TXEN and RXEN."""
import time

BANDWIDTHS = {7800: 0x00, 10400: 0x08, 15600: 0x01, 20800: 0x09, 31250: 0x02, 41700: 0x0A, 62500: 0x03,
              125000: 0x04, 250000: 0x05, 500000: 0x06}
IRQ_TX_DONE, IRQ_TIMEOUT = 1, 0x200
_IMAGE = ((430, 440, 0x6B, 0x6F), (470, 510, 0x75, 0x81), (779, 787, 0xC1, 0xC5), (863, 870, 0xD7, 0xDB), (902, 928, 0xE1, 0xE9))
_TCXO = ((16, 0), (17, 1), (18, 2), (22, 3), (24, 4), (27, 5), (30, 6), (33, 7))      # tenths of a volt


class RadioError(Exception):
    pass


class SX126x:
    def __init__(self, cmd, reset, switch, tcxo=1.8, dio2_rf=False):
        self._cmd, self._reset, self._switch, self.tcxo, self.dio2_rf = cmd, reset, switch, tcxo, dio2_rf
        self.preamble = 8

    def cmd(self, *data):
        return self._cmd(bytes(data))

    def write_reg(self, address, *values):
        self.cmd(0x0D, address >> 8, address & 0xFF, *values)

    def read_reg(self, address, n=1):
        return self.cmd(0x1D, address >> 8, address & 0xFF, 0, *([0] * n))[4:]

    def begin(self, frequency, sf, bw, cr, preamble, net_id, power):
        """Resets and configures the chip. Returns the version text it reports; RadioError when nothing answers."""
        self._reset()
        self.standby()
        raw = self.cmd(0xC0, 0)[1]
        if (raw >> 4) & 7 not in (2, 3):
            raise RadioError("no SX126x answers (status 0x%02x)" % raw)
        version = bytes([b for b in self.read_reg(0x0320, 16) if 32 <= b < 127]).decode().strip()
        if self.tcxo:
            tenths = int(self.tcxo * 10 + 0.5)
            code = min(_TCXO, key=lambda v: abs(v[0] - tenths))[1]
            self.cmd(0x97, code, 0x00, 0x01, 0x40)         # 5 ms
            time.sleep(0.01)
        self.cmd(0x07, 0, 0)                               # clear device errors
        self.cmd(0x96, 0x01)                               # DC-DC regulator
        self.cmd(0x89, 0x7F)                               # calibrate everything
        time.sleep(0.01)
        mhz = frequency // 1000000
        for low, high, a, b in _IMAGE:
            if low - 5 <= mhz <= high + 5:
                self.cmd(0x98, a, b)
                break
        self.cmd(0x9D, 1 if self.dio2_rf else 0)
        self.cmd(0x8A, 0x01)                               # LoRa
        self.cmd(0x86, *(frequency * 33554432 // 32000000).to_bytes(4, "big"))
        self.cmd(0x8F, 0x00, 0x80)
        self.cmd(0x95, 0x04, 0x07, 0x00, 0x01)             # PA of the SX1262/SX1268, up to +22 dBm
        self.write_reg(0x08E7, 0x38)                       # over-current protection 140 mA
        self.write_reg(0x08D8, self.read_reg(0x08D8)[0] | 0x1E)
        self.cmd(0x8E, max(-9, min(22, power)) & 0xFF, 0x04)         # ramp 200 us
        ldro = 1 if (1 << sf) * 1000 > 16 * bw else 0
        self.cmd(0x8B, sf, BANDWIDTHS[bw], cr - 4, ldro)
        self.preamble = preamble
        self._packet(255)
        self.write_reg(0x0740, (net_id & 0xF0) | 0x04, ((net_id & 0x0F) << 4) | 0x04)
        quality = self.read_reg(0x0889)[0]
        self.write_reg(0x0889, quality & 0xFB if bw == 500000 else quality | 0x04)
        self.write_reg(0x0736, self.read_reg(0x0736)[0] | 0x04)
        mask = IRQ_TX_DONE | IRQ_TIMEOUT
        self.cmd(0x08, mask >> 8, mask & 0xFF, 0, 0, 0, 0, 0, 0)
        self.clear_irq()
        return version

    def _packet(self, length):
        self.cmd(0x8C, self.preamble >> 8, self.preamble & 0xFF, 0x00, length, 0x01, 0x00)

    def irq(self):
        r = self.cmd(0x12, 0, 0, 0)
        return (r[2] << 8) | r[3]

    def clear_irq(self):
        self.cmd(0x02, 0xFF, 0xFF)

    def standby(self):
        self.cmd(0x80, 0x00)
        self._switch(0, 0)

    def transmit(self, data, timeout_ms):
        """Starts sending; done when irq() shows IRQ_TX_DONE. The chip gives up by itself after timeout_ms."""
        self.cmd(0x80, 0x00)
        self._packet(len(data))
        self.cmd(0x0E, 0x00, *data)
        self.clear_irq()
        self._switch(1, 0)
        self.cmd(0x83, *min(0xFFFFFF, timeout_ms * 64).to_bytes(3, "big"))
