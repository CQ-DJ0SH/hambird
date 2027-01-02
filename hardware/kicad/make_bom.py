#!/usr/bin/env python3
"""Bills of materials: exports the parts from the KiCad schematics and adds the part to order.

    python3 make_bom.py        writes <project>/<project>-bom.csv for the receiver, the transmitter and the transmitter unit

Every value in a schematic must have an entry in the table of its project, so a changed schematic
cannot slip through. "Open" as part number means: only the requirement is fixed, the type is still
to be chosen. Rows without a reference at the end are needed but not in the schematic.
"""
import csv, io, subprocess, sys

KICAD = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
C0G = "C0G/NP0, 50 V"

# ---- Receiver -------------------------------------------------------------------------------
# (value, package) -> (description, manufacturer, part number or requirement, remark)
RECEIVER = {
    "ANT1204F002R0433A": ("Chip antenna 433 MHz, 12 x 4 x 1.6 mm", "Yageo", "ANT1204F002R0433A", "AE2 (pad for a wire helix) is the alternative, no part"),
    "CR2032": ("Holder for a CR2032 cell, SMD", "", "Open", "Plus one CR2032 cell"),
    "PKLCS1212E4001-R1": ("Piezo sounder 4 kHz, 12 x 12 x 3 mm", "Murata", "PKLCS1212E4001-R1", ""),
    "220u": ("Buffer capacitor 220 uF, 6.3 V, leakage below 1 uA", "", "Open", "Leakage decides the battery life: check the data sheet"),
    "100n": ("Capacitor 100 nF, X7R, 10 V", "", "Any", ""),
    "1u": ("Capacitor 1 uF, X5R/X7R", "", "Any", "0402: 10 V. 0603 (display): voltage per the display data sheet, 25 V or more"),
    "6p8": ("Capacitor 6.8 pF, " + C0G, "", "Any", "RF: starting value, tune"),
    "3p6": ("Capacitor 3.6 pF, " + C0G, "", "Any", "RF: starting value, tune"),
    "4p7": ("Capacitor 4.7 pF, " + C0G, "", "Any", "RF: starting value, tune"),
    "8p2": ("Capacitor 8.2 pF, " + C0G, "", "Any", "Load of Y1: check the frequency on the board"),
    "470n": ("Capacitor 470 nF, X5R, 10 V", "", "Any", ""),
    "4u7": ("Capacitor 4.7 uF, X5R", "", "Any", "Display: voltage per the display data sheet"),
    "68p": ("Capacitor 68 pF, " + C0G, "", "Any", "A SAW filter can take this place"),
    "1p n.f.": ("Capacitor 1 pF, " + C0G, "", "Any", "Not fitted"),
    "blue": ("LED blue, 0603, low forward voltage", "", "Open", ""),
    "MBR0530": ("Schottky diode 30 V, 0.5 A", "onsemi", "MBR0530", "Display booster; or an equivalent type"),
    "FPC 24-pin 0.5 mm": ("FPC connector 24 pins, 0.5 mm pitch", "", "Open", "Contact side per the display chosen"),
    "TC2030-NL (pads)": ("Tag-Connect footprint, 6 pads", "", "No part", "Cable TC2030-CTX-NL for programming"),
    "16n": ("Inductor 16 nH, RF, high Q", "", "Open", "RF: starting value, tune"),
    "33n": ("Inductor 33 nH, RF, high Q", "", "Open", "RF: starting value, tune"),
    "68u": ("Inductor 68 uH", "", "Open", "Display booster, per the Waveshare reference"),
    "15u": ("Inductor 15 uH", "", "Open", "Switching regulator of U1; current and resistance per the STM32WLE5 data sheet"),
    "Si1308EDL": ("N-MOSFET 30 V, SOT-323", "Vishay", "Si1308EDL", "Display booster"),
    "P-MOSFET": ("P-MOSFET, SOT-23, fully on at 1.8 V gate voltage", "", "Open", "Switches the display supply"),
    "100k": ("Resistor 100 k, 1 %", "", "Any", ""),
    "10k": ("Resistor 10 k, 1 %", "", "Any", ""),
    "220R": ("Resistor 220 R, 1 %", "", "Any", ""),
    "100R": ("Resistor 100 R, 1 %", "", "Any", ""),
    "3R": ("Resistor 3 R, 1 %", "", "Any", "0.47 R for multi-colour panels per Waveshare; follow the display data sheet"),
    "Contact": ("Push button, SMD", "", "Open", ""),
    "STM32WLE5CCU6": ("MCU with LoRa transceiver, UFQFPN48", "STMicroelectronics", "STM32WLE5CCU6", ""),
    "NX2016SA-32M-EXS00A-CS06465": ("Crystal 32 MHz, 10 pF, 2.0 x 1.6 mm", "NDK", "NX2016SA-32M-EXS00A-CS06465", "Not the 8 pF type ...CS06654"),
    "NX2012SA-32.768K-EXS00A-MU00530": ("Crystal 32.768 kHz, 7 pF, 2.0 x 1.2 mm", "NDK", "NX2012SA-32.768K-EXS00A-MU00530", ""),
}
RECEIVER_EXTRA = [
    ("DS1", "1", "1.54 inch e-paper 200 x 200, four colours", "", "Good Display", "GDEM0154F51H", "Assumed type; plugs into J2", ""),
    ("-", "1", "CR2032 cell", "", "", "Any", "", ""),
]

