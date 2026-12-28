#!/usr/bin/env python3
"""Generates hambird-transmitter-pico/hambird-transmitter-pico.kicad_sch.   Usage:  python3 gen_transmitter_pico.py

The transmitter as a unit of its own: a Raspberry Pi Pico 2 W with the SX1268 module, the PA module
with its gate voltage from a D/A converter, a low-pass, a directional coupler with two detectors for forward and
reflected power, and four LEDs. The HamBird server controls it over Wi-Fi (see docs/transmitter-api.md).
The ICs and the DC/DC converter are surface-mount (SOIC-8), the passive parts through-hole."""
from schgen import *

start("hambird-transmitter-pico", power={"+5V", "+3V3"})

FP_RT = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"
FP_CT = "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm"
FP_CHIP = "Capacitor_SMD:C_1210_3225Metric"         # porcelain RF chip capacitor, the one SMD part of the RF path
def rt(ref, value, x, y, a, b, **kw):
    part(R, ref, value, x, y, {"1": a, "2": b}, footprint=FP_RT, **kw)
def ct(ref, value, x, y, a, b="GND", fp=FP_CT, **kw):
    part(C, ref, value, x, y, {"1": a, "2": b}, footprint=fp, **kw)

# Modules and ICs drawn as boxes
make_box("DCDC_Isolated", "U", "Isolated DC/DC converter 9-18 V to 5 V, 3 W, surface-mount, e.g. Traco TES 3-1211",
         [("+VIN", "+Vin", "power_in"), ("-VIN", "-Vin", "power_in")], [("+VOUT", "+Vout", "power_out"), ("-VOUT", "-Vout", "power_in")],
         half=10.16, numbers=False)
make_box("Pico_W", "U", "Raspberry Pi Pico 2 W on two 20-pin socket strips, only the pins used",
         [("39", "VSYS", "power_in"), ("36", "3V3 OUT", "power_out"), ("38", "GND", "power_in"), ("33", "AGND", "power_in"), ("30", "RUN", I),
          ("4", "GP2", O), ("5", "GP3", O), ("6", "GP4", O), ("7", "GP5", O), ("9", "GP6", I),
          ("31", "GP26 ADC0", I), ("32", "GP27 ADC1", I), ("34", "GP28 ADC2", I)],
         [("25", "GP19 SPI0 TX", O), ("21", "GP16 SPI0 RX", I), ("24", "GP18 SPI0 SCK", O), ("22", "GP17 SPI0 CS", O),
          ("26", "GP20", O), ("27", "GP21", I), ("29", "GP22", I), ("19", "GP14", O), ("20", "GP15", O),
          ("14", "GP10 SPI1 SCK", O), ("15", "GP11 SPI1 TX", O), ("17", "GP13 SPI1 CS", O), ("16", "GP12", O)], half=15.24)
make_box("SX1268_Module", "U", "SX1268 module with TCXO, +22 dBm, Ebyte E22-400M22S, on an adapter board",
         [("MOSI", "MOSI", I), ("MISO", "MISO", O), ("SCK", "SCK", I), ("NSS", "NSS", I), ("NRST", "NRST", I), ("BUSY", "BUSY", O),
          ("DIO1", "DIO1", O), ("TXEN", "TXEN", I), ("RXEN", "RXEN", I), ("VCC", "VCC", "power_in")],
         [("ANT", "ANT", P)], [("GND", "GND", "power_in")], numbers=False)
make_box("MCP4921", "U", "12-bit D/A converter, SPI, SOIC-8 (MCP4921-E/SN)",
         [("1", "VDD", "power_in"), ("2", "CS", I), ("3", "SCK", I), ("4", "SDI", I)],
         [("8", "VOUT", O), ("6", "VREF", I), ("5", "LDAC", I), ("7", "AVSS", "power_in")], half=7.62)
