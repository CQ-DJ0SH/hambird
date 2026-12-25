#!/usr/bin/env python3
"""Generates hambird-transmitter/hambird-transmitter.kicad_sch.   Usage:  python3 gen_transmitter.py"""
from schgen import *

start("hambird-transmitter", power={"+5V", "+3V3"})

# Modules: the pin numbers depend on the module chosen, so only the names are shown
make_box("DCDC_Module", "U", "Step-down converter module 12 V to 5 V, 3 A",
         [("IN", "IN", "power_in")], [("OUT", "OUT", "power_out")], [("GND", "GND", "power_in")], half=7.62, numbers=False)
make_box("USB_Audio", "U", "USB audio adapter, microphone input; connected to the Raspberry Pi by USB",
         [("IN", "IN", I), ("GND", "GND", P)], [], half=7.62, numbers=False)
make_box("Raspberry_Pi_GPIO", "U", "Raspberry Pi, 40-pin header, only the pins used",
         [("2", "5V", "power_in"), ("6", "GND", "power_in"), ("16", "GPIO23", O), ("12", "GPIO18", O), ("7", "GPIO4", B)],
         [("19", "GPIO10 MOSI", O), ("21", "GPIO9 MISO", I), ("23", "GPIO11 SCLK", O), ("24", "GPIO8 CE0", O),
          ("18", "GPIO24", I), ("22", "GPIO25", I), ("15", "GPIO22", O)], half=12.7)
make_box("SX1268_Module", "U", "SX1268 module with TCXO, +22 dBm, e.g. Ebyte E22-400M22S",
         [("MOSI", "MOSI", I), ("MISO", "MISO", O), ("SCK", "SCK", I), ("NSS", "NSS", I), ("BUSY", "BUSY", O),
          ("DIO1", "DIO1", O), ("NRST", "NRST", I), ("VCC", "VCC", "power_in")],
         [("ANT", "ANT", P), ("DIO2", "DIO2", O), ("TXEN", "TXEN", I), ("RXEN", "RXEN", I)],
         [("GND", "GND", "power_in")], numbers=False)
make_box("RA60H3847M1", "U", "Mitsubishi RF power module 378-470 MHz, 60 W, 12.5 V",
         [("1", "Pin", I), ("2", "VGG", I), ("3", "VDD", "power_in")], [("4", "Pout", O)], [("5", "GND", "power_in")])

def pot(ref, value, x, y, a, wiper, b, **kw):
    part("Device:R_Potentiometer", ref, value, x, y, {"1": a, "2": wiper, "3": b}, props_at=(x - 9, y - 1.27, x - 9, y + 1.27), **kw)

# =============================================================== POWER SUPPLY
box(15, 20, 405, 82, "Power supply: 12.5 V, at least 15 A")
part("Connector_Generic:Conn_01x02", "J1", "12.5 V in", 30, 50, {"1": "VIN", "2": "GND"}, r=180, props_at=(40, 40, 40, 42.5))
part("Device:Fuse", "F1", "20 A", 52, 50, {"1": "VIN", "2": "+12V5"})
part("Device:D_Zener", "D1", "SMBJ15A", 84, 50, {"1": "+12V5", "2": "GND"}, r=180, footprint="Diode_SMD:D_SMB", props_at=(88, 43, 88, 45.5))
part("Device:C_Polarized", "C4", "1000u 25V", 106, 50, {"1": "+12V5", "2": "GND"})
flag("+12V5", 130, 46); flag("GND", 142, 46)
part("hambird:DCDC_Module", "U5", "DC/DC 12 V to 5 V, 3 A", 172, 50, {"IN": "+12V5", "OUT": "+5V", "GND": "GND"}, stub=5.08, props_at=(162, 40, 162, 42.5))
part("Device:C_Polarized", "C6", "220u", 204, 50, {"1": "+5V", "2": "GND"})
cap("C7", "1u", 222, 50, "+5V")
part("Regulator_Linear:AP2112K-3.3", "U6", "AP2112K-3.3", 262, 50, {"1": "+5V", "3": "+5V", "2": "GND", "5": "+3V3"},
     footprint="Package_TO_SOT_SMD:SOT-23-5", stub=5.08, stubs={"3": 12.7}, props_at=(254, 40, 254, 42.5))
