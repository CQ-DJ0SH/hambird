#!/usr/bin/env python3
"""Generates the schematic of the HamBird receiver as SVG (German and English).

Usage:  python3 schematic_receiver.py   ->  hambird-empfaenger-schaltplan.svg, hambird-receiver-schematic.svg
Display driver after the Waveshare reference "1.54inch e-Paper Module".
"""
import sys
from html import escape
from schematic_transmitter import Svg, W, H, INK, BLUE, ORANGE, MUTED

T = {
    "de": dict(
        file="hambird-empfaenger-schaltplan.svg", dec=",",
        title="HamBird-Empfänger", sub="Schaltplan · CSS-Pager 434,900 MHz, SAMR34, E-Ink",
        rev="Entwurf v0.9 · Stand 12/2026", sheet="Blatt 1/1", freq="434,900 MHz · SF9",
        s_pwr="Stromversorgung: CR2032, Display-Schalter, USB optional",
        s_mcu="SAMR34: Takt, HF-Eingang, SWD, LED, Taste, Piezo",
        s_epd="E-Ink-Display 1,54″ mit Treiber (nach Waveshare-Referenz)",
        bat="CR2032", usb="USB-C", ldo="LDO 3,3 V", pfet="P-MOSFET", schottky="Schottky",
        usb_box="optional: USB-Bootloader (entfällt, wenn kein Platz)", usb_opt="nur mit USB:",
        disp_sw="Display ein: EPD_PWR = low", mcu=["Cortex-M0+ mit", "CSS-Transceiver", "(SiP, TFBGA-64)", "",
                                                 "nur Empfang:", "RFO_LF, RFO_HF,", "RFI_HF, PA_BOOST", "bleiben offen"],
        rf1="AE1 Yageo ANT1204F002R0433A · C10, C11 n. b. · L1 0 Ω",
        rf2="FL1 SF0433BA02629S · C12 100 pF · C13 5,6 pF · L4 22 nH",
        ae2a="Lötpad für Drahtwendel", ae2b="(statt AE1 bestücken)",
        tcxo="TCXO 32 MHz", xtal="32,768 kHz", l3="10 µH, optional",
        swd="SWD, Tag-Connect TC2030-NL (nur Lötflächen)",
        led="blau", key="Contact-Taste", piezo="Piezo 4 kHz", pwm="TCC0 WO0 / WO1, gegenphasig",
        fpc="FPC 24-polig, 0,5 mm", nc="n. c.", boost="Hochsetzsteller und Ladungspumpe für die Gate-Spannungen",
        notes_h="Hinweise",
        notes=[
            "1. Entwurf, nicht aufgebaut. HF-Werte sind Startwerte: Yageo nennt für AE1 keine Anpassungswerte, daher L1 zunächst 0 Ω, C10 und C11 unbestückt (Pi-Glied).",
            "    C13/L4 aus Microchips 868-MHz-Referenz auf 434,9 MHz skaliert. Abgleich am Netzwerkanalysator im fertigen Gehäuse. Ball-Nummern nach DS70005356C.",
            "2. AE1: 12,3 × 4 × 1,6 mm; Yageo misst 28 % Wirkungsgrad auf 75 × 40 mm mit 15 mm Massefreifläche, hier weniger. AE2: Lötpad für eine Drahtwendel statt AE1, dann neu abgleichen.",
            "3. FL1: SAW-Bandpass SF0433BA02629S, 433 MHz, Bandbreite ≥ 20 MHz, typ. 1,4 / max. 2,8 dB. Alternativen gleicher Größe: Abracon AFS434.0W02 (± 2 MHz, max. 4,5 dB), LTCC BFTC-415+ (typ. 4 dB).",
            "4. Spulen am SAMR34: L5 (Ferritperle) filtert VDDANA, VBAT_ANA und VBAT_RF. L3 nur für den Schaltregler des Prozessors; ohne L3 bleibt VSW offen.",
            "    Die Drossel an VR_PA dient nur dem Senden und entfällt. VDDIN, VDDIO, VBAT_DIG an VDD; je Versorgungspin 100 nF, VR_ANA/VR_DIG/VR_PA wie Datenblatt Bild 8-1.",
            "5. J3: Programmierung und Debug über SWD, Lötflächen ohne Bauteil. R13 an SWCLK verlangt das Datenblatt. Belegung vor dem Layout mit dem Kabel TC2030-CTX-NL abgleichen.",
            "6. Ohne USB entfallen J1, U2, D1, R1–R5, C3, C4; Q1 wird überbrückt. Mit USB sperrt Q1, sobald VBUS anliegt: Die CR2032 wird nie geladen. C1 leckstromarm (< 1 µA).",
            "7. R12: 3 Ω (schwarz/weiß) oder 0,47 Ω (mehrfarbig) laut Waveshare, für das BWRY-Panel nach dessen Datenblatt. D2: blaue LED mit niedriger Flussspannung.",
            "8. BZ1: Murata PKLCS1212E4001-R1, 12 × 12 × 3 mm, 4 kHz, 19,5 nF, min. 75 dB in 10 cm bei ±1,5 V. Zwischen PA04 und PA05 gegenphasig betrieben: doppelter Hub, unter 1 mA.",
        ],
    ),
    "en": dict(
        file="hambird-receiver-schematic.svg", dec=".",
        title="HamBird receiver", sub="Schematic · CSS pager 434.900 MHz, SAMR34, e-ink",
        rev="Draft v0.9 · as of 12/2026", sheet="Sheet 1/1", freq="434.900 MHz · SF9",
        s_pwr="Power supply: CR2032, display switch, optional USB",
        s_mcu="SAMR34: clocks, RF input, SWD, LED, button, piezo",
        s_epd="1.54″ e-ink display with driver (after the Waveshare reference)",
        bat="CR2032", usb="USB-C", ldo="LDO 3.3 V", pfet="P-MOSFET", schottky="Schottky",
        usb_box="optional: USB bootloader (omitted if there is no room)", usb_opt="only with USB:",
        disp_sw="Display on: EPD_PWR = low", mcu=["Cortex-M0+ with", "CSS transceiver", "(SiP, TFBGA-64)", "",
                                                "receive only:", "RFO_LF, RFO_HF,", "RFI_HF, PA_BOOST", "left open"],
        rf1="AE1 Yageo ANT1204F002R0433A · C10, C11 n. f. · L1 0 Ω",
        rf2="FL1 SF0433BA02629S · C12 100 pF · C13 5.6 pF · L4 22 nH",
        ae2a="pad for a wire helix", ae2b="(fit instead of AE1)",
        tcxo="TCXO 32 MHz", xtal="32.768 kHz", l3="10 µH, optional",
        swd="SWD, Tag-Connect TC2030-NL (pads only)",
        led="blue", key="Contact button", piezo="Piezo 4 kHz", pwm="TCC0 WO0 / WO1, antiphase",
        fpc="FPC 24-pin, 0.5 mm", nc="n. c.", boost="Boost converter and charge pump for the gate voltages",
        notes_h="Notes",
        notes=[
            "1. Draft, not built. RF values are starting points: Yageo gives no matching values for AE1, so L1 starts as 0 Ω with C10 and C11 not fitted (pi network).",
            "    C13/L4 scaled from Microchip's 868 MHz reference to 434.9 MHz. Tune on a network analyser in the finished enclosure. Ball numbers per DS70005356C.",
            "2. AE1: 12.3 × 4 × 1.6 mm; Yageo measures 28 % efficiency on 75 × 40 mm with 15 mm ground clearance, less here. AE2: pad for a wire helix instead of AE1, then re-tune.",
            "3. FL1: SAW band-pass SF0433BA02629S, 433 MHz, bandwidth ≥ 20 MHz, typ. 1.4 / max. 2.8 dB. Same-size alternatives: Abracon AFS434.0W02 (± 2 MHz, max. 4.5 dB), LTCC BFTC-415+ (typ. 4 dB).",
            "4. Inductors at the SAMR34: L5 (ferrite bead) filters VDDANA, VBAT_ANA and VBAT_RF. L3 only for the MCU's switching regulator; without L3 leave VSW open.",
            "    The choke on VR_PA is for transmitting only and is omitted. VDDIN, VDDIO, VBAT_DIG to VDD; 100 nF per supply pin, VR_ANA/VR_DIG/VR_PA as in data sheet fig. 8-1.",
            "5. J3: programming and debug over SWD, pads without a part. The data sheet requires R13 on SWCLK. Check the pinout against the TC2030-CTX-NL cable before layout.",
            "6. Without USB omit J1, U2, D1, R1–R5, C3, C4 and bridge Q1. With USB, Q1 turns off as soon as VBUS is present: the CR2032 is never charged. C1 low-leakage (< 1 µA).",
            "7. R12: 3 Ω (black/white) or 0.47 Ω (multi-colour) per Waveshare; for the BWRY panel see its data sheet. D2: blue LED with a low forward voltage.",
            "8. BZ1: Murata PKLCS1212E4001-R1, 12 × 12 × 3 mm, 4 kHz, 19.5 nF, min. 75 dB at 10 cm with ±1.5 V. Driven in antiphase between PA04 and PA05: double swing, below 1 mA.",
        ],
    ),
}