make_box("LM358", "U", "Dual operational amplifier, SOIC-8 (LM358DR)",
         [("3", "+IN A", I), ("2", "-IN A", I), ("5", "+IN B", I), ("6", "-IN B", I)],
         [("1", "OUT A", O), ("7", "OUT B", O), ("8", "V+", "power_in"), ("4", "GND", "power_in")], half=7.62)
make_box("AD8307", "U", "Logarithmic detector DC to 500 MHz, 92 dB, SOIC-8 (AD8307ARZ)",
         [("8", "INP", I), ("1", "INM", I), ("6", "ENB", I), ("7", "VPS", "power_in")],
         [("4", "OUT", O), ("5", "INT", P), ("3", "OFS", P), ("2", "COM", "power_in")], half=7.62)
make_box("LF33CV", "U", "Linear regulator 3.3 V, 0.5 A, low drop, TO-220 (LF33CV)",
         [("1", "VIN", "power_in")], [("3", "VOUT", "power_out")], [("2", "GND", "power_in")], half=7.62)
make_box("RA60H4047M1", "U", "Mitsubishi RF power module 400-470 MHz, 60 W, 12.5 V, run at 50 W",
         [("1", "Pin", I), ("2", "VGG", I), ("3", "VDD", "power_in")], [("4", "Pout", O)], [("5", "GND", "power_in")])
make_box("Coupler", "U", "Directional coupler: two coupled microstrip lines on the board, 50 Ohm, about 25 dB at 435 MHz. No part to buy",
         [("IN", "IN", P), ("FWD", "FWD", P)], [("OUT", "OUT", P), ("REV", "REV", P)], [("GND", "GND", "power_in")], numbers=False)

# =============================================================== POWER SUPPLY
box(15, 20, 405, 66, "Power supply: 12.5 to 13.8 V, at least 15 A; the logic through an isolated DC/DC converter")
part("Connector_Generic:Conn_01x02", "J1", "12.5-13.8 V in", 30, 44, {"1": "VIN", "2": "GND"}, r=180, props_at=(40, 34, 40, 36.5))
part("Device:Fuse", "F1", "15 A", 52, 44, {"1": "VIN", "2": "+12V5"})
part("Device:D_Zener", "D1", "P6KE18A", 78, 44, {"1": "+12V5", "2": "GND"}, r=180, footprint="Diode_THT:D_DO-15_P12.70mm_Horizontal", props_at=(82, 37, 82, 39.5))
part("Device:C_Polarized", "C1", "1000u 25V", 100, 44, {"1": "+12V5", "2": "GND"})
flag("+12V5", 122, 40); flag("GND", 134, 40)
part(L, "L1", "100u 0.5A", 152, 44, {"1": "+12V5", "2": "V12_LOGIC"})
part("Device:C_Polarized", "C2", "100u 25V", 168, 44, {"1": "V12_LOGIC", "2": "GND"})
flag("V12_LOGIC", 184, 40)
part("hambird:DCDC_Isolated", "U5", "TES 3-1211", 216, 44, {"+VIN": "V12_LOGIC", "-VIN": "GND", "+VOUT": "+5V", "-VOUT": "GND_ISO"},
     stub=5.08, props_at=(204, 35, 204, 37.5))
part("Device:C_Polarized", "C3", "220u 10V", 258, 44, {"1": "+5V", "2": "GND_ISO"})
ct("C4", "100n", 272, 44, "+5V", "GND_ISO")
flag("GND_ISO", 286, 40)
part("Device:NetTie_2", "NT1", "star point", 306, 46, {"1": "GND_ISO", "2": "GND"}, props_at=(300, 50, 300, 52.5))
text("U5 isolates the logic supply from the amplifier's feed.\nIts output ground GND_ISO meets the RF ground at\none point only (NT1, next to U3): the PA's return\n"
     "current and the converter's noise stay out of the\nlogic ground. L1, C2: filter in front of U5.", 334, 34, 1.3)

