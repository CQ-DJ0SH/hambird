#!/usr/bin/env python3
"""Generates hambird-receiver/hambird-receiver.kicad_sch.   Usage:  python3 gen_receiver.py"""
from schgen import *

start("hambird-receiver", power={"VDD"})

# Waveshare 1.54inch e-Paper module, 24-pin FPC, pin names from its schematic
make_box("EPD_FPC24", "J", "E-paper panel, 24-pin FPC 0.5 mm, pin names per Waveshare 1.54inch e-Paper schematic",
        [("2", "GDR", O), ("3", "RESE", P), ("21", "PREVGH", P), ("23", "PREVGL", P), ("9", "BUSY", O), ("10", "RST", I),
         ("11", "D/C", I), ("12", "CS", I), ("13", "SCLK", I), ("14", "SDI", I), ("15", "VDDIO", "power_in"),
         ("16", "VCI", "power_in"), ("8", "BS", I), ("17", "VSS", "power_in")],
        [("4", "VGL", P), ("5", "VGH", P), ("18", "VDD", P), ("19", "VPP", P), ("20", "VSH", P), ("22", "VSL", P),
         ("24", "VCOM", P), ("1", "HLT_CTL", "no_connect"), ("6", "TSCL", "no_connect"), ("7", "TSDA", "no_connect")])

# =============================================================== POWER SUPPLY
box(15, 20, 150, 88, "Power supply: CR2032 directly, no regulator")
part("Device:Battery_Cell", "BT1", "CR2032", 28, 56, {"1": "VDD", "2": "GND"})
part("Device:C_Polarized", "C1", "220u", 46, 54, {"1": "VDD", "2": "GND"})
cap("C2", "100n", 66, 54, "VDD")
flag("VDD", 84, 50); flag("GND", 96, 50)
# Display supply switch
part("Transistor_FET:Q_PMOS_GSD", "Q3", "P-MOSFET", 120, 54, {"1": "EPD_PWR", "2": "VDD", "3": "VEPD"},
     footprint="Package_TO_SOT_SMD:SOT-23", props_at=(126, 52.7, 126, 55.3))
res("R6", "100k", 108, 72, "VDD", "EPD_PWR")
cap("C5", "1u", 136, 72, "VEPD")
flag("VEPD", 84, 68)
text("Q3 switches the display supply:\nEPD_PWR low = on.", 104, 30, 1.3)

# =============================================================== MCU
box(15, 93, 262, 282, "STM32WLE5CC: CSS receiver, clocks, SWD, LED, button, piezo")
part("MCU_ST_STM32WL:STM32WLE5CCUx", "U1", "STM32WLE5CCU6", 150, 178,
     {"11": "VDD", "44": "VDD", "41": "VDD", "37": "VDD", "28": "VDD", "46": "VDD",
      "49": "GND", "48": "GND",
      "45": "V1V55", "29": "V1V55", "25": "V1V55", "47": "VLX", "24": "VR_PA",
      "20": "RFI_P", "21": "RFI_N", "26": "OSC_IN", "27": "OSC_OUT",
      "39": "OSC32_IN", "40": "OSC32_OUT", "18": "NRST", "19": "BOOT0", "42": "SWCLK", "36": "SWDIO",
      "15": "EPD_MOSI", "13": "EPD_SCK", "12": "EPD_CS", "14": "EPD_DC", "16": "EPD_RST", "32": "EPD_BUSY", "31": "EPD_PWR",
      "3": "LED", "7": "BUTTON", "43": "BUZ_A", "1": "BUZ_B", "9": "DEBUG_TX", "10": "DEBUG_RX"},
     footprint="Package_DFN_QFN:QFN-48-1EP_7x7mm_P0.5mm_EP5.6x5.6mm", stub=5.08,
     stubs={"11": 12.7, "41": 12.7, "46": 12.7, "29": 15.24, "48": 12.7}, props_at=(131, 216, 131, 218.5))
# Decoupling
for i, (ref, val, pin) in enumerate((("C3", "100n", "VDD 11"), ("C4", "100n", "VDD 44"), ("C6", "100n", "VDDA 41"), ("C7", "100n", "VBAT 37"),
                                     ("C8", "100n", "VDDRF 28"), ("C9", "100n", "VDDSMPS 46"), ("C19", "4u7", "VDDSMPS 46"))):
    cap(ref, val, 28 + i * 12, 114, "VDD", fp=FP_C6 if ref == "C19" else FP_C)
