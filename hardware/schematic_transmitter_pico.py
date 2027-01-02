#!/usr/bin/env python3
"""Generates the schematic of the HamBird transmitter unit with the Pico 2 W as SVG (German and English), in the
look of schematic_transmitter.py. The KiCad project in kicad/hambird-transmitter-pico is the reference; this
drawing shows the same circuit for reading on the site.

Usage:  python3 schematic_transmitter_pico.py   ->  hambird-sendeeinheit-schaltplan.svg, hambird-transmitter-unit-schematic.svg
"""
import sys
from html import escape

from schematic_transmitter import BLUE, INK, MUTED, ORANGE, Svg, W

H = 1350                                               # taller than the other sheets: the notes need the room

T = {
    "de": dict(
        file="hambird-sendeeinheit-schaltplan.svg", comma=",",
        title="HamBird-Sendeeinheit", sub="Schaltplan · Pico 2 W, SX1268, RA60H4047M1 · über WLAN gesteuert",
        rev="Version 0.9 · Stand 12/2026", sheet="Blatt 1/1",
        s_pwr="Stromversorgung: 12,5 bis 13,8 V, Logik über galvanisch getrennten DC/DC-Wandler",
        s_ctl="Steuerung: Raspberry Pi Pico 2 W, SX1268-Modul, LEDs, Temperatur",
        s_gate="Sendefreigabe und Leistung: D/A-Wandler, Verstärker, Sperre",
        s_swr="SWR-Messung: zwei logarithmische Detektoren",
        s_rf="HF-Pfad 434,900 MHz", pad="3-dB-Dämpfungsglied", lpf="Tiefpass mit 7 Elementen, fg ≈ 480 MHz",
        ext="extern am Standort", ant="Rundstrahler", coax="Koax 50 Ω", nsock="N-Buchse",
        pwr_in="12,5–13,8 V / ≥ 15 A", dcdc="DC/DC isoliert", iso=("U5 trennt die Logikversorgung von der Zuleitung", "der Endstufe. Logik- und HF-Masse treffen sich", "nur in einem Punkt (NT1) neben U3: Der Rückstrom", "der Endstufe bleibt aus der Logik."),
        pico=("Raspberry Pi Pico 2 W", "aufgelötet", "WLAN · Zeit per SNTP"), mod=("SX1268-Modul", "E22-400M22S", "TCXO, +22 dBm"),
        leds=("Error", "Sync", "TX", "Beacon"), led_r="R1–R4: 330 Ω", reset="Reset", setup="Setup", heat="am Kühlkörper von U3",
        reg=("Linearregler 3,3 V für Funkmodul,", "D/A-Wandler und Detektoren"),
        dac="D/A-Wandler 12 Bit", opamp="½ LM358", vref="VREF = +3V3", vplus="V+ = +12V5",
        inhibit=("R8 100 kΩ hält PA_INHIBIT an +3V3: Q1 leitet,", "VGG = 0 V, bis der Pico freigibt, auch ohne Pico."),
        det="je Zweig: 56 Ω ∥ · 470 Ω · 51 Ω ∥ (−20 dB), 1 kΩ / 100 nF zum A/D-Eingang · U8, U9 an +3V3", detname="log. Detektor",
        coupler="Leiterbahn-Koppler", cplcap="≈ −19 dB", ferrite="Ferrit 17 A", pa="PA-Modul 400–470 MHz, 60 W", flange="Flansch", pin="Pin", pout="Pout",
        level1="≈ +20 dBm", level2="≈ +17 dBm", level3="≈ 50 W",
        notes_h="Hinweise",
        notes=[
            "1. Entwurf zur Diskussion, nicht aufgebaut. Bauteilwerte sind Startwerte, der HF-Teil ist nicht gemessen: Tiefpass abgleichen, Detektoren kalibrieren.",
            "2. Der Pico hält den Minutentakt selbst (Zeit per SNTP) und sendet Beacon, Rufe und Broadcast. Der HamBird-Server stellt ihn über WLAN ein.",
            "3. Ablauf je Frame: PA_INHIBIT auf Low → D/A-Wandler auf den Pegel → 10 ms → SX1268 sendet → D/A-Wandler auf 0 → PA_INHIBIT freigeben.",
            "4. VGG = 1,56 × DAC: 0 V aus, etwa 5 V volle Leistung. D6 begrenzt auf 5,6 V (absolut max. 6 V). Pegelplan: +20 dBm − 3 dB = 50 mW am PA-Eingang.",
            "5. Während jedes Frames misst der Pico Vor- und Rücklauf: bei zu hohem SWR erst halber Pegel, dann aus. TH1 pausiert den Sender bei heißem Kühlkörper.",
            "6. U10 erzeugt +3V3 linear aus +5 V: Die rund 140 mA des Funkmoduls und die Messung belasten den Schaltregler des Pico nicht (+3V3PI nur für den Pico und den Temperaturfühler).",
            "7. SMD: ICs in SOIC-8, Widerstände, Keramikkondensatoren und LEDs in 1206, D1 (SMB), D6 (SOD-123), U10 (SOT-223), Q1 (SOT-23), L1 (Ferrit 17 A), Elkos als SMD-Becher, L2 (12,5 × 12,5 mm), Taster, Pico aufgelötet. Bedrahtet nur: DC/DC-Wandler (SIP-8), Sicherungshalter, Klemme. U2 auf Adapter, C13–C16 Porzellan-Chips. U3 (60-W-Modul, 50 W) auf Kühlkörper: ≈ 125 W Aufnahme, 10 A.",
            "8. U4 ist kein Bauteil: zwei Leiterbahnen 2,9 mm breit, 1,3 mm Abstand, 28 mm lang koppeln mit rund 19 dB. An beiden Enden ist der Spalt über 10 mm auf 0,3 mm verengt (gedruckte Kapazität): Richtwirkung rund 21 statt 10 dB. Gerechnet, zu messen.",
            "9. L3 und L5 (22 nH): 3 Windungen Silberdraht 1 mm, Innendurchmesser 4 mm, 7,5 mm lang. L4 (24 nH): ebenso, 7 mm lang. Gerechnet; Abgleich durch Auseinanderziehen oder Zusammendrücken.   10. Platine 160 × 100 mm, 1,6 mm, vier Lagen: oben Bauteile und HF, Lage 2 Masse, Lage 3 Signale, unten Masse.",
        ],
    ),
    "en": dict(
        file="hambird-transmitter-unit-schematic.svg", comma=".",
        title="HamBird transmitter unit", sub="Schematic · Pico 2 W, SX1268, RA60H4047M1 · controlled over Wi-Fi",
        rev="Version 0.9 · as of 12/2026", sheet="Sheet 1/1",
        s_pwr="Power supply: 12.5 to 13.8 V, the logic through an isolated DC/DC converter",
        s_ctl="Control: Raspberry Pi Pico 2 W, SX1268 module, LEDs, temperature",
        s_gate="TX enable and power: D/A converter, amplifier, inhibit",
        s_swr="SWR bridge: two logarithmic detectors",
        s_rf="RF path 434.900 MHz", pad="3 dB attenuator", lpf="Low-pass with 7 elements, fc ≈ 480 MHz",
        ext="external, on site", ant="Omni antenna", coax="Coax 50 Ω", nsock="N socket",
        pwr_in="12.5–13.8 V / ≥ 15 A", dcdc="DC/DC isolated", iso=("U5 isolates the logic supply from the amplifier's", "feed. Logic ground and RF ground meet at one point", "only (NT1), next to U3: the PA's return current", "stays out of the logic."),
        pico=("Raspberry Pi Pico 2 W", "soldered on", "Wi-Fi · time by SNTP"), mod=("SX1268 module", "E22-400M22S", "TCXO, +22 dBm"),
        leds=("Error", "Sync", "TX", "Beacon"), led_r="R1–R4: 330 Ω", reset="Reset", setup="Setup", heat="on the heat sink of U3",
        reg=("Linear regulator 3.3 V for radio module,", "D/A converter and detectors"),
        dac="D/A converter 12 bit", opamp="½ LM358", vref="VREF = +3V3", vplus="V+ = +12V5",
        inhibit=("R8 100 kΩ holds PA_INHIBIT at +3V3: Q1 conducts,", "VGG = 0 V until released, also without a Pico."),
        det="each branch: 56 Ω ∥ · 470 Ω · 51 Ω ∥ (−20 dB), 1 kΩ / 100 nF to the A/D input · U8, U9 on +3V3", detname="log detector",
        coupler="Coupled lines", cplcap="≈ −19 dB", ferrite="ferrite 17 A", pa="PA module 400–470 MHz, 60 W", flange="flange", pin="Pin", pout="Pout",
        level1="≈ +20 dBm", level2="≈ +17 dBm", level3="≈ 50 W",
        notes_h="Notes",
        notes=[
            "1. Draft for discussion, not built. Component values are starting points; the RF section has not been measured: tune the low-pass, calibrate the detectors.",
            "2. The Pico keeps the minute itself (time by SNTP) and sends beacon, calls and broadcast. The HamBird server sets it up over Wi-Fi.",
            "3. Sequence per frame: PA_INHIBIT low → D/A converter to the level → 10 ms → SX1268 transmits → D/A converter to 0 → PA_INHIBIT released.",
            "4. VGG = 1.56 × DAC: 0 V off, about 5 V full power. D6 limits it to 5.6 V (absolute max. 6 V). Level plan: +20 dBm − 3 dB = 50 mW at the PA input.",
            "5. During every frame the Pico measures forward and reflected power: SWR too high means half the level first, then off. TH1 pauses the transmitter on a hot heat sink.",
            "6. U10 makes +3V3 from +5 V with a linear regulator: the radio module's 140 mA and the measurement do not load the Pico's switching regulator (+3V3PI for the Pico and the temperature sensor only).",
            "7. SMD: ICs in SOIC-8, resistors, ceramic capacitors and LEDs in 1206, D1 (SMB), D6 (SOD-123), U10 (SOT-223), Q1 (SOT-23), L1 (ferrite, 17 A), electrolytics as SMD cans, L2 (12.5 × 12.5 mm), buttons, the Pico soldered on. Through-hole only: DC/DC converter (SIP-8), fuse holder, terminal. U2 on an adapter, C13–C16 porcelain chips. U3 (60 W module, 50 W) on a heat sink: ≈ 125 W DC input, 10 A.",
            "8. U4 is not a part: two traces 2.9 mm wide, 1.3 mm apart, 28 mm long couple at roughly 19 dB. At both ends the gap narrows to 0.3 mm over 10 mm (a printed capacitance): directivity about 21 instead of 10 dB. Calculated, to be measured.",
            "9. L3 and L5 (22 nH): 3 turns of silvered wire 1 mm, inner diameter 4 mm, 7.5 mm long. L4 (24 nH): the same, 7 mm long. Calculated; tune by stretching or compressing.   10. Board 160 × 100 mm, 1.6 mm, four layers: top parts and RF, layer 2 ground, layer 3 signals, bottom ground.",
        ],
    ),
}