# =============================================================== CONTROL
box(15, 71, 262, 178, "Control: Raspberry Pi Pico 2 W, SX1268 module, LEDs, temperature")
part("hambird:Pico_W", "U1", "Pico 2 W", 76, 124,
     {"39": "+5V", "36": "+3V3PI", "38": "GND_ISO", "33": "GND_ISO", "30": "RUN",
      "4": "LED_ERR", "5": "LED_SYNC", "6": "LED_TX", "7": "LED_BCN", "9": "SETUP", "31": "ADC_FWD", "32": "ADC_REV", "34": "ADC_TEMP",
      "25": "SPI_MOSI", "21": "SPI_MISO", "24": "SPI_SCK", "22": "LORA_NSS", "26": "LORA_NRST", "27": "LORA_BUSY", "29": "LORA_DIO1",
      "19": "LORA_TXEN", "20": "LORA_RXEN", "14": "DAC_SCK", "15": "DAC_SDI", "17": "DAC_CS", "16": "PA_INHIBIT"},
     stub=5.08, stubs={"38": 12.7, "33": 12.7}, props_at=(60, 102, 60, 104.5))
part("Switch:SW_Push", "SW1", "Reset", 34, 162, {"1": "RUN", "2": "GND_ISO"}, props_at=(30, 155, 30, 157.5))
part("Switch:SW_Push", "SW2", "Setup", 28, 144, {"1": "SETUP", "2": "GND_ISO"}, props_at=(24, 137, 24, 139.5))
text("SW2 held at the start: the unit opens its\nhotspot for the first settings.", 19, 171, 1.3)
rt("R20", "10k", 74, 162, "+3V3PI", "ADC_TEMP")
part("Device:Thermistor_NTC", "TH1", "10k NTC", 90, 162, {"1": "ADC_TEMP", "2": "GND_ISO"}, props_at=(94, 160, 94, 162.5))
text("TH1 sits on the heat sink of U3.", 104, 166, 1.3)
for i, (ref, net, colour) in enumerate((("D2", "LED_ERR", "red"), ("D3", "LED_SYNC", "green"), ("D4", "LED_TX", "yellow"), ("D5", "LED_BCN", "blue"))):
    x = 150 + i * 27
    rt(f"R{i + 1}", "330R", x, 92, net, f"{net}_A")
    part("Device:LED", ref, colour, x + 12, 92, {"2": f"{net}_A", "1": "GND_ISO"}, r=90,
         footprint="LED_THT:LED_D3.0mm", props_at=(x + 16, 90, x + 16, 92.5))
text("Error (red), Sync (green: the clock follows a time server), TX (yellow: a frame\ngoes out), Beacon (blue: flashes with every beacon).", 150, 110, 1.3)
part("hambird:LF33CV", "U10", "LF33CV", 148, 128, {"1": "+5V", "3": "+3V3", "2": "GND_ISO"}, stub=5.08, props_at=(140, 118, 140, 120.5))
part("Device:C_Polarized", "C5", "10u 16V", 178, 130, {"1": "+3V3", "2": "GND_ISO"})
ct("C6", "100n", 192, 130, "+3V3", "GND_ISO")
text("U10 feeds the radio module, the D/A converter\nand the detectors (+3V3); the Pico's own regulator\n(+3V3PI) feeds only the Pico and the divider of TH1.", 130, 148, 1.3)
part("hambird:SX1268_Module", "U2", "E22-400M22S", 232, 146,
     {"MOSI": "SPI_MOSI", "MISO": "SPI_MISO", "SCK": "SPI_SCK", "NSS": "LORA_NSS", "NRST": "LORA_NRST", "BUSY": "LORA_BUSY",
      "DIO1": "LORA_DIO1", "TXEN": "LORA_TXEN", "RXEN": "LORA_RXEN", "VCC": "+3V3", "GND": "GND", "ANT": "RF_DRV"},
     stub=5.08, props_at=(220, 129, 220, 131.5))
