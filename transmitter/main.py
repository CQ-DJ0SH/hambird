"""HamBird transmitter unit: started by MicroPython after power-on. Settings of this unit are in config.py
(copy config.example.py)."""
import asyncio
import binascii

import machine

import config
from hambird.board import Board
from hambird.unit import Unit

board = Board(config.WIFI_SSID, config.WIFI_PASSWORD, getattr(config, "CAL_FWD_DB", 40.0), getattr(config, "CAL_REV_DB", 40.0))
unit_id = getattr(config, "UNIT_ID", "") or "pico-" + binascii.hexlify(machine.unique_id()).decode()[-6:]
unit = Unit(board, config.SERVER, binascii.unhexlify(config.KEY), unit_id, getattr(config, "NTP", "pool.ntp.org"))
try:
    asyncio.run(unit.run())
finally:
    board.pa(0)                   # whatever ended the program: the amplifier is off
