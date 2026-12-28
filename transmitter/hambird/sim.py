"""A board that is not there: for the tests and for trying the unit against a HamBird server on a desk
(tools/simulate.py). Frames "sent" take as long as on the air; power, SWR and temperature are made up from
the level set and can be bent to try the guards."""
import asyncio
import time


class Radio:
    def __init__(self, board):
        self.board, self.until, self.frames, self.broken = board, 0, [], False

    def begin(self, *settings):
        if self.broken:
            raise RuntimeError("no SX126x answers (simulated)")
        self.settings = settings
        return "simulated radio"

    def transmit(self, data, timeout_ms):
        from .protocol import airtime_ms
        f, sf, bw, cr, preamble = self.settings[:5]
        self.until = self.board.mono_ms() + (airtime_ms(len(data), sf, bw, cr, preamble) if self.board.real_time else 0)
        self.frames.append((bytes(data), self.board.level))

    def irq(self):
        return 1 if self.board.mono_ms() >= self.until else 0

    def standby(self):
        pass


class Board:
    def __init__(self, real_time=True):
        self.real_time, self.level, self.leds, self.flashes = real_time, 0, {}, 0
        self.swr, self.temp, self.clock, self.offset = 1.25, 38.0, True, 0
        self.radio = Radio(self)

    def mono_ms(self):
        return time.time_ns() // 1000000 + self.offset

    def now_ms(self):
        return self.mono_ms() if self.clock else None

    def pa(self, level):
        self.level = level

    def power(self):
        """Forward and reflected power in watts: 100 mW drive alone, up to 30 W with the amplifier."""
        fwd = 0.1 + 30.0 * min(1.0, self.level / 3200) ** 2 if self.level else 0.1
        r = (self.swr - 1) / (self.swr + 1)
        return fwd, fwd * r * r

    def temperature(self):
        return self.temp

    def wifi_dbm(self):
        return -58

    def led(self, name, on):
        self.leds[name] = on

    def flash(self, name):
        self.flashes += 1

    def feed(self):
        pass

    def online(self):
        return True

    async def network(self):
        pass

    async def sync_time(self, host):
        return True

    def name(self):
        return "simulated board"

    def restart(self):
        self.restarted = True
        if self.real_time:                    # on a desk: the program ends where a Pico would restart
            print("restart", flush=True)
            import os
            os._exit(0)
        raise SystemExit(0)

    def reset_cause(self):
        return "power on"
