# Copy to config.py and fill in. config.py stays on the unit and out of the repository.
WIFI_SSID = "my network"
WIFI_PASSWORD = "..."
SERVER = "ws://192.168.1.10:8460/ws/transmitter"     # the HamBird server; shown in its dashboard
KEY = "0000000000000000000000000000000000000000000000000000000000000000"   # from the dashboard: Create new key
NTP = "pool.ntp.org"              # a time server; one in the local network is more exact
UNIT_ID = ""                      # a name for the dashboard; empty: taken from the board's serial number
CAL_FWD_DB = 40.0                 # dB from the socket to the forward detector (coupler 20 dB + pad 20 dB), by measurement
CAL_REV_DB = 40.0
WATCHDOG = True                   # False while working on the unit over USB: no restart after 8 s without the program