def led_h(s, x, y, ref, name):
    """LED lying down, anode at (x+20, y), cathode at (x-20, y)."""
    s.wire((x + 20, y), (x + 9, y)); s.wire((x - 9, y), (x - 20, y))
    s.add(f'<path class="c f" d="M{x+9} {y-9}v18l-18 -9z"/>')
    s.add(f'<path class="c" stroke-width="2.4" d="M{x-9} {y-9}v18"/>')
    s.add(f'<path class="c" stroke-width="1.3" d="M{x-2} {y-13}l-6 -7M{x+6} {y-13}l-6 -7"/>')
    s.text(x - 26, y - 14, ref + " " + name, "r", "end")


def build(t):
    c = lambda v: v.replace(".", t["comma"])
    s = Svg()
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
.t2{{font-size:14px}}.o{{font-size:13px;font-weight:600;fill:{ORANGE}}}
</style>""")
    s.add(f'<rect width="{W}" height="{H}" fill="#fff"/>')
    s.add(f'<rect x="10" y="10" width="{W-20}" height="{H-20}" fill="none" stroke="{INK}" stroke-width="2"/>')

    # ================= Power supply ====================================
    s.panel(30, 30, 1720, 200, t["s_pwr"])
    y = 110
    s.add(f'<rect class="c ic" x="60" y="{y-25}" width="60" height="90" rx="3"/>')
    s.text(90, y - 33, "J1", "r", "middle"); s.text(60, y + 88, t["pwr_in"], "v")
    s.text(72, y + 5, "+", "b"); s.text(72, y + 45, "−", "b")
    s.wire((120, y), (160, y)); s.fuse_h(190, y, "F1", "15 A")
    s.wire((220, y), (350, y)); s.ind_h(380, y, "L1", t["ferrite"], rf=False); s.wire((410, y), (500, y))
    s.wire((120, y + 40), (160, y + 40), (160, y + 62)); s.gnd(160, y + 62)
    s.dot(270, y); s.wire((270, y), (270, y + 10)); s.diode_v(270, y + 30, "D1", "P6SMB18A"); s.gnd(270, y + 50)
    s.dot(455, y); s.wire((455, y), (455, y + 10)); s.cap_v(455, y + 30, "C1", "1000 µF / 25 V", True); s.gnd(455, y + 50)
    s.label(500, y, "+12V5", "R", "pwr")

    s.label(660, y, "+12V5", "L", "pwr"); s.wire((660, y), (670, y))
    s.ind_h(700, y, "L2", "100 µH", rf=False); s.wire((730, y), (820, y))
    s.dot(770, y); s.wire((770, y), (770, y + 10)); s.cap_v(770, y + 30, "C2", "220 µF", True, side="L"); s.gnd(770, y + 50)
    u5 = s.ic(850, y - 25, 190, 90, [(945, y + 8, "middle"), ("U5", "b"), (t["dcdc"], "v"), ("TMR 6-1211", "v")],
              [("L", y, "+Vin", ""), ("L", y + 45, "−Vin", ""), ("R", y, "+Vout", ""), ("R", y + 45, "−Vout", "")])
    x, yy = u5["−Vin"]; s.wire((x, yy), (x, yy + 15)); s.gnd(x, yy + 15)
    x, yy = u5["−Vout"]; s.wire((x, yy), (1110, yy))
    s.add(f'<rect class="c f" x="1110" y="{yy-11}" width="52" height="22" rx="3"/>'); s.text(1136, yy + 5, "NT1", "r", "middle")
    s.wire((1162, yy), (1190, yy), (1190, yy + 15)); s.gnd(1190, yy + 15)
    s.wire(u5["+Vout"], (1340, y))
    s.dot(1280, y); s.wire((1280, y), (1280, y + 10)); s.cap_v(1280, y + 30, "C3", "220 µF", True); s.gnd(1280, y + 50)
    s.label(1340, y, "+5V", "R", "pwr")
    for i, line in enumerate(t["iso"]):
        s.text(1420, y - 8 + i * 17, line, "s")

    # ================= Control =========================================
    s.panel(30, 250, 1160, 600, t["s_ctl"])
    lp = [("L", 330, "VSYS", "39"), ("L", 360, "3V3 OUT", "36"), ("L", 390, "GND", "38"), ("L", 430, "RUN", "30"),
          ("L", 480, "GP2", "4"), ("L", 526, "GP3", "5"), ("L", 572, "GP4", "6"), ("L", 618, "GP5", "7"), ("L", 652, "GP6", "9"),
          ("L", 680, "GP26 ADC0", "31"), ("L", 710, "GP27 ADC1", "32"), ("L", 740, "GP28 ADC2", "34")]
    rp = [("R", 340, "GP19 MOSI", "25"), ("R", 370, "GP16 MISO", "21"), ("R", 400, "GP18 SCK", "24"), ("R", 430, "GP17 CS", "22"),
          ("R", 460, "GP20", "26"), ("R", 490, "GP21", "27"), ("R", 520, "GP22", "29"), ("R", 550, "GP14", "19"), ("R", 580, "GP15", "20"),
          ("R", 660, "GP10 SCK", "14"), ("R", 690, "GP11 MOSI", "15"), ("R", 720, "GP13 CS", "17"), ("R", 760, "GP12", "16")]
    u1 = s.ic(330, 300, 230, 520, [(345, 782, "start"), ("U1  " + t["pico"][0], "b"), (t["pico"][1] + " · " + t["pico"][2], "v")], lp + rp)
    s.label(240, 330, "+5V", "L", "pwr"); s.wire((240, 330), u1["VSYS"])
    s.label(240, 360, "+3V3PI", "L", "pwr"); s.wire((240, 360), u1["3V3 OUT"])
    s.wire(u1["GND"], (280, 390), (280, 398)); s.gnd(280, 398)
    s.wire(u1["RUN"], (200, 430)); s.wire((150, 430), (58, 430), (58, 438)); s.gnd(58, 438)
    s.add(f'<circle class="c f" cx="200" cy="430" r="3.5"/><circle class="c f" cx="150" cy="430" r="3.5"/><path class="c" d="M153 419h44M175 419v-8"/>')
    s.text(175, 404, "SW1 " + t["reset"], "r", "middle")
    for i, name in enumerate(t["leds"]):
        yy = 480 + i * 46
        s.res_h(250, yy, "R%d" % (i + 1), ""); s.wire((280, yy), (300, yy))
        led_h(s, 180, yy, "D%d" % (i + 2), name); s.wire((200, yy), (220, yy)); s.wire((160, yy), (70, yy))
    s.wire((70, 480), (70, 640)); s.gnd(70, 640)
    for yy in (526, 572): s.dot(70, yy)
    s.text(95, 702, t["led_r"], "s", "middle")
    s.wire(u1["GP6"], (200, 652)); s.wire((150, 652), (120, 652), (120, 664)); s.gnd(120, 664)
    s.add(f'<circle class="c f" cx="200" cy="652" r="3.5"/><circle class="c f" cx="150" cy="652" r="3.5"/><path class="c" d="M153 641h44M175 641v-6"/>')
    s.text(262, 645, "SW2 " + t["setup"], "r", "middle")
    for name, net in (("GP26 ADC0", "FWD"), ("GP27 ADC1", "REV"), ("GP28 ADC2", "TEMP")):
        x, yy = u1[name]; s.label(250, yy, net, "L"); s.wire((250, yy), (x, yy))

    mp = [("L", 340, "MOSI", ""), ("L", 370, "MISO", ""), ("L", 400, "SCK", ""), ("L", 430, "NSS", ""), ("L", 460, "NRST", ""),
          ("L", 490, "BUSY", ""), ("L", 520, "DIO1", ""), ("L", 550, "TXEN", ""), ("L", 580, "RXEN", ""),
          ("T", 880, "VCC", ""), ("B", 840, "GND", ""), ("R", 340, "ANT", "")]
    u2 = s.ic(760, 310, 160, 380, [(772, 608, "start"), ("U2", "b"), (t["mod"][0], "r"), (t["mod"][1], "v"), (t["mod"][2], "v")], mp)
    for a, b in (("GP19 MOSI", "MOSI"), ("GP16 MISO", "MISO"), ("GP18 SCK", "SCK"), ("GP17 CS", "NSS"), ("GP20", "NRST"),
                 ("GP21", "BUSY"), ("GP22", "DIO1"), ("GP14", "TXEN"), ("GP15", "RXEN")):
        s.wire(u1[a], u2[b])
    s.text(660, 332, "SPI0", "s", "middle")
    x, yy = u2["VCC"]; s.wire((x, yy), (950, yy)); s.label(950, yy, "+3V3", "R", "pwr")
    # the regulator for radio module and measurement
    u10 = s.ic(1030, 420, 72, 60, [(1066, 446, "middle"), ("U10", "b"), ("LD1117S33", "v")], [("L", 440, "", ""), ("R", 440, " ", ""), ("B", 1066, "  ", "")])
    s.label(*u10[""], "+5V", "L", "pwr"); s.label(*u10[" "], "+3V3", "R", "pwr"); s.gnd(*u10["  "])
    for i, line in enumerate(t["reg"]):
        s.text(1065, 395 - (len(t["reg"]) - 1 - i) * 15, line, "q", "middle")
    s.gnd(*u2["GND"])
    s.wire(u2["ANT"], (1010, 340), rf=True); s.label(1010, 340, "RF_DRV", "R", "rf")
    for name, net in (("GP10 SCK", "DAC_SCK"), ("GP11 MOSI", "DAC_SDI"), ("GP13 CS", "DAC_CS"), ("GP12", "PA_INHIBIT")):
        x, yy = u1[name]; s.wire((x, yy), (640, yy)); s.label(640, yy, net, "R")
    s.text(615, 652, "SPI1", "s", "middle")
    # temperature
    s.label(1040, 600, "+3V3PI", "L", "pwr"); s.wire((1040, 600), (1080, 600))
    s.res_v(1080, 630, "R20", "10 kΩ"); s.dot(1080, 660)
    s.wire((1080, 660), (1120, 660)); s.label(1120, 660, "TEMP", "R")
    s.res_v(1080, 690, "TH1", "10 kΩ NTC"); s.add(f'<path class="c" d="M1066 708l28 -36h8"/>'); s.gnd(1080, 720)
    s.text(1080, 752, t["heat"], "s", "middle")

    # ================= Gate voltage ====================================
    s.panel(1210, 250, 540, 400, t["s_gate"])
    u6 = s.ic(1330, 300, 120, 110, [(1390, 322, "middle"), ("U6", "b")],
              [("L", 325, "SCK", "3"), ("L", 350, "SDI", "4"), ("L", 375, "CS", "2"), ("R", 325, "VDD", "1"), ("R", 375, "VOUT", "8"), ("B", 1390, "GND", "7")])
    s.text(1392, 354, "MCP4921", "v", "middle")
    for pin, net in (("SCK", "DAC_SCK"), ("SDI", "DAC_SDI"), ("CS", "DAC_CS")):
        s.label(*u6[pin], net, "L")
    s.gnd(*u6["GND"])
    x, yy = u6["VDD"]; s.wire((x, yy), (1500, yy)); s.label(1500, yy, "+3V3", "R", "pwr")
    s.text(1345, 290, t["dac"] + " · " + t["vref"], "s")
    u7 = s.ic(1560, 350, 130, 90, [(1612, 380, "middle"), ("U7", "b"), (t["opamp"], "v")],
              [("L", 375, "+", "3"), ("L", 415, "−", "2"), ("R", 395, "OUT", "1")])
    s.text(1625, 432, t["vplus"], "q", "middle")
    s.wire(u6["VOUT"], u7["+"])
    s.dot(1475, 375); s.wire((1475, 375), (1475, 420)); s.res_v(1475, 450, "R21", "100 kΩ", side="L"); s.gnd(1475, 480)
    s.wire(u7["OUT"], (1720, 490)); s.dot(1720, 470)
    s.res_h(1615, 470, "R5", c("5.6 kΩ")); s.wire((1720, 470), (1645, 470)); s.wire((1585, 470), (1500, 470), (1500, 415), u7["−"])
    s.dot(1500, 470); s.wire((1500, 470), (1500, 480)); s.res_v(1500, 510, "R6", "10 kΩ", side="R"); s.gnd(1500, 540)
    s.res_v(1720, 520, "R7", "470 Ω", side="L"); s.wire((1720, 550), (1720, 575), (1300, 575))
    s.label(1300, 575, "VGG", "L")
    s.dot(1400, 575); s.nmos(1400, 605, "Q1", "2N7002"); s.gnd(1400, 635 - 6)
    s.label(1370, 605, "PA_INHIBIT", "L")
    s.dot(1540, 575); s.cap_v(1540, 595, "C9", "100 nF"); s.gnd(1540, 615)
    s.dot(1630, 575); s.diode_v(1630, 595, "D6", c("5.6 V")); s.gnd(1630, 615)
    for i, line in enumerate(t["inhibit"]):
        s.text(1225, 532 + i * 14, line, "q")

    # ================= SWR ==============================================
    s.panel(1210, 670, 540, 180, t["s_swr"])
    for i, (side, ref, pad) in enumerate((("FWD", "U8", "R12–R14"), ("REV", "U9", "R16–R18"))):
        yy = 728 + i * 58
        s.label(1330, yy, "CPL_" + side, "L", "rf"); s.wire((1330, yy), (1360, yy), rf=True)
        s.add(f'<rect class="c f" x="1360" y="{yy-15}" width="74" height="30" rx="3"/>')
        s.text(1397, yy + 5, "−20 dB", "v", "middle"); s.text(1397, yy - 20, pad, "q", "middle")
        u = s.ic(1470, yy - 20, 150, 40, [(1545, yy + 5, "middle"), (ref + " AD8307", "r")], [("L", yy, "", ""), ("R", yy, " ", "")])
        s.wire((1434, yy), u[""]); s.label(*u[" "], side, "R")
    s.text(1225, 838, t["det"], "q")

    # ================= RF path =========================================
    s.panel(30, 870, 1720, 230, t["s_rf"])
    y = 980
    s.label(140, y, "RF_DRV", "L", "rf")
    s.wire((140, y), (260, y), rf=True)
    s.dashed(170, 915, 240, 165, t["pad"])
    s.res_h(290, y, "R10", "18 Ω", rf=True)
    for x, ref, side in ((230, "R9", "L"), (350, "R11", "R")):
        s.dot(x, y, rf=True); s.res_v(x, y + 40, ref, "300 Ω", side=side); s.wire((x, y), (x, y + 10)); s.gnd(x, y + 70)
    s.wire((320, y), (440, y), rf=True)
    s.text(95, y + 30, t["level1"], "o", "middle"); s.text(418, y - 12, t["level2"], "o", "middle")
    u3 = s.ic(470, 940, 210, 100, [(575, 990, "middle"), ("U3  RA60H4047M1", "b"), (t["pa"], "v")],
              [("L", y, t["pin"], "1"), ("R", y, t["pout"], "4"), ("T", 520, "VGG", "2"), ("T", 630, "VDD", "3"), ("B", 575, "GND", "5")])
    s.gnd(*u3["GND"]); s.text(595, 1084, t["flange"], "s")
    x, yy = u3["VGG"]; s.wire((x, yy), (x, 895), (505, 895)); s.label(505, 895, "VGG", "L")
    x, yy = u3["VDD"]; s.wire((x, yy), (x, 895), (645, 895)); s.label(645, 895, "+12V5", "R", "pwr")
    s.text(722, y - 12, t["level3"], "o", "middle")
    s.dashed(760, 915, 420, 165, t["lpf"])
    s.wire(u3[t["pout"]], (820, y), rf=True)
    for i, (ref, val) in enumerate((("L3", "22 nH"), ("L4", "24 nH"), ("L5", "22 nH"))):
        s.ind_h(850 + i * 100, y, ref, val); s.wire((880 + i * 100, y), (920 + i * 100, y) if i < 2 else (1200, y), rf=True)
    for i, (ref, val) in enumerate((("C13", "6.8 pF"), ("C14", "12 pF"), ("C15", "12 pF"), ("C16", "6.8 pF"))):
        x = 800 + i * 100
        s.dot(x, y, rf=True); s.wire((x, y), (x, y + 16)); s.cap_v(x, y + 36, ref, c(val)); s.gnd(x, y + 56)
    u4 = s.ic(1230, 940, 150, 100, [(1305, 990, "middle"), ("U4", "b"), (t["coupler"], "v")],
              [("L", y, "IN", ""), ("R", y, "OUT", ""), ("T", 1265, "FWD", ""), ("T", 1345, "REV", ""), ("B", 1305, "GND", "")])
    s.text(1322, 1056, t["cplcap"], "v")
    s.gnd(*u4["GND"])
    x, yy = u4["FWD"]; s.wire((x, yy), (x, 895), rf=True); s.label(x, 895, "CPL_FWD", "L", "rf")
    x, yy = u4["REV"]; s.wire((x, yy), (x, 895), rf=True); s.label(x, 895, "CPL_REV", "R", "rf")
    s.wire(u4["OUT"], (1438, y), rf=True)
    s.add(f'<circle class="c f" cx="1450" cy="{y}" r="12"/><circle cx="1450" cy="{y}" r="3.6" fill="{ORANGE}"/>')
    s.text(1450, y - 34, "J2", "r", "middle"); s.text(1450, y - 19, t["nsock"], "v", "middle")
    s.wire((1450, y + 12), (1450, y + 40)); s.gnd(1450, y + 40)
    s.dashed(1490, 900, 250, 185, t["ext"])
    s.wire((1462, y), (1690, y), (1690, y - 20), rf=True); s.text(1576, y + 24, t["coax"], "q", "middle")
    s.add(f'<path class="c" stroke-width="2.2" d="M1690 {y-20}v-34M1690 {y-34}l-16 -22M1690 {y-34}l16 -22"/>')
    s.text(1730, y + 44, "ANT1", "r", "end"); s.text(1730, y + 59, t["ant"], "v", "end")

    # ================= Notes and title block ==========================
    s.text(42, 1128, t["notes_h"], "h")
    # Without the Barlow font (an SVG shown as an image gets none) a letter is about 6 px wide: the lines are broken
    # so that they end before the title block in any font.
    import textwrap
    rows = [row for line in t["notes"] for part in line.split("   ") for row in textwrap.wrap(part, 195, subsequent_indent="     ")]
    for i, line in enumerate(rows):
        s.add(f'<text x="42" y="{1145 + i*14}" class="v" xml:space="preserve">{escape(line)}</text>')
    bx, by, bw, bh = 1330, 1120, 420, 120
    s.add(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" fill="#fff" stroke="{INK}" stroke-width="1.6"/>')
    s.add(f'<path d="M{bx} {by+62}h{bw}M{bx} {by+91}h{bw}M{bx+250} {by+62}v58" stroke="{INK}" stroke-width="1.2" fill="none"/>')
    s.text(bx + 14, by + 32, t["title"], "t1"); s.text(bx + 14, by + 52, t["sub"], "q")
    s.text(bx + 14, by + 81, t["rev"], "t2"); s.text(bx + 264, by + 81, t["sheet"], "t2")
    s.text(bx + 14, by + 110, "DJ0SH · hambird.de", "t2"); s.text(bx + 264, by + 110, c("434.900 MHz · SF9"), "t2")
    s.add("</svg>")
    return "\n".join(s.o) + "\n"


if __name__ == "__main__":
    outdir = sys.argv[1] if len(sys.argv) > 1 else "."
    for lang, t in T.items():
        path = f"{outdir}/{t['file']}"
        with open(path, "w", encoding="utf-8") as f:
            f.write(build(t))
        print(path)