class S2(Svg):
    def cap_h(self, x, y, ref="", val="", rf=False, one=None, below=False):
        """Terminals (x-20, y) and (x+20, y)."""
        self.wire((x - 20, y), (x - 4, y), rf=rf); self.wire((x + 4, y), (x + 20, y), rf=rf)
        self.add(f'<path class="c" stroke-width="2.6" d="M{x-4} {y-12}v24M{x+4} {y-12}v24"/>')
        if one:
            self.text(x, y + 27 if below else y - 16, one, "v", "middle")
        else:
            self.text(x, y - 17, ref, "r", "middle"); self.text(x, y + 27, val, "v", "middle")

    def diode_h(self, x, y, ref, val, flip=False):
        """Anode (x-20, y), cathode (x+20, y); flip swaps them."""
        self.wire((x - 20, y), (x - 8, y)); self.wire((x + 8, y), (x + 20, y))
        k = -1 if flip else 1
        self.add(f'<path class="c f" d="M{x-8*k} {y-9}v18l{16*k} -9z"/>')
        self.add(f'<path class="c" stroke-width="2.4" d="M{x+8*k} {y-9}v18"/>')
        self.text(x, y - 15, ref, "r", "middle"); self.text(x, y + 24, val, "v", "middle")

    def diode_down(self, x, y, ref, val):
        """Anode at the top (x, y-20), cathode at the bottom (x, y+20)."""
        self.wire((x, y - 20), (x, y - 8)); self.wire((x, y + 8), (x, y + 20))
        self.add(f'<path class="c f" d="M{x-9} {y-8}h18l-9 16z"/>')
        self.add(f'<path class="c" stroke-width="2.4" d="M{x-9} {y+8}h18"/>')
        self.refval(x + 15, y - 2, ref, val)

    def pmos_h(self, x, y, ref, val, left="D", right="S"):
        """Terminals (x-30, y), (x+30, y), Gate (x, y+34)."""
        self.add(f'<circle class="c f" cx="{x}" cy="{y+5}" r="21"/>')
        self.add(f'<path class="c" d="M{x-14} {y+8}h28M{x-11} {y+14}h22M{x} {y+14}v20M{x-9} {y+8}v-8h-21M{x+9} {y+8}v-8h21"/>')
        self.text(x, y - 36, ref, "r", "middle"); self.text(x, y - 21, val, "v", "middle")
        self.text(x - 26, y + 14, left, "q", "middle"); self.text(x + 26, y + 14, right, "q", "middle")
        self.text(x + 8, y + 32, "G", "q")

    def battery(self, x, y, ref, val):
        self.wire((x, y - 30), (x, y - 5)); self.wire((x, y + 5), (x, y + 30))
        self.add(f'<path class="c" d="M{x-15} {y-5}h30"/><path class="c" stroke-width="3.4" d="M{x-8} {y+5}h16"/>')
        self.text(x - 22, y - 8, "+", "v", "middle")
        self.refval(x + 22, y - 14, ref, val)

    def crystal_v(self, x, y, ref, val, side="R"):
        """Terminals (x, y-30) and (x, y+30)."""
        self.wire((x, y - 30), (x, y - 11)); self.wire((x, y + 11), (x, y + 30))
        self.add(f'<path class="c" stroke-width="2.2" d="M{x-12} {y-11}h24M{x-12} {y+11}h24"/>')
        self.add(f'<rect class="c f" x="{x-12}" y="{y-6}" width="24" height="12"/>')
        if side == "R":
            self.refval(x + 18, y - 2, ref, val)
        else:
            self.refval(x - 18, y - 2, ref, val, "end")

    def switch_h(self, x, y, ref, val):
        self.wire((x - 30, y), (x - 15, y)); self.wire((x + 15, y), (x + 30, y))
        self.add(f'<circle class="c f" cx="{x-12}" cy="{y}" r="3.2"/><circle class="c f" cx="{x+12}" cy="{y}" r="3.2"/>')
        self.add(f'<path class="c" d="M{x-10} {y-2}L{x+13} {y-13}"/>')
        self.text(x, y - 20, ref, "r", "middle"); self.text(x, y + 22, val, "v", "middle")

    def antenna(self, x, y):
        self.add(f'<path class="c" stroke-width="2.2" d="M{x} {y}v-34M{x} {y-14}l-15 -20M{x} {y-14}l15 -20"/>')