text("U2 has castellated pads at 1.27 mm: soldered by hand to\nan adapter board with pin strips. U6 to U9 are SOIC-8, no DIP.", 130, 170, 1.3)

# =============================================================== GATE VOLTAGE
box(267, 71, 405, 178, "TX enable and power: D/A converter, amplifier x1.56, inhibit")
part("hambird:MCP4921", "U6", "MCP4921-E/SN", 298, 92,
     {"1": "+3V3", "2": "DAC_CS", "3": "DAC_SCK", "4": "DAC_SDI", "8": "DAC_OUT", "6": "+3V3", "5": "GND_ISO", "7": "GND_ISO"},
     stub=5.08, stubs={"5": 12.7}, props_at=(290, 81, 290, 83.5))
ct("C7", "100n", 350, 92, "+3V3", "GND_ISO")
part("hambird:LM358", "U7", "LM358DR", 298, 124,
     {"3": "DAC_OUT", "2": "VGG_FB", "5": "GND_ISO", "6": "OPB", "1": "VGG_AMP", "7": "OPB", "8": "+12V5", "4": "GND"},
     stub=5.08, props_at=(290, 113, 290, 115.5))
rt("R5", "5k6", 346, 124, "VGG_AMP", "VGG_FB")
rt("R6", "10k", 362, 124, "VGG_FB", "GND")
ct("C8", "100n", 378, 124, "+12V5")
rt("R8", "100k", 280, 156, "+3V3", "PA_INHIBIT")
part("Transistor_FET:2N7000", "Q1", "2N7000", 304, 158, {"2": "PA_INHIBIT", "3": "VGG", "1": "GND"}, props_at=(310, 156.7, 310, 159.3))
rt("R7", "470R", 346, 156, "VGG_AMP", "VGG")
part("Device:D_Zener", "D6", "5V6", 364, 156, {"1": "VGG", "2": "GND"}, r=180, footprint="Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal", props_at=(368, 149, 368, 151.5))
ct("C9", "100n", 392, 156, "VGG")
text("VGG = 1.56 x DAC: 0 V off, about 5 V full power. D6 limits VGG to 5.6 V (6 V absolute maximum).\n"
     "Q1 holds VGG at ground until the Pico pulls PA_INHIBIT low: off at boot, after a crash and without a Pico (R8 at +3V3).", 270, 173, 1.15)

# =============================================================== RF PATH
box(15, 183, 200, 248, "RF path: 3 dB attenuator, PA module, low-pass with seven elements")
rt("R9", "300R", 26, 208, "RF_DRV", "GND")
rt("R10", "18R", 38, 208, "RF_DRV", "RF_PA_IN")
rt("R11", "300R", 50, 208, "RF_PA_IN", "GND")
part("hambird:RA60H4047M1", "U3", "RA60H4047M1", 88, 206, {"1": "RF_PA_IN", "2": "VGG", "3": "+12V5", "4": "RF_PA_OUT", "5": "GND"},
     stub=5.08, props_at=(78, 195, 78, 197.5))
part("Device:C_Polarized", "C10", "470u 25V", 26, 236, {"1": "+12V5", "2": "GND"})
ct("C11", "100n", 42, 236, "+12V5")
ct("C12", "1n", 56, 236, "+12V5")
text("C10 to C12 at the VDD pin of U3.", 66, 244, 1.2)
nets = ["RF_PA_OUT", "RF_F1", "RF_F2", "RF_FILT"]
for i, value in enumerate(("6p8", "12p", "12p", "6p8")):
    ct(f"C{13 + i}", value, 122 + i * 22, 208, nets[i], fp=FP_CHIP)
for i, value in enumerate(("22n", "24n", "22n")):
    part(L, f"L{3 + i}", value, 133 + i * 22, 208, {"1": nets[i], "2": nets[i + 1]})
text("Low-pass: fc about 480 MHz. L3 to L5 air coils of silver-plated\nwire 1 mm. C13 to C16 porcelain chip capacitors, 500 V.", 112, 236, 1.2)

