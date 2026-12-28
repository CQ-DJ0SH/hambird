#!/usr/bin/env python3
"""Runs the unit's firmware on a desk, with a board that is not there, against a HamBird server:

    python3 tools/simulate.py ws://127.0.0.1:8460/ws/transmitter <key> [swr] [temperature]

Nothing is transmitted. Power, SWR and temperature are made up; give an SWR or a temperature above the limit
to see the unit's guards at work."""
import asyncio
import binascii
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from hambird.sim import Board          # noqa: E402
from hambird.unit import Unit          # noqa: E402

if len(sys.argv) < 3:
    sys.exit(__doc__)
board = Board()
if len(sys.argv) > 3:
    board.swr = float(sys.argv[3])
if len(sys.argv) > 4:
    board.temp = float(sys.argv[4])
unit = Unit(board, sys.argv[1], binascii.unhexlify(sys.argv[2]), "sim-1", data_dir=tempfile.mkdtemp() + "/")
asyncio.run(unit.run())