cap("C8", "10u", 296, 50, "+3V3", fp=FP_C6)
cap("C9", "100n", 310, 50, "+3V3")
text("F1 sits between the connector (VIN) and +12V5.\nD1 clamps transients on the supply.", 326, 44, 1.3)

# =============================================================== CONTROL
box(15, 87, 262, 200, "Control: Raspberry Pi, audio from the repeater receiver, SX1268 module")
part("Connector_Generic:Conn_01x02", "J3", "AF from repeater RX", 30, 120, {"1": "AF_IN", "2": "AF_RET"}, r=180, props_at=(50, 99, 50, 101.5))
pot("RV2", "10k", 56, 120, "AF_IN", "AF_LEVEL", "AF_RET")
part("Device:Transformer_1P_1S", "T1", "600R 1:1", 86, 120, {"1": "AF_LEVEL", "2": "AF_RET", "3": "AUDIO_GND", "4": "AUDIO_IN"}, props_at=(80, 108, 80, 110.5))
part("hambird:USB_Audio", "U7", "USB audio adapter", 146, 118, {"IN": "AUDIO_IN", "GND": "AUDIO_GND"}, stub=5.08, props_at=(138, 108, 138, 110.5))
text("U7 plugs into a USB port of U1. T1 isolates the receiver.", 22, 140, 1.3)
part("hambird:Raspberry_Pi_GPIO", "U1", "Raspberry Pi Zero 2 W", 100, 170,
     {"2": "+5V", "6": "GND", "16": "PA_EN", "12": "FAN_PWM", "7": "1WIRE",
      "19": "SPI_MOSI", "21": "SPI_MISO", "23": "SPI_SCK", "24": "SPI_NSS", "18": "LORA_BUSY", "22": "LORA_DIO1", "15": "LORA_NRST"},
     stub=5.08, stubs={"6": 12.7}, props_at=(88, 154, 88, 156.5))
part("hambird:SX1268_Module", "U2", "SX1268 module (E22-400M22S)", 196, 150,
     {"MOSI": "SPI_MOSI", "MISO": "SPI_MISO", "SCK": "SPI_SCK", "NSS": "SPI_NSS", "BUSY": "LORA_BUSY", "DIO1": "LORA_DIO1",
      "NRST": "LORA_NRST", "VCC": "+3V3", "GND": "GND", "ANT": "RF_DRV", "DIO2": "TXEN", "TXEN": "TXEN", "RXEN": "GND"},
     stub=5.08, stubs={"VCC": 22.86, "RXEN": 17.78}, props_at=(186, 134, 186, 136.5))
text("DIO2 drives TXEN: the module switches\nits antenna switch itself. RXEN to ground.", 186, 180, 1.3)

# =============================================================== PA SUPPLY AND BIAS
box(267, 87, 405, 152, "PA supply and gate bias")
cap("C14", "1u", 280, 112, "+12V5", fp=FP_C6)
part("Regulator_Linear:MIC5205-5.0YM5", "U4", "MIC5205-5.0", 310, 112, {"1": "+12V5", "3": "PA_EN", "2": "GND", "5": "V5_BIAS"},
     footprint="Package_TO_SOT_SMD:SOT-23-5", stub=5.08, props_at=(302, 101, 302, 103.5))
cap("C15", "2u2", 344, 112, "V5_BIAS", fp=FP_C6)
pot("RV1", "1k", 362, 112, "V5_BIAS", "VGG", "GND")
cap("C16", "100n", 388, 112, "VGG")
res("R4", "100k", 280, 138, "PA_EN", "GND")
part("Device:C_Polarized", "C17", "470u", 300, 138, {"1": "+12V5", "2": "GND"})
cap("C18", "100n", 316, 138, "+12V5")
cap("C19", "1n", 330, 138, "+12V5")
text("C17 to C19 at the VDD pin of U3.\nRV1 sets VGG: 5 V nominal, 6 V absolute maximum.", 342, 134, 1.3)