# =============================================================== SWR
box(205, 183, 405, 248, "SWR bridge: coupled lines on the board behind the low-pass, two logarithmic detectors")
part("hambird:Coupler", "U4", "coupled lines", 232, 202, {"IN": "RF_FILT", "OUT": "RF_OUT", "FWD": "CPL_FWD", "REV": "CPL_REV", "GND": "GND"},
     stub=5.08, props_at=(222, 193, 222, 195.5))
part("Connector:Conn_Coaxial", "J2", "N socket", 228, 232, {"1": "RF_OUT", "2": "GND"}, props_at=(232, 228, 232, 230.5))
for i, (side, ref) in enumerate((("FWD", "U8"), ("REV", "U9"))):
    y = 202 + i * 30
    n = 17 + i * 3
    rt(f"R{12 + i * 4}", "56R", 264, y, f"CPL_{side}", "GND")
    rt(f"R{13 + i * 4}", "470R", 276, y, f"CPL_{side}", f"DET_{side}")
    rt(f"R{14 + i * 4}", "51R", 288, y, f"DET_{side}", "GND")
    ct(f"C{n}", "1n", 300, y, f"DET_{side}", f"{side}_INP")
    ct(f"C{n + 1}", "1n", 312, y, f"{side}_INM", "GND")
    part("hambird:AD8307", ref, "AD8307ARZ", 344, y, {"8": f"{side}_INP", "1": f"{side}_INM", "6": "+3V3", "7": "+3V3", "4": f"{side}_DET", "2": "GND"},
         stub=5.08, stubs={"7": 12.7}, props_at=(336, y - 9, 336, y - 6.5))
    rt(f"R{15 + i * 4}", "1k", 378, y, f"{side}_DET", f"ADC_{side}")
    ct(f"C{n + 2}", "100n", 392, y, f"ADC_{side}", "GND_ISO")

# =============================================================== NOTES
box(15, 252, 285, 283, "Notes")
text(
    "1) Draft for discussion, not built, no layout. Values are starting points; the RF section has not been measured: tune the low-pass and calibrate the detectors on the bench.\n"
    "2) Sequence per frame: PA_INHIBIT low, DAC to the level set, 10 ms, SX1268 transmits, DAC to 0, PA_INHIBIT released.\n"
    "3) Detectors: 50 W = +47 dBm, coupler about -25 dB, pad -20 dB: about +2 dBm at U8 (maximum +17 dBm). 25 mV/dB into the Pico's 12-bit ADC.\n"
    "4) U3 on a heat sink: 50 W RF means about 125 W DC input, 10 A. Flange = ground. RA60H4047M1 (60 W module, run at 50 W) input: 50 mW nominal; set the SX1268 to about +20 dBm.\n"
    "5) Wi-Fi in a metal case: the Pico sits behind a plastic window in the case wall, away from U3, or a board with an antenna socket takes its place (see README).\n"
    "6) Supply: U10 makes +3V3 from +5 V for U2, U6, U8 and U9, so the radio module's 140 mA and the measurement do not load the Pico's switching regulator.   "
    "7) U2 and U5 are modules: no pin numbers. PWR_FLAG symbols, NT1 and U4 are not parts to buy.\n"
    "8) U4 is copper on the board: a second trace about 28 mm long beside the 50 Ohm line, its two ends go to the detectors. Width and gap are to be calculated for the board, coupling and directivity measured;\n"
    "    on two-layer FR4 expect 10 to 15 dB of directivity, so a matched antenna may read as SWR 1.4: enough for the protection, the calibration (cal) takes the measured coupling.", 18, 260, 1.15)

finish("HamBird transmitter unit with Pico 2 W", "0.9", "CSS paging transmitter 434.900 MHz, Pico 2 W, SX1268, RA60H4047M1, 50 W, controlled over Wi-Fi")