def build(t):
    n = lambda v: v.replace(",", t["dec"])
    s = S2()
    s.add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{escape(t["title"])}: {escape(t["sub"])}">')
    s.add(f"""<style>
text{{font-family:"Barlow","Helvetica Neue",Helvetica,Arial,sans-serif;fill:{INK}}}
.w{{fill:none;stroke:{INK};stroke-width:1.7;stroke-linejoin:round}}
.rf{{fill:none;stroke:{ORANGE};stroke-width:2.6;stroke-linejoin:round}}
.c{{stroke:{BLUE};stroke-width:1.8;fill:none;stroke-linejoin:round}}
.f{{fill:#fff}}.ic{{fill:#fff;stroke-width:2.2}}
.r{{font-size:14px;font-weight:700}}.v{{font-size:13px}}.p{{font-size:13px}}
.q{{font-size:11px;fill:{MUTED}}}.n{{font-size:13px;font-weight:600;letter-spacing:.3px}}
.h{{font-size:17px;font-weight:700;fill:{BLUE}}}.s{{font-size:13px;font-style:italic;fill:{MUTED}}}
.b{{font-size:16px;font-weight:700;fill:{BLUE}}}.t1{{font-size:26px;font-weight:800;fill:{BLUE}}}
.t2{{font-size:14px}}
</style>""")
    s.add(f'<rect width="{W}" height="{H}" fill="#fff"/>')
    s.add(f'<rect x="10" y="10" width="{W-20}" height="{H-20}" fill="none" stroke="{INK}" stroke-width="2"/>')

    # ================= Power supply ====================================
    s.panel(30, 30, 1720, 290, t["s_pwr"])
    y = 110
    s.battery(80, 150, "BT1", t["bat"]); s.wire((80, 120), (80, y), (190, y)); s.gnd(80, 180)
    s.pmos_h(220, y, "Q1", t["pfet"])
    s.wire((220, y + 34), (220, 180)); s.dot(220, 170)
    s.label(180, 170, "VBUS", "L", "pwr"); s.wire((180, 170), (220, 170))
    s.res_v(220, 210, "R1", "100 kΩ"); s.gnd(220, 240)
    s.wire((250, y), (470, y))
    for x, ref, val, pol in ((330, "C1", "220 µF", True), (410, "C2", "100 nF", False)):
        s.dot(x, y); s.wire((x, y), (x, y + 10)); s.cap_v(x, y + 30, ref, val, pol); s.gnd(x, y + 50)
    s.label(470, y, "VDD", "R", "pwr")

    s.dashed(590, 42, 805, 262, t["usb_box"])
    j1 = s.ic(620, 80, 100, 170, [(670, 74, "middle"), ("J1 " + t["usb"], "r")],
              [("R", 105, "VBUS", ""), ("R", 135, "D−", ""), ("R", 165, "D+", ""), ("R", 195, "CC1", ""), ("R", 225, "CC2", ""), ("B", 670, "GND", "")])
    s.gnd(*j1["GND"])
    s.label(750, 135, "USB_DM", "R"); s.label(750, 165, "USB_DP", "R")
    for yy in (195, 225):
        s.wire((750, yy), (770, yy)); s.res_h(800, yy, "", ""); s.wire((830, yy), (850, yy))
    s.wire((850, 195), (850, 240)); s.gnd(850, 240)
    s.text(772, 252, "R4, R5", "r"); s.text(772, 267, n("5,1 kΩ"), "v")
    s.wire(j1["VBUS"], (1010, 105))
    s.dot(870, 105); s.wire((870, 105), (870, 70), (880, 70)); s.label(880, 70, "VBUS", "R", "pwr")
    s.dot(910, 105); s.wire((910, 105), (910, 120)); s.res_v(910, 150, "R2", "100 kΩ", side="L")
    s.wire((910, 180), (910, 200)); s.dot(910, 190); s.res_v(910, 230, "R3", "100 kΩ", side="L"); s.gnd(910, 260)
    s.wire((910, 190), (935, 190)); s.label(935, 190, "VBUS_DET", "R")
    s.dot(975, 105); s.wire((975, 105), (975, 112)); s.cap_v(975, 132, "C3", "1 µF"); s.gnd(975, 152)
    u2 = s.ic(1040, 80, 120, 90, [(1100, 128, "middle"), ("U2", "b"), ("MCP1700-33", "v"), (n(t["ldo"]), "v")],
              [("L", 105, "IN", ""), ("R", 105, "OUT", ""), ("B", 1100, "", "")])
    s.gnd(*u2[""])
    s.wire(u2["OUT"], (1260, 105)); s.dot(1225, 105); s.wire((1225, 105), (1225, 115))
    s.cap_v(1225, 135, "C4", "1 µF", side="L"); s.gnd(1225, 155)
    s.diode_h(1280, 105, "D1", t["schottky"]); s.wire((1300, 105), (1330, 105)); s.label(1330, 105, "VDD", "R", "pwr")

    s.label(1490, 105, "VDD", "L", "pwr"); s.wire((1490, 105), (1550, 105))
    s.pmos_h(1580, 105, "Q3", t["pfet"], left="S", right="D")
    s.dot(1520, 105); s.wire((1520, 105), (1520, 115)); s.res_v(1520, 145, "R6", "100 kΩ", side="L")
    s.wire((1520, 175), (1520, 185), (1580, 185)); s.wire((1580, 139), (1580, 215)); s.dot(1580, 185)
    s.label(1580, 215, "EPD_PWR", "L")
    s.wire((1610, 105), (1680, 105)); s.dot(1650, 105); s.wire((1650, 105), (1650, 115))
    s.cap_v(1650, 135, "C5", "1 µF"); s.gnd(1650, 155)
    s.label(1680, 105, "VEPD", "R", "pwr")
    s.text(1480, 262, t["disp_sw"], "s")

    # ================= SAMR34 ==========================================
    s.panel(30, 340, 1100, 755, t["s_mcu"])
    lp = [("L", 440, "RFI_LF", "H1"), ("L", 540, "XTA", "H6"), ("L", 580, "PA09", "F5"), ("L", 690, "PA00 XIN32", "A3"),
          ("L", 750, "PA01 XOUT32", "A4"), ("L", 800, "RESET", "B6"), ("L", 840, "PA30 SWCLK", "C5"), ("L", 870, "PA31 SWDIO", "D5"),
          ("L", 940, "VSW", "A6"), ("L", 980, "VDDCORE", "A5"), ("T", 590, "VDD", ""), ("T", 720, "VDDANA", ""), ("B", 640, "GND", "")]
    rp = [(440, "PA16", "F7", "EPD_MOSI"), (470, "PA17", "E6", "EPD_SCK"), (500, "PA18", "E7", "EPD_CS"), (530, "PA19", "E8", "EPD_DC"),
          (560, "PA14", "F8", "EPD_RST"), (590, "PA15", "G8", "EPD_BUSY"), (620, "PA27", "E4", "EPD_PWR"),
          (680, "PA24", "B8", "USB_DM"), (710, "PA25", "C8", "USB_DP"), (740, "PA22", "D8", "VBUS_DET"),
          (780, "PA06", "E3", None), (830, "PA07", "F3", None), (920, "PA04", "D3", None), (980, "PA05", "C4", None)]
    u1 = s.ic(490, 400, 300, 640, [(640, 575, "middle"), ("U1", "b"), ("SAMR34J18B", "r")] + [(x, "v") for x in t["mcu"]],
              lp + [("R", yy, name, ball) for yy, name, ball, _ in rp])
    for yy, name, ball, net in rp:
        if net:
            s.wire((820, yy), (850, yy)); s.label(850, yy, net, "R")
    s.text(850, 420, "SERCOM1 SPI", "s")
    s.text(850, 660, t["usb_opt"], "s")
    # Supply: VDD directly, VDDANA and the radio behind a ferrite bead
    s.label(560, 370, "VDD", "L", "pwr"); s.wire((560, 370), (620, 370)); s.dot(590, 370)
    s.ind_h(650, 370, "L5", "BLM15AG121", rf=False); s.wire((680, 370), (750, 370)); s.dot(720, 370)
    s.cap_h(770, 370, one="C19 10 µF"); s.wire((790, 370), (805, 370)); s.gnd(805, 370)
    s.gnd(*u1["GND"])

    # RF input: chip antenna, matching, SAW band-pass, RX matching
    s.text(95, 383, t["rf1"], "v"); s.text(95, 399, t["rf2"], "v")
    s.antenna(70, 440); s.text(38, 462, "AE1", "r")
    s.wire((70, 440), (130, 440), rf=True); s.ind_h(160, 440, "L1", "", rf=True)
    s.dot(90, 440, rf=True); s.wire((90, 440), (90, 500), rf=True)
    s.add(f'<rect class="c f" x="83" y="500" width="14" height="14" rx="2"/>')
    s.text(40, 532, "AE2", "r"); s.text(72, 532, t["ae2a"], "v"); s.text(40, 547, t["ae2b"], "v"); s.wire((190, 440), (235, 440), rf=True)
    s.add(f'<rect class="c ic" x="235" y="420" width="60" height="40" rx="3"/>'); s.text(265, 445, "FL1", "b", "middle")
    s.text(230, 434, "B", "q", "end"); s.text(300, 434, "E", "q")
    s.wire((265, 460), (265, 472)); s.gnd(265, 472)
    s.wire((295, 440), (305, 440), rf=True); s.cap_h(325, 440, "C12", "", rf=True); s.wire((345, 440), (380, 440), rf=True)
    s.ind_h(410, 440, "L4", "", rf=True); s.wire((440, 440), u1["RFI_LF"], rf=True)
    for x, ref, side in ((115, "C10", "R"), (212, "C11", "L"), (362, "C13", "R")):
        s.dot(x, 440, rf=True); s.wire((x, 440), (x, 456)); s.cap_v(x, 476, ref, "", side=side); s.gnd(x, 496)

    # TCXO: output straight to XTA, supplied from PA09 (as in the Microchip reference)
    x1 = s.ic(110, 555, 130, 70, [(175, 583, "middle"), ("X1", "b"), (t["tcxo"], "v")],
              [("R", 570, "OUT", ""), ("R", 610, "VCC", ""), ("B", 140, "", "")])
    s.gnd(*x1[""])
    s.wire(x1["OUT"], (270, 540), u1["XTA"])
    s.wire(x1["VCC"], (410, 610), (410, 580), u1["PA09"])
    s.dot(310, 610); s.wire((310, 610), (310, 618)); s.cap_v(310, 638, "C14", "100 nF"); s.gnd(310, 658)

    # Watch crystal
    s.wire(u1["PA00 XIN32"], (260, 690)); s.wire(u1["PA01 XOUT32"], (260, 750))
    s.dot(370, 690); s.dot(370, 750); s.wire((370, 690), (370, 714)); s.wire((370, 726), (370, 750))
    s.add(f'<path class="c" stroke-width="2.2" d="M358 714h24M358 726h24"/><rect class="c f" x="358" y="717" width="24" height="6"/>')
    s.text(388, 716, "Y1", "r"); s.text(388, 731, n(t["xtal"]), "v")
    s.cap_h(240, 690, one="C15 10 pF"); s.cap_h(240, 750, one="C16 10 pF")
    s.wire((220, 690), (195, 690), (195, 765)); s.wire((220, 750), (195, 750)); s.dot(195, 750); s.gnd(195, 765)
    # Reset and SWD
    s.label(110, 800, "VDD", "L", "pwr"); s.wire((110, 800), (130, 800)); s.res_h(160, 800, "R7", "10 kΩ")
    s.wire((190, 800), u1["RESET"]); s.dot(250, 800); s.wire((250, 800), (250, 815))
    s.cap_v(250, 835, "C17", "100 nF", side="L"); s.gnd(250, 855)
    s.dot(310, 800); s.wire((310, 800), (310, 775), (320, 775)); s.label(320, 775, "RESET", "R")
    s.label(445, 840, "SWCLK", "L"); s.wire((445, 840), (460, 840))
    s.label(445, 870, "SWDIO", "L"); s.wire((445, 870), (460, 870))
    # SWD connector
    s.text(50, 892, "J3  " + t["swd"], "r")
    s.label(100, 915, "VDD", "L", "pwr"); s.wire((100, 915), (125, 915)); s.res_h(155, 915, "", ""); s.wire((185, 915), (200, 915))
    s.label(200, 915, "SWCLK", "R"); s.text(275, 919, "R13 1 kΩ", "v")
    rows = [(952, "VTref", "1", "VDD", "pwr"), (976, "SWDIO", "2", "SWDIO", "sig"), (1000, "nRESET", "3", "RESET", "sig"),
            (1024, "SWCLK", "4", "SWCLK", "sig"), (1048, "GND", "5", None, None), (1072, "SWO", "6", None, None)]
    j3 = s.ic(60, 937, 110, 148, [(115, 0, "middle")], [("R", yy, nm, num) for yy, nm, num, _, _ in rows])
    for yy, nm, num, net, kind in rows:
        if net:
            s.label(200, yy, net, "R", kind)
    s.wire((200, 1048), (215, 1048)); s.gnd(215, 1048)
    s.add(f'<path class="c" d="M194 1066l12 12M194 1078l12 -12"/>')
    # Inductor of the switching regulator (optional)
    s.ind_h(400, 940, "L3", t["l3"], rf=False); s.wire((430, 940), u1["VSW"])
    s.wire((370, 940), (340, 940), (340, 980), u1["VDDCORE"]); s.dot(340, 980)
    s.wire((340, 980), (340, 995)); s.cap_v(340, 1015, "C18", "1 µF"); s.gnd(340, 1035)

    # LED
    s.res_h(890, 780, "R8", "220 Ω"); s.wire((820, 780), (860, 780)); s.wire((920, 780), (960, 780))
    s.diode_h(980, 780, "", "D2 " + t["led"], flip=True)
    s.add(f'<path class="c" stroke-width="1.4" d="M984 766l8 -9M992 757l-5 1M992 757l-1 5M974 766l8 -9M982 757l-5 1M982 757l-1 5"/>')
    s.wire((1000, 780), (1040, 780)); s.label(1040, 780, "VDD", "R", "pwr")
    # Button
    s.wire((820, 830), (940, 830)); s.switch_h(970, 830, "", t["key"]); s.text(1010, 818, "SW1", "r")
    s.wire((1000, 830), (1050, 830), (1050, 845)); s.gnd(1050, 845)
    # Piezo between two PWM outputs in antiphase
    s.res_h(890, 920, "R9", "100 Ω"); s.wire((820, 920), (860, 920)); s.wire((920, 920), (1010, 920))
    s.res_h(890, 980, "R10", "100 Ω"); s.wire((820, 980), (860, 980)); s.wire((920, 980), (1010, 980))
    s.crystal_v(1010, 950, "BZ1", t["piezo"])
    s.text(850, 1030, t["pwm"], "s")

    # ================= E-Ink ============================================
    s.panel(1150, 340, 600, 755, t["s_epd"])
    lpins = [(410, "GDR", "2", "GDR"), (438, "RESE", "3", "RESE"), (466, "PREVGH", "21", "PREVGH"), (494, "PREVGL", "23", "PREVGL"),
             (522, "BUSY", "9", "EPD_BUSY"), (550, "RST", "10", "EPD_RST"), (578, "D/C", "11", "EPD_DC"), (606, "CS", "12", "EPD_CS"),
             (634, "SCLK", "13", "EPD_SCK"), (662, "SDI", "14", "EPD_MOSI"), (690, "VDDIO", "15", None), (718, "VCI", "16", None),
             (746, "BS", "8", None), (774, "VSS", "17", None)]
    rpins = [(420, "VGL", "4", "C20"), (460, "VGH", "5", "C21"), (500, "VDD", "18", "C22"), (540, "VPP", "19", "C23"),
             (580, "VSH", "20", "C24"), (620, "VSL", "22", "C25"), (660, "VCOM", "24", "C26"),
             (710, "HLT_CTL", "1", None), (738, "TSCL", "6", None), (766, "TSDA", "7", None)]
    s.ic(1420, 390, 160, 405, [(1500, 814, "middle"), ("J2  " + n(t["fpc"]), "r")],
         [("L", yy, nm, num) for yy, nm, num, _ in lpins] + [("R", yy, nm, num) for yy, nm, num, _ in rpins])
    for yy, nm, num, net in lpins:
        if net:
            s.label(1390, yy, net, "L", "sig")
    s.wire((1390, 690), (1375, 690), (1375, 718), (1390, 718)); s.dot(1375, 704); s.wire((1375, 704), (1360, 704)); s.label(1360, 704, "VEPD", "L", "pwr")
    s.wire((1390, 746), (1375, 746), (1375, 774), (1390, 774)); s.dot(1375, 774); s.wire((1375, 774), (1375, 786)); s.gnd(1375, 786)
    for yy, nm, num, ref in rpins:
        if ref:
            s.wire((1610, yy), (1640, yy)); s.cap_h(1660, yy, one=f"{ref} 1 µF"); s.wire((1680, yy), (1715, yy)); s.dot(1715, yy)
        else:
            s.add(f'<path class="c" d="M1604 {yy-6}l12 12M1604 {yy+6}l12 -12"/>'); s.text(1624, yy + 4, t["nc"], "s")
    s.wire((1715, 420), (1715, 680)); s.gnd(1715, 680)

    s.text(1165, 842, t["boost"], "s")
    y = 880
    s.label(1230, y, "VEPD", "L", "pwr"); s.wire((1230, y), (1290, y))
    s.dot(1255, y); s.wire((1255, y), (1255, y + 6)); s.cap_v(1255, y + 26, "C27", n("4,7 µF"), side="L"); s.gnd(1255, y + 46)
    s.ind_h(1320, y, "L2", "68 µH", rf=False); s.wire((1350, y), (1540, y))
    # Switching transistor
    s.dot(1390, y); s.wire((1390, y), (1390, 930)); s.nmos(1390, 960, "Q2", "Si1308EDL")
    s.label(1290, 960, "GDR", "L"); s.wire((1290, 960), (1360, 960)); s.dot(1325, 960)
    s.res_v(1325, 1000, "R11", "10 kΩ", side="L"); s.wire((1325, 960), (1325, 970)); s.gnd(1325, 1030)
    s.wire((1390, 990), (1390, 1005)); s.dot(1390, 997); s.wire((1390, 997), (1405, 997)); s.label(1405, 997, "RESE", "R")
    s.res_v(1390, 1035, "R12", "3 Ω *"); s.gnd(1390, 1065)
    # Charge pump
    s.dot(1510, y); s.wire((1510, y), (1510, 895)); s.cap_v(1510, 915, "C28", n("4,7 µF"), side="L"); s.wire((1510, 935), (1510, 990))
    s.dot(1510, 970); s.diode_down(1510, 1010, "D4", "MBR0530"); s.gnd(1510, 1030)
    s.wire((1510, 970), (1560, 970)); s.diode_h(1580, 970, "D5", "", flip=True); s.wire((1600, 970), (1650, 970))
    s.dot(1630, 970); s.wire((1630, 970), (1630, 985)); s.cap_v(1630, 1005, "C30", "1 µF"); s.gnd(1630, 1025)
    s.label(1650, 970, "PREVGL", "R")
    s.diode_h(1560, y, "D3", "MBR0530"); s.wire((1580, y), (1650, y))
    s.dot(1620, y); s.wire((1620, y), (1620, y + 6)); s.cap_v(1620, y + 26, "C29", "1 µF"); s.gnd(1620, y + 46)
    s.label(1650, y, "PREVGH", "R")

    # ================= Notes and title block ==========================
    s.text(42, 1114, t["notes_h"], "h")
    for i, line in enumerate(t["notes"]):
        s.add(f'<text x="42" y="{1129 + i*13.6}" class="v" xml:space="preserve">{escape(line)}</text>')
    bx, by, bw, bh = 1330, 1125, 420, 120
    s.add(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" fill="#fff" stroke="{INK}" stroke-width="1.6"/>')
    s.add(f'<path d="M{bx} {by+62}h{bw}M{bx} {by+91}h{bw}M{bx+250} {by+62}v58" stroke="{INK}" stroke-width="1.2" fill="none"/>')
    s.text(bx + 14, by + 32, t["title"], "t1"); s.text(bx + 14, by + 52, t["sub"], "t2")
    s.text(bx + 14, by + 81, t["rev"], "t2"); s.text(bx + 264, by + 81, t["sheet"], "t2")
    s.text(bx + 14, by + 110, "DJ0SH · hambird.de", "t2"); s.text(bx + 264, by + 110, t["freq"], "t2")
    s.add("</svg>")
    return "\n".join(s.o) + "\n"


if __name__ == "__main__":
    outdir = sys.argv[1] if len(sys.argv) > 1 else "."
    for lang, t in T.items():
        path = f"{outdir}/{t['file']}"
        with open(path, "w", encoding="utf-8") as f:
            f.write(build(t))
        print(path)