# ---- Transmitter ----------------------------------------------------------------------------
TRANSMITTER = {
    "6p8": ("Capacitor 6.8 pF, " + C0G, "", "Any", "Low-pass after the SX1268: starting value"),
    "12p": ("Capacitor 12 pF, " + C0G, "", "Any", "Low-pass after the SX1268: starting value"),
    "1000u 25V": ("Electrolytic capacitor 1000 uF, 25 V, low ESR", "", "Open", "Supply input"),
    "220u": ("Electrolytic capacitor 220 uF, 10 V", "", "Open", "5 V rail"),
    "1u": ("Capacitor 1 uF, X5R/X7R, 10 V", "", "Any", ""),
    "10u": ("Capacitor 10 uF, X5R, 10 V", "", "Any", ""),
    "100n": ("Capacitor 100 nF, X7R, 25 V", "", "Any", ""),
    "2u2": ("Capacitor 2.2 uF, X5R, 10 V", "", "Any", ""),
    "470u": ("Electrolytic capacitor 470 uF, 25 V, low ESR", "", "Open", "At the VDD pin of U3"),
    "1n": ("Capacitor 1 nF, " + C0G, "", "Any", "At the VDD pin of U3"),
    "SMBJ15A": ("TVS diode 15 V, 600 W", "Littelfuse", "SMBJ15A", "Or an equivalent type"),
    "1N4148": ("Switching diode, SOD-123", "", "1N4148W", ""),
    "20 A": ("Fuse 20 A with holder", "", "Open", ""),
    "12.5 V in": ("Supply connector, 20 A", "", "Open", ""),
    "N socket": ("N socket, 50 Ohm, chassis", "", "Open", "To the cavity band-pass and the antenna"),
    "AF from repeater RX": ("Audio connector", "", "Open", "From the receiver of the repeater audio"),
    "22n": ("Inductor 22 nH, RF, high Q", "", "Open", "Low-pass after the SX1268: starting value"),
    "Fan 12 V": ("Fan 12 V", "", "Open", "Size per the heat sink"),
    "IRLML6344": ("N-MOSFET 30 V, SOT-23, logic level", "Infineon", "IRLML6344", ""),
    "300R": ("Resistor 300 R, 1 %", "", "Any", "Attenuator in front of the PA"),
    "18R": ("Resistor 18 R, 1 %", "", "Any", "Attenuator in front of the PA"),
    "100k": ("Resistor 100 k, 1 %", "", "Any", ""),
    "4k7": ("Resistor 4.7 k, 1 %", "", "Any", ""),
    "1k": ("Trimmer 1 k, multi-turn", "", "Open", "Sets VGG of U3: 5 V nominal, 6 V absolute maximum"),
    "10k": ("Trimmer 10 k, multi-turn", "", "Open", "Audio level"),
    "600R 1:1": ("Audio transformer 600 Ohm, 1:1", "", "Open", "Isolates the repeater receiver"),
    "Raspberry Pi Zero 2 W": ("Single-board computer, plus a microSD card", "Raspberry Pi", "Zero 2 W", ""),
    "SX1268 module (E22-400M22S)": ("SX1268 module, 410 to 493 MHz, +22 dBm, with TCXO", "Ebyte", "E22-400M22S", "Pin numbers depend on the module"),
    "RA60H3847M1": ("RF power module 378 to 470 MHz, 60 W, 12.5 V", "Mitsubishi", "RA60H3847M1", "Input limit 100 mW; needs a heat sink"),
    "MIC5205-5.0": ("LDO 5 V, 150 mA, SOT-23-5", "Microchip", "MIC5205-5.0YM5", "Gate supply VGG of U3"),
    "DC/DC 12 V to 5 V, 3 A": ("DC/DC converter module 12 V to 5 V, 3 A", "", "Open", "Supplies the Raspberry Pi"),
    "AP2112K-3.3": ("LDO 3.3 V, 600 mA, SOT-23-5", "Diodes Inc.", "AP2112K-3.3TRG1", "Supplies the SX1268 module"),
    "USB audio adapter": ("USB audio adapter with line or microphone input", "", "Open", "Plugs into U1"),
    "DS18B20": ("Temperature sensor, TO-92", "Analog Devices (Maxim)", "DS18B20+", "On the heat sink"),
}
TRANSMITTER_EXTRA = [
    ("-", "1", "Heat sink for U3, about 150 W DC input at 60 W RF", "", "", "Open", "", ""),
    ("-", "1", "Power supply 12.5 V, 15 A or more", "", "", "Open", "", ""),
    ("-", "1", "Cavity band-pass filter 70 cm", "", "", "Open", "Between J2 and the antenna", ""),
    ("-", "1", "Antenna 70 cm, omnidirectional, with coaxial cable", "", "", "Open", "", ""),
    ("-", "1", "Receiver for the repeater audio", "", "", "Open", "Feeds J3", ""),
    ("-", "1", "Shielded housing", "", "", "Open", "", ""),
]

