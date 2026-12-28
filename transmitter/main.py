"""HamBird transmitter unit: started by MicroPython after power-on. Settings of this unit are in config.py
(copy config.example.py). This file and bootcheck.py are not replaced by a firmware update over Wi-Fi: they
hold the way back. A firmware that does not start, or ends, leads to a restart, and after three starts
without an answer from the server to the firmware before it."""
import sys
import time

import machine

import bootcheck

note = bootcheck.check()
try:
    from hambird import start
    start.run(note)
except KeyboardInterrupt:
    raise
except Exception as e:                # noqa: BLE001
    sys.print_exception(e)
time.sleep(5)
machine.reset()