cap("C32", "100n", 116, 114, "VR_PA")
flag("VR_PA", 128, 110)
text("C3, C4, C6 to C9: one at each supply pin of U1", 136, 101, 1.3)
# Switching regulator
part(L, "L3", "15u", 28, 146, {"1": "VLX", "2": "V1V55"})
cap("C18", "470n", 42, 146, "V1V55")
flag("V1V55", 54, 142); flag("VLX", 66, 142)
# RF input as in the ST reference design MB1389 low band (rev. E-02), without the RF switch:
# low-pass C10/L1/C11, DC block C33, matching C12/L4/C13
part("Device:Antenna_Chip", "AE1", "ANT1204F002R0433A", 30, 176, {"1": "ANT"}, props_at=(20, 164, 20, 166.5))
part("Connector:TestPoint", "AE2", "helix pad", 48, 178, {"1": "ANT"}, props_at=(50, 174, 50, 176.5))
cap("C10", "6p8", 28, 198, "ANT")
part(L, "L1", "16n", 42, 198, {"1": "ANT", "2": "RF_LP"}, footprint="Inductor_SMD:L_0402_1005Metric")
cap("C11", "6p8", 56, 198, "RF_LP")
cap("C33", "68p", 70, 198, "RF_LP", "RF_IN")
cap("C34", "1p n.f.", 84, 198, "RF_IN", dnp=True)
cap("C12", "3p6", 28, 228, "RF_IN", "RFI_P")
part(L, "L4", "33n", 42, 228, {"1": "RFI_P", "2": "RFI_N"}, footprint="Inductor_SMD:L_0402_1005Metric")
cap("C13", "4p7", 56, 228, "RFI_N")
# 32 MHz crystal straight at OSC_IN/OSC_OUT; the load capacitors are inside U1
part("Device:Crystal_GND24", "X1", "NX2016SA-32M-EXS00A-CS06465", 40, 262, {"1": "OSC_IN", "3": "OSC_OUT", "2": "GND", "4": "GND"},
     footprint="Crystal:Crystal_SMD_2016-4Pin_2.0x1.6mm", props_at=(24, 250, 24, 252.5))
# 32.768 kHz crystal, reset, boot
part("Device:Crystal", "Y1", "NX2012SA-32.768K-EXS00A-MU00530", 84, 262, {"1": "OSC32_IN", "2": "OSC32_OUT"},
     footprint="Crystal:Crystal_SMD_2012-2Pin_2.0x1.2mm", props_at=(70, 252, 70, 254.5))
cap("C15", "8p2", 108, 260, "OSC32_IN")
cap("C16", "8p2", 120, 260, "OSC32_OUT")
cap("C17", "100n", 134, 260, "NRST")
res("R7", "10k", 148, 260, "BOOT0", "GND")
# SWD
part("Connector:Conn_ARM_SWD_TagConnect_TC2030-NL", "J3", "TC2030-NL (pads)", 226, 122,
     {"1": "VDD", "2": "SWDIO", "3": "NRST", "4": "SWCLK", "5": "GND"},
     footprint="Connector:Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical", props_at=(212, 108, 212, 110.5))
part("Connector:TestPoint", "TP1", "TX", 238, 152, {"1": "DEBUG_TX"}, footprint="TestPoint:TestPoint_Pad_D1.0mm", props_at=(234, 144, 234, 146.5))
part("Connector:TestPoint", "TP2", "RX", 252, 152, {"1": "DEBUG_RX"}, footprint="TestPoint:TestPoint_Pad_D1.0mm", props_at=(248, 144, 248, 146.5))
text("Debug UART next to J3:\nTP1 = TX (PA2), TP2 = RX (PA3)", 212, 172, 1.3)
# LED (low = on), button, piezo
res("R8", "220R", 190, 226, "LED", "LED_K")
part("Device:LED", "D2", "blue", 210, 226, {"1": "LED_K", "2": "VDD"}, footprint="LED_SMD:LED_0603_1608Metric", props_at=(207, 219, 207, 221.5))
part("Switch:SW_Push", "SW1", "Contact", 242, 226, {"1": "BUTTON", "2": "GND"}, props_at=(237, 219, 237, 221.5))
res("R9", "100R", 196, 256, "BUZ_A", "BUZ_P")
res("R10", "100R", 208, 256, "BUZ_B", "BUZ_N")
part("Device:Buzzer", "BZ1", "PKLCS1212E4001-R1", 236, 256, {"1": "BUZ_P", "2": "BUZ_N"}, props_at=(226, 247, 226, 249.5))
text("Piezo between two PWM outputs in antiphase\n(TIM2 CH1 / CH2): twice the swing.", 190, 270, 1.3)

# =============================================================== E-INK
box(267, 93, 405, 249, "E-ink display 1.54 in: FPC, boost converter, charge pump")
part("hambird:EPD_FPC24", "J2", "FPC 24-pin 0.5 mm", 336, 136,
     {"2": "GDR", "3": "RESE", "21": "PREVGH", "23": "PREVGL", "9": "EPD_BUSY", "10": "EPD_RST", "11": "EPD_DC", "12": "EPD_CS",
      "13": "EPD_SCK", "14": "EPD_MOSI", "15": "VEPD", "16": "VEPD", "8": "GND", "17": "GND",
      "4": "EPD_VGL", "5": "EPD_VGH", "18": "EPD_VDD", "19": "EPD_VPP", "20": "EPD_VSH", "22": "EPD_VSL", "24": "EPD_VCOM"},
     stub=5.08, stubs={"17": 12.7}, props_at=(326, 114, 326, 116.5))