# ---- Transmitter unit with the Pico 2 W: surface-mount but for the DC/DC converter, the fuse holder and the terminal ----------
TRANSMITTER_PICO = {
    "1000u 25V": ("Electrolytic capacitor 1000 uF, 25 V, low ESR, SMD can 10 x 10.2 mm", "", "Open", "Supply input"),
    "220u 25V": ("Electrolytic capacitor 220 uF, 25 V, low ESR, SMD can 6.3 x 7.7 mm", "", "Open", "Input of the DC/DC converter, as its data sheet asks for surge immunity"),
    "220u 10V": ("Electrolytic capacitor 220 uF, 10 V, SMD can 6.3 x 7.7 mm", "", "Open", "5 V rail"),
    "100n": ("Ceramic capacitor 100 nF, X7R, 50 V, 1206", "", "Any", ""),
    "10u 16V": ("Electrolytic capacitor 10 uF, 16 V, SMD can 5 x 5.4 mm", "", "Open", "Output of U10: ESR per the LD1117 data sheet"),
    "470u 25V": ("Electrolytic capacitor 470 uF, 25 V, low ESR, SMD can 8 x 10.2 mm", "", "Open", "At the VDD pin of U3"),
    "1n": ("Ceramic capacitor 1 nF, C0G, 50 V, 1206", "", "Any", ""),
    "6p8": ("Capacitor 6.8 pF, porcelain or high-Q C0G, 500 V", "", "Open", "Low-pass behind the PA, 50 W: starting value, tune"),
    "12p": ("Capacitor 12 pF, porcelain or high-Q C0G, 500 V", "", "Open", "Low-pass behind the PA, 50 W: starting value, tune"),
    "P6SMB18A": ("TVS diode 18 V, 600 W, SMB", "", "P6SMB18A", "Stays off at 13.8 V plus tolerance; the 15 V type would conduct from 14.3 V"),
    "red": ("LED red, 1206", "", "Any", "Error"),
    "green": ("LED green, 1206", "", "Any", "Sync"),
    "yellow": ("LED yellow, 1206", "", "Any", "TX"),
    "blue": ("LED blue, 1206", "", "Any", "Beacon"),
    "5V6": ("Zener diode 5.6 V, 0.5 W, SOD-123", "", "MMSZ5V6T1G", "Limits VGG of U3: 6 V absolute maximum"),
    "15 A": ("Blade fuse 15 A with holder, through-hole", "", "Open", ""),
    "12.5-13.8 V in": ("Supply terminal, 15 A, through-hole", "", "Open", ""),
    "N socket": ("N socket, 50 Ohm, chassis", "", "Open", "To the antenna"),
    "100u 0.5A": ("Power inductor 100 uH, shielded, SMD 12.5 x 12.5 mm", "Bourns", "SRR1260-101M", "In front of the DC/DC converter; carries 0.6 A at most"),
    "22n": ("Air coil 22 nH: 3 turns of silvered wire 1 mm, inner diameter 4 mm, 7.5 mm long", "", "Wound by hand", "Low-pass behind the PA: calculated, tune by stretching"),
    "24n": ("Air coil 24 nH: 3 turns of silvered wire 1 mm, inner diameter 4 mm, 7 mm long", "", "Wound by hand", "Low-pass behind the PA: calculated, tune by stretching"),
    "star point": ("Net tie: logic ground meets RF ground", "", "No part", "On the board"),
    "2N7002": ("N-MOSFET 60 V, SOT-23", "", "2N7002", "Holds VGG at ground until the Pico releases it"),
    "330R": ("Resistor 330 R", "", "Any", "LEDs"),
    "5k6": ("Resistor 5.6 k, 1 %", "", "Any", "Gain of U7"),
    "10k": ("Resistor 10 k, 1 %", "", "Any", ""),
    "470R": ("Resistor 470 R, 1 %", "", "Any", ""),
    "100k": ("Resistor 100 k", "", "Any", ""),
    "300R": ("Resistor 300 R, 1 %, 0.25 W, thin film", "", "Any", "Attenuator in front of the PA"),
    "18R": ("Resistor 18 R, 1 %, 0.25 W, thin film", "", "Any", "Attenuator in front of the PA"),
    "56R": ("Resistor 56 R, 1 %", "", "Any", "Attenuator in front of a detector"),
    "51R": ("Resistor 51 R, 1 %", "", "Any", "Attenuator in front of a detector"),
    "1k": ("Resistor 1 k, 1 %", "", "Any", ""),
    "Reset": ("Push button, SMD 6 x 6 mm", "C&K", "PTS645 series", ""),
    "Setup": ("Push button, SMD 6 x 6 mm", "C&K", "PTS645 series", "Held at the start: the hotspot for the first settings"),
    "10k NTC": ("NTC 10 k, B 3950, with lug", "", "Open", "On the heat sink of U3"),
    "Pico 2 W": ("Microcontroller board with Wi-Fi, soldered flat by its edge lands", "Raspberry Pi", "Pico 2 W", "The firmware is for this board"),
    "E22-400M22S": ("SX1268 module, 410 to 493 MHz, +22 dBm, with TCXO", "Ebyte", "E22-400M22S", "1.27 mm pitch: on an adapter board"),
    "RA60H4047M1": ("RF power module 400 to 470 MHz, 60 W, 12.5 V", "Mitsubishi", "RA60H4047M1", "Run at 50 W; rated output at 50 mW drive; needs a heat sink"),
    "coupled lines": ("Directional coupler: two coupled lines on the board, about 19 dB", "", "No part", "2.9 mm wide, 1.3 mm apart, 28 mm long on 1.6 mm FR4, the gap 0.3 mm over 10 mm at either end; calculated, to be measured"),
    "TMR 6-1211": ("DC/DC converter 9 to 18 V to 5 V / 1.2 A, 6 W, isolated, SIP-8", "Traco Power", "TMR 6-1211", "Separates the logic from the PA supply; pin 3 (remote) stays open"),
    "7427931": ("Ferrite bead for 17 A, 0.9 mOhm, about 120 Ohm at 435 MHz, surface-mount 8.5 x 3 mm", "Wuerth Elektronik", "7427931", "In the supply feed behind the fuse: keeps RF off the supply cable"),
    "MCP4921-E/SN": ("D/A converter 12 bit, SPI, SOIC-8", "Microchip", "MCP4921-E/SN", "Sets VGG of U3"),
    "LM358DR": ("Dual operational amplifier, SOIC-8", "Texas Instruments", "LM358DR", ""),
    "AD8307ARZ": ("Logarithmic detector to 500 MHz, SOIC-8", "Analog Devices", "AD8307ARZ", "Forward and reflected power"),
    "LD1117S33": ("Linear regulator 3.3 V, 0.8 A, SOT-223", "STMicroelectronics", "LD1117S33TR", "Radio module, D/A converter and detectors"),
}
TRANSMITTER_PICO_EXTRA = [
    ("-", "1", "Heat sink for U3, about 125 W DC input at 50 W RF", "", "", "Open", "", ""),
    ("-", "1", "Antenna 70 cm, omnidirectional, with coaxial cable", "", "", "Open", "", ""),
    ("-", "1", "Shielded housing, with a way out for the Wi-Fi", "", "", "Open", "", ""),
    ("-", "1", "HamBird server: Raspberry Pi with the receiver for the repeater audio", "", "", "Open", "Controls the unit over Wi-Fi", ""),
]

