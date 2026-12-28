"""Starts the unit with the settings in config.py. Called by main.py, which stays the same over firmware updates."""
import asyncio
import binascii

import machine

import config
from .board import Board
from .unit import Unit


def run(boot_note=""):
    board = Board(config.WIFI_SSID, config.WIFI_PASSWORD, getattr(config, "CAL_FWD_DB", 40.0), getattr(config, "CAL_REV_DB", 40.0),
                  watchdog=getattr(config, "WATCHDOG", True))
    unit_id = getattr(config, "UNIT_ID", "") or "pico-" + binascii.hexlify(machine.unique_id()).decode()[-6:]
    unit = Unit(board, config.SERVER, binascii.unhexlify(config.KEY), unit_id, getattr(config, "NTP", "pool.ntp.org"), boot_note=boot_note)
    try:
        asyncio.run(unit.run())
    finally:
        board.pa(0)               # whatever ended the program: the amplifier is off