for i, (ref, net) in enumerate((("C20", "EPD_VGL"), ("C21", "EPD_VGH"), ("C22", "EPD_VDD"), ("C23", "EPD_VPP"),
                                ("C24", "EPD_VSH"), ("C25", "EPD_VSL"), ("C26", "EPD_VCOM"))):
    cap(ref, "1u", 280 + i * 12, 172, net, fp=FP_C6)
# Boost converter
cap("C27", "4u7", 278, 200, "VEPD", fp=FP_C6)
part(L, "L2", "68u", 292, 200, {"1": "VEPD", "2": "EPD_SW"})
part("Transistor_FET:Q_NMOS_GSD", "Q2", "Si1308EDL", 312, 200, {"1": "GDR", "3": "EPD_SW", "2": "RESE"},
     footprint="Package_TO_SOT_SMD:SOT-323_SC-70", props_at=(318, 198.7, 318, 201.3))
res("R11", "10k", 336, 200, "GDR", "GND")
res("R12", "3R", 348, 200, "RESE", "GND")
part("Device:D_Schottky", "D3", "MBR0530", 372, 200, {"2": "EPD_SW", "1": "PREVGH"}, r=180, footprint=FP_D, props_at=(368, 193, 368, 195.5))
cap("C29", "1u", 396, 200, "PREVGH", fp=FP_C6)
# Charge pump for the negative gate voltage
cap("C28", "4u7", 278, 230, "EPD_SW", "EPD_CP", fp=FP_C6)
part("Device:D_Schottky", "D4", "MBR0530", 304, 230, {"2": "EPD_CP", "1": "GND"}, r=180, footprint=FP_D, props_at=(300, 223, 300, 225.5))
part("Device:D_Schottky", "D5", "MBR0530", 334, 230, {"2": "PREVGL", "1": "EPD_CP"}, r=180, footprint=FP_D, props_at=(330, 223, 330, 225.5))
cap("C30", "1u", 356, 230, "PREVGL", fp=FP_C6)
text("Display driver after the Waveshare reference\n'1.54inch e-Paper Module'.\nR12: 3R (black/white) or 0R47 (multi-colour),\nsee the data sheet of the panel.", 346, 104, 1.3)

# =============================================================== NOTES
box(155, 20, 405, 88, "Notes")
text(
    "1) Draft, not built, no layout. Converted from the drawn schematic on hambird.de; pins per ST DS13105 Rev 12.\n"
    "2) Receive only: RFO_LP and RFO_HP stay open. VDDPA is tied to the 1.55 V rail, VR_PA only gets its capacitor.\n"
    "3) Receive path as in the ST reference design MB1389 low band (rev. E-02), without the RF switch: low-pass\n"
    "   C10 / L1 / C11, C33, matching C12 / L4 / C13. There the values apply to UFBGA73 and the ST board; here they\n"
    "   are starting points (LNA per ST AN5457: 146 + j204 Ohm in UFQFPN48). Tune on a network analyser.\n"
    "4) AE1 Yageo ANT1204F002R0433A; AE2 is a pad for a wire helix instead of AE1. Second pad of AE1: see its data sheet.\n"
    "5) No band-pass, as in the reference. A SAW filter can take the place of C33 if strong out-of-band signals disturb.\n"
    "6) X1: NDK NX2016SA, 32 MHz, 10 pF, 60 Ohm, no external load capacitors (adjustable inside U1). No TCXO: the\n"
    "   receiver never transmits, so nothing heats the crystal. PB0-VDD_TCXO stays open. Y1: NDK NX2012SA, 7 pF, 80 kOhm max;\n"
    "   C15 / C16 = 2 x (7 pF - about 3 pF stray), check on the board. LSE drive medium-high (critical gm about 0.9 uA/V).\n"
    "7) L3 = switching regulator (receive 4.8 mA instead of 8.9 mA). Without L3 leave VLXSMPS open.\n"
    "8) J3: Tag-Connect pads, no part. SWO is not wired (PB3 drives the piezo). TP1 / TP2 = debug UART next to J3 (PA2 TX, PA3 RX).\n"
    "   The built-in bootloader uses the same pins (USART2, 8E1, AN2606); it starts with empty flash or BOOT0 high.\n"
    "9) Footprints are assigned only where the package is certain; AE1, BT1, BZ1, J2, L2, L3, C1 are open.\n"
    "10) PWR_FLAG symbols only tell the ERC that a net is driven; they are not parts.", 158, 28, 1.3)


finish("HamBird receiver", "1.0", "CSS pager for 70 cm, 434.900 MHz, STM32WLE5CC, e-ink, CR2032")