def package(footprint):
    name = footprint.split(":")[-1]
    for key, short in (("0402", "0402"), ("0603", "0603"), ("SOD-123", "SOD-123"), ("SOT-323", "SOT-323"), ("SOT-23-5", "SOT-23-5"),
                       ("SOT-23", "SOT-23"), ("D_SMB", "SMB"), ("QFN-48", "UFQFPN48"), ("2016-4Pin", "2.0 x 1.6 mm"),
                       ("2012-2Pin", "2.0 x 1.2 mm"), ("TC2030", "pads"), ("C_Disc", "disc, 5 mm"), ("R_Axial", "axial"),
                       ("1206", "1206"), ("0805", "0805"), ("LED_D3.0mm", "3 mm"), ("DO-15", "DO-15"), ("DO-35", "DO-35"), ("1210", "1210")):
        if key in name:
            return short
    return ""

def bom(project, parts, extra):
    sch, out_path = f"{project}/{project}.kicad_sch", f"{project}/{project}-bom.csv"
    text = subprocess.run([KICAD, "sch", "export", "bom", "--fields", "Reference,Value,Footprint,${QUANTITY},${DNP}",
                           "--group-by", "Value,Footprint,${DNP}", "--ref-range-delimiter", "", "-o", "/dev/stdout", sch],
                          capture_output=True, text=True, check=True).stdout
    rows = [r for r in csv.reader(io.StringIO(text)) if len(r) == 5][1:]
    used, out, fitted = set(), [], 0
    for refs, value, footprint, qty, dnp in rows:
        if value not in parts:
            sys.exit(f"{project} {refs}: no entry for value {value!r}")
        used.add(value)
        description, maker, number, remark = parts[value]
        out.append((refs.replace(",", " "), qty, description, package(footprint), maker, number, remark, "not fitted" if dnp else ""))
        if not dnp and number != "No part":
            fitted += int(qty)
    if set(parts) - used:
        sys.exit(f"{project}: entries the schematic does not use: {sorted(set(parts) - used)}")
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(("Ref", "Qty", "Description", "Package", "Manufacturer", "Part number", "Remark", "Fitted"))
        w.writerows(out + extra)
    print(f"{out_path}: {len(out)} lines from the schematic, {fitted} parts, {sum(1 for r in out if r[5] == 'Open')} lines with an open type")

bom("hambird-receiver", RECEIVER, RECEIVER_EXTRA)
bom("hambird-transmitter", TRANSMITTER, TRANSMITTER_EXTRA)
bom("hambird-transmitter-pico", TRANSMITTER_PICO, TRANSMITTER_PICO_EXTRA)