# =============================================================== FAN AND TEMPERATURE
box(267, 157, 405, 200, "Fan and temperature")
part("Motor:Fan", "M1", "Fan 12 V", 282, 180, {"1": "+12V5", "2": "FAN_D"}, props_at=(286, 178, 286, 180.5))
part("Device:D", "D2", "1N4148", 312, 174, {"1": "+12V5", "2": "FAN_D"}, footprint=FP_D, props_at=(308, 167, 308, 169.5))
part("Transistor_FET:Q_NMOS_GSD", "Q1", "IRLML6344", 338, 180, {"1": "FAN_PWM", "3": "FAN_D", "2": "GND"},
     footprint="Package_TO_SOT_SMD:SOT-23", props_at=(344, 178.7, 344, 181.3))
res("R8", "4k7", 366, 180, "+3V3", "1WIRE")
part("Sensor_Temperature:DS18B20", "U8", "DS18B20", 388, 180, {"3": "+3V3", "2": "1WIRE", "1": "GND"}, props_at=(366, 160, 366, 162.5))

# =============================================================== RF PATH
box(15, 205, 292, 282, "RF path: 3 dB attenuator, low-pass fc approx. 500 MHz, PA module, N socket")
res("R1", "300R", 28, 240, "RF_DRV", "GND")
res("R2", "18R", 42, 240, "RF_DRV", "RF_ATT")
res("R3", "300R", 56, 240, "RF_ATT", "GND")
cap("C1", "6p8", 76, 240, "RF_ATT")
part(L, "L1", "22n", 90, 240, {"1": "RF_ATT", "2": "RF_LPF"})
cap("C2", "12p", 104, 240, "RF_LPF")
part(L, "L2", "22n", 118, 240, {"1": "RF_LPF", "2": "RF_PA_IN"})
cap("C3", "6p8", 132, 240, "RF_PA_IN")
part("hambird:RA60H3847M1", "U3", "RA60H3847M1", 180, 240, {"1": "RF_PA_IN", "2": "VGG", "3": "+12V5", "4": "RF_OUT", "5": "GND"},
     stub=5.08, props_at=(170, 226, 170, 228.5))
part("Connector:Conn_Coaxial", "J2", "N socket", 236, 240, {"1": "RF_OUT", "2": "GND"}, props_at=(240, 236, 240, 238.5))
text("Levels: SX1268 +22 dBm max. -> approx. +18.5 dBm at the PA input -> approx. 60 W (+48 dBm) at J2.\n"
     "External, on site: coax 50 Ohm -> cavity band-pass 70 cm (mandatory) -> omni antenna.", 22, 266, 1.3)

# =============================================================== NOTES
box(297, 205, 405, 250, "Notes")
text(
    "0) U3: flange = ground. U8 sits on the heat sink.\n"
    "1) Draft for discussion, not built, no layout. Values are\n"
    "   starting points; the RF section has not been measured.\n"
    "2) RA60H3847M1 input limit: 100 mW. Rated output needs\n"
    "   about 50 mW: set the TX level to +20 dBm in software.\n"
    "3) Sequence: PA_EN on (VGG) -> 10 ms -> SX1268 transmits\n"
    "   -> end of frame -> PA_EN off. R4 keeps the PA off at boot.\n"
    "4) U3 on a heat sink: 60 W RF means about 150 W DC input.\n"
    "5) 50 Ohm RF traces, C1 to C3 NP0/C0G, high-Q L1, L2.\n"
    "6) U2, U5, U7 are modules: pin numbers depend on the type.\n"
    "7) PWR_FLAG symbols are not parts (ERC only).", 300, 213, 1.2)

finish("HamBird transmitter", "1.0", "CSS paging transmitter 434.900 MHz, Raspberry Pi, SX1268, RA60H3847M1")
