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
        title="HamBird-Empfänger", sub="Schaltplan · CSS-Pager 434,900 MHz, STM32WLE5, E-Ink",
        rev="Version 1.0 · Stand 12/2026", sheet="Blatt 1/1", freq="434,900 MHz · SF9",
        s_pwr="Stromversorgung: CR2032, Display-Schalter",
        s_mcu="STM32WLE5: Takt, HF-Eingang, SWD, LED, Taste, Piezo",
        s_epd="E-Ink-Display 1,54″ mit Treiber (nach Waveshare-Referenz)",
        bat="CR2032", pfet="P-MOSFET",
        sup_h="U1: Versorgungs- und HF-Pins (UFQFPN48)",
        sup=["VDD (11, 44), VDDA (41), VBAT (37), VDDRF (28), VDDSMPS (46): an VDD, je 100 nF",
             "VFBSMPS (45), VDDRF1V55 (29), VDDPA (25): gemeinsam 1,55 V, C18 470 nF",
             "VR_PA (24): 100 nF nach Masse · RFO_LP (22), RFO_HP (23), PB0 (30): offen",
             "VSSSMPS (48) und die Massefläche unter dem Gehäuse: an Masse"],
        disp_sw="Display ein: EPD_PWR = low", mcu=["Cortex-M4 mit", "CSS-Transceiver", "(UFQFPN48, 7 × 7 mm)", "",
                                                 "nur Empfang:", "RFO_LP, RFO_HP", "bleiben offen"],
        rf1="AE1 Yageo ANT1204F002R0433A · C10, C11 6,8 pF · L1 16 nH",
        rf2="C33 68 pF · C34 1 pF n. b. · C12 3,6 pF · L4 33 nH · C13 4,7 pF",
        ae2a="Lötpad für Drahtwendel", ae2b="(statt AE1 bestücken)", xtal="32,768 kHz", l3="15 µH",
        swd="SWD, Tag-Connect TC2030-NL (nur Lötflächen)",
        led="blau", key="Contact-Taste", piezo="Piezo 4 kHz", pwm="TIM2 CH1 / CH2, gegenphasig",
        fpc="FPC 24-polig, 0,5 mm", nc="n. c.", boost="Hochsetzsteller und Ladungspumpe für die Gate-Spannungen",
        notes_h="Hinweise",
        notes=[
            "1. Entwurf, nicht aufgebaut. Empfangsstrecke wie im ST-Referenzdesign MB1389 Low-band (Rev. E-02), ohne Antennenschalter: Tiefpass C10/L1/C11, C33, Anpassung C12/L4/C13.",
            "    Die Werte gelten dort für UFBGA73 und das ST-Board, hier sind es Startwerte (LNA laut AN5457: 146 + j204 Ω im UFQFPN48). Abgleich am Netzwerkanalysator. Pins nach DS13105 Rev 12.",
            "2. AE1: 12,3 × 4 × 1,6 mm; Yageo misst 28 % Wirkungsgrad auf 75 × 40 mm mit 15 mm Massefreifläche, hier weniger. AE2: Lötpad für eine Drahtwendel statt AE1, dann neu abgleichen.",
            "3. Kein Bandpass, wie in der Referenz. Bei starken Signalen außerhalb des Bandes kann statt C33 ein SAW-Filter sitzen (z. B. SF0433BA02629S, typ. 1,4 / max. 2,8 dB). C10/L1/C11 passen auch AE1 an.",
            "4. U1: STM32WLE5CC; kleiner wäre der STM32WLE5JC (UFBGA73, 5 × 5 mm, andere Anpasswerte). Mit L3 (Schaltregler) braucht der Empfang 4,8 mA, ohne L3 (Linearregler, VLXSMPS offen) 8,9 mA.",
            "    X1: Quarz NDK NX2016SA-32M-EXS00A-CS06465 (32 MHz, 10 pF, 60 Ω, 2,0 × 1,6 mm) direkt an OSC_IN/OSC_OUT; die Lastkapazitäten sind in U1 einstellbar. Kein TCXO: der Empfänger sendet nie.",
            "5. J3: Programmierung und Debug über SWD, Lötflächen ohne Bauteil. Belegung vor dem Layout mit dem Kabel TC2030-CTX-NL abgleichen. R7 hält BOOT0 auf Masse: Start aus dem Flash.",
            "6. Kein USB am STM32WLE5. Eingebauter Bootloader (AN2606): USART2 an PA2/PA3 = TP1/TP2, 8E1; startet bei leerem Flash oder BOOT0 = high. C1 leckstromarm (< 1 µA).",
            "7. R12: 3 Ω (schwarz/weiß) oder 0,47 Ω (mehrfarbig) laut Waveshare, für das BWRY-Panel nach dessen Datenblatt. D2: blaue LED mit niedriger Flussspannung. Y1: NX2012SA-32.768K-EXS00A-MU00530 (7 pF).",
            "8. BZ1: Murata PKLCS1212E4001-R1, 12 × 12 × 3 mm, 4 kHz, 19,5 nF, min. 75 dB in 10 cm bei ±1,5 V. Zwischen PA15 und PB3 gegenphasig betrieben: doppelter Hub, unter 1 mA.",
        ],
    ),
    "en": dict(
        file="hambird-receiver-schematic.svg", dec=".",
        title="HamBird receiver", sub="Schematic · CSS pager 434.900 MHz, STM32WLE5, e-ink",
        rev="Version 1.0 · as of 12/2026", sheet="Sheet 1/1", freq="434.900 MHz · SF9",
        s_pwr="Power supply: CR2032, display switch",
        s_mcu="STM32WLE5: clocks, RF input, SWD, LED, button, piezo",
        s_epd="1.54″ e-ink display with driver (after the Waveshare reference)",
        bat="CR2032", pfet="P-MOSFET",
        sup_h="U1: supply and RF pins (UFQFPN48)",
        sup=["VDD (11, 44), VDDA (41), VBAT (37), VDDRF (28), VDDSMPS (46): to VDD, 100 nF each",
             "VFBSMPS (45), VDDRF1V55 (29), VDDPA (25): joined, 1.55 V, C18 470 nF",
             "VR_PA (24): 100 nF to ground · RFO_LP (22), RFO_HP (23), PB0 (30): open",
             "VSSSMPS (48) and the exposed pad under the package: to ground"],
        disp_sw="Display on: EPD_PWR = low", mcu=["Cortex-M4 with", "CSS transceiver", "(UFQFPN48, 7 × 7 mm)", "",
                                                "receive only:", "RFO_LP, RFO_HP", "left open"],
        rf1="AE1 Yageo ANT1204F002R0433A · C10, C11 6.8 pF · L1 16 nH",
        rf2="C33 68 pF · C34 1 pF n. f. · C12 3.6 pF · L4 33 nH · C13 4.7 pF",
        ae2a="pad for a wire helix", ae2b="(fit instead of AE1)", xtal="32.768 kHz", l3="15 µH",
        swd="SWD, Tag-Connect TC2030-NL (pads only)",
        led="blue", key="Contact button", piezo="Piezo 4 kHz", pwm="TIM2 CH1 / CH2, antiphase",
        fpc="FPC 24-pin, 0.5 mm", nc="n. c.", boost="Boost converter and charge pump for the gate voltages",
        notes_h="Notes",
        notes=[
            "1. Draft, not built. Receive path as in the ST reference design MB1389 low band (rev. E-02), without the RF switch: low-pass C10/L1/C11, C33, matching C12/L4/C13.",
            "    There the values apply to UFBGA73 and the ST board; here they are starting points (LNA per AN5457: 146 + j204 Ω in UFQFPN48). Tune on a network analyser. Pins per DS13105 Rev 12.",
            "2. AE1: 12.3 × 4 × 1.6 mm; Yageo measures 28 % efficiency on 75 × 40 mm with 15 mm ground clearance, less here. AE2: pad for a wire helix instead of AE1, then re-tune.",
            "3. No band-pass, as in the reference. With strong out-of-band signals a SAW filter can take the place of C33 (e.g. SF0433BA02629S, typ. 1.4 / max. 2.8 dB). C10/L1/C11 also match AE1.",
            "4. U1: STM32WLE5CC; the STM32WLE5JC (UFBGA73, 5 × 5 mm, different matching values) would be smaller. With L3 (switching regulator) receive draws 4.8 mA, without L3 (linear regulator, VLXSMPS open) 8.9 mA.",
            "    X1: crystal NDK NX2016SA-32M-EXS00A-CS06465 (32 MHz, 10 pF, 60 Ω, 2.0 × 1.6 mm) straight at OSC_IN/OSC_OUT; the load capacitors are adjustable inside U1. No TCXO: the receiver never transmits.",
            "5. J3: programming and debug over SWD, pads without a part. Check the pinout against the TC2030-CTX-NL cable before layout. R7 holds BOOT0 low: boot from flash.",
            "6. No USB on the STM32WLE5. Built-in bootloader (AN2606): USART2 on PA2/PA3 = TP1/TP2, 8E1; starts with empty flash or BOOT0 high. C1 low-leakage (< 1 µA).",
            "7. R12: 3 Ω (black/white) or 0.47 Ω (multi-colour) per Waveshare; for the BWRY panel see its data sheet. D2: blue LED with a low forward voltage. Y1: NX2012SA-32.768K-EXS00A-MU00530 (7 pF).",
            "8. BZ1: Murata PKLCS1212E4001-R1, 12 × 12 × 3 mm, 4 kHz, 19.5 nF, min. 75 dB at 10 cm with ±1.5 V. Driven in antiphase between PA15 and PB3: double swing, below 1 mA.",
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
    s.battery(80, 150, "BT1", t["bat"]); s.wire((80, 120), (80, y), (470, y)); s.gnd(80, 180)
    for x, ref, val, pol in ((330, "C1", "220 µF", True), (410, "C2", "100 nF", False)):
        s.dot(x, y); s.wire((x, y), (x, y + 10)); s.cap_v(x, y + 30, ref, val, pol); s.gnd(x, y + 50)
    s.label(470, y, "VDD", "R", "pwr")
    s.text(640, 100, t["sup_h"], "r")
    for i, line in enumerate(t["sup"]):
        s.text(640, 124 + i * 20, line, "v")

    s.label(1490, 105, "VDD", "L", "pwr"); s.wire((1490, 105), (1550, 105))
    s.pmos_h(1580, 105, "Q3", t["pfet"], left="S", right="D")
    s.dot(1520, 105); s.wire((1520, 105), (1520, 115)); s.res_v(1520, 145, "R6", "100 kΩ", side="L")
    s.wire((1520, 175), (1520, 185), (1580, 185)); s.wire((1580, 139), (1580, 215)); s.dot(1580, 185)
    s.label(1580, 215, "EPD_PWR", "L")
    s.wire((1610, 105), (1680, 105)); s.dot(1650, 105); s.wire((1650, 105), (1650, 115))
    s.cap_v(1650, 135, "C5", "1 µF"); s.gnd(1650, 155)
    s.label(1680, 105, "VEPD", "R", "pwr")
    s.text(1480, 262, t["disp_sw"], "s")

    # ================= STM32WLE5 =======================================
    s.panel(30, 340, 1100, 755, t["s_mcu"])
    lp = [("L", 440, "RFI_P", "20"), ("L", 480, "RFI_N", "21"), ("L", 570, "OSC_IN", "26"), ("L", 610, "OSC_OUT", "27"),
          ("L", 690, "PC14 OSC32_IN", "39"), ("L", 750, "PC15 OSC32_OUT", "40"), ("L", 800, "NRST", "18"),
          ("L", 840, "PA14 SWCLK", "42"), ("L", 870, "PA13 SWDIO", "36"), ("L", 900, "PH3 BOOT0", "19"),
          ("L", 960, "VLXSMPS", "47"), ("L", 1000, "VFBSMPS", "45"), ("L", 1025, "VDDRF1V55", "29"),
          ("T", 590, "VDD", ""), ("B", 640, "GND", "")]
    rp = [(440, "PA7", "15", "EPD_MOSI"), (470, "PA5", "13", "EPD_SCK"), (500, "PA4", "12", "EPD_CS"), (530, "PA6", "14", "EPD_DC"),
          (560, "PA8", "16", "EPD_RST"), (590, "PB12", "32", "EPD_BUSY"), (620, "PB2", "31", "EPD_PWR"),
          (680, "PA2", "9", None), (710, "PA3", "10", None),
          (780, "PB5", "3", None), (830, "PA0", "7", None), (920, "PA15", "43", None), (980, "PB3", "1", None)]
    u1 = s.ic(490, 400, 300, 640, [(672, 600, "middle"), ("U1", "b"), ("STM32WLE5CC", "r")] + [(x, "v") for x in t["mcu"]],
              lp + [("R", yy, name, num) for yy, name, num, _ in rp])
    for yy, name, num, net in rp:
        if net:
            s.wire((820, yy), (850, yy)); s.label(850, yy, net, "R")
    s.text(850, 420, "SPI1", "s")
    s.label(560, 370, "VDD", "L", "pwr"); s.wire((560, 370), (750, 370)); s.dot(590, 370)
    s.cap_h(770, 370, one=n("C19 4,7 µF")); s.wire((790, 370), (805, 370)); s.gnd(805, 370)
    s.gnd(*u1["GND"])

    # RF input as in the ST reference design MB1389 low band, without the RF switch: chip antenna, low-pass,
    # DC block, matching to the differential LNA input
    s.text(95, 383, t["rf1"], "v"); s.text(95, 399, n(t["rf2"]), "v")
    s.antenna(70, 440); s.text(38, 462, "AE1", "r")
    s.wire((70, 440), (130, 440), rf=True); s.ind_h(160, 440, "L1", "", rf=True)
    s.dot(90, 440, rf=True); s.wire((90, 440), (90, 500), rf=True)
    s.add(f'<rect class="c f" x="83" y="500" width="14" height="14" rx="2"/>')
    s.text(40, 532, "AE2", "r"); s.text(72, 532, t["ae2a"], "v"); s.text(40, 547, t["ae2b"], "v"); s.wire((190, 440), (235, 440), rf=True)
    s.wire((235, 440), (240, 440), rf=True); s.cap_h(260, 440, "C33", "", rf=True)
    s.wire((280, 440), (305, 440), rf=True); s.cap_h(325, 440, "C12", "", rf=True); s.wire((345, 440), u1["RFI_P"], rf=True)
    s.dot(370, 440, rf=True); s.wire((370, 440), (370, 480), (380, 480), rf=True)
    s.ind_h(410, 480, "", "", rf=True); s.text(410, 461, "L4", "r", "middle"); s.wire((440, 480), u1["RFI_N"], rf=True)
    s.dot(450, 480, rf=True); s.wire((450, 480), (450, 490)); s.cap_v(450, 510, "C13", "", side="L"); s.gnd(450, 530)
    for x, ref, side in ((115, "C10", "R"), (212, "C11", "L"), (292, "C34", "L")):
        s.dot(x, 440, rf=True); s.wire((x, 440), (x, 456)); s.cap_v(x, 476, ref, "", side=side); s.gnd(x, 496)

    # 32 MHz crystal straight at OSC_IN/OSC_OUT; the load capacitors are inside U1
    s.wire(u1["OSC_IN"], (370, 570), (370, 584)); s.wire(u1["OSC_OUT"], (370, 610), (370, 596))
    s.add(f'<path class="c" stroke-width="2.2" d="M358 584h24M358 596h24"/><rect class="c f" x="358" y="587" width="24" height="6"/>')
    s.text(346, 586, "X1", "r", "end"); s.text(346, 601, "NX2016SA 32 MHz", "v", "end")

    # Watch crystal
    s.wire(u1["PC14 OSC32_IN"], (260, 690)); s.wire(u1["PC15 OSC32_OUT"], (260, 750))
    s.dot(370, 690); s.dot(370, 750); s.wire((370, 690), (370, 714)); s.wire((370, 726), (370, 750))
    s.add(f'<path class="c" stroke-width="2.2" d="M358 714h24M358 726h24"/><rect class="c f" x="358" y="717" width="24" height="6"/>')
    s.text(388, 716, "Y1", "r"); s.text(388, 731, "NX2012SA · 7 pF", "v"); s.text(388, 745, n(t["xtal"]), "v")
    s.cap_h(240, 690, one="C15 8,2 pF" if t["xtal"].count(",") else "C15 8.2 pF"); s.cap_h(240, 750, one="C16 8,2 pF" if t["xtal"].count(",") else "C16 8.2 pF")
    s.wire((220, 690), (195, 690), (195, 765)); s.wire((220, 750), (195, 750)); s.dot(195, 750); s.gnd(195, 765)
    # Reset (internal pull-up), SWD, BOOT0
    s.wire((250, 800), u1["NRST"]); s.wire((250, 800), (250, 815))
    s.cap_v(250, 835, "C17", "100 nF", side="L"); s.gnd(250, 855)
    s.dot(310, 800); s.wire((310, 800), (310, 775), (320, 775)); s.label(320, 775, "RESET", "R")
    s.label(445, 840, "SWCLK", "L"); s.wire((445, 840), (460, 840))
    s.label(445, 870, "SWDIO", "L"); s.wire((445, 870), (460, 870))
    s.res_h(400, 900, "", ""); s.wire((430, 900), (460, 900)); s.wire((370, 900), (330, 900)); s.gnd(330, 900)
    s.text(392, 922, "R7 10 kΩ", "v")
    # SWD connector
    s.text(50, 930, "J3  " + t["swd"], "r")
    rows = [(952, "VTref", "1", "VDD", "pwr"), (976, "SWDIO", "2", "SWDIO", "sig"), (1000, "nRESET", "3", "RESET", "sig"),
            (1024, "SWCLK", "4", "SWCLK", "sig"), (1048, "GND", "5", None, None), (1072, "SWO", "6", None, None)]
    j3 = s.ic(60, 937, 110, 148, [(115, 0, "middle")], [("R", yy, nm, num) for yy, nm, num, _, _ in rows])
    for yy, nm, num, net, kind in rows:
        if net:
            s.label(200, yy, net, "R", kind)
    s.wire((200, 1048), (215, 1048)); s.gnd(215, 1048)
    s.add(f'<path class="c" d="M194 1066l12 12M194 1078l12 -12"/>')
    # Inductor of the switching regulator (optional)
    s.ind_h(400, 960, "L3", t["l3"], rf=False); s.wire((430, 960), u1["VLXSMPS"])
    s.wire((370, 960), (340, 960), (340, 1000), u1["VFBSMPS"]); s.dot(340, 1000)
    s.wire(u1["VDDRF1V55"], (440, 1025), (440, 1000)); s.dot(440, 1000)
    s.wire((340, 1000), (340, 1010)); s.cap_v(340, 1030, "C18", "470 nF", side="L"); s.gnd(340, 1050)

    # Debug UART: two pads next to the SWD pads
    for yy, ref in ((680, "TP1  TX"), (710, "TP2  RX")):
        s.wire((820, yy), (880, yy))
        s.add(f'<rect class="c f" x="880" y="{yy-7}" width="14" height="14" rx="2"/>')
        s.text(902, yy + 5, ref, "r")
    s.text(850, 658, "Debug UART", "s")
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
