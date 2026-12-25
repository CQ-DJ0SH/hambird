#!/usr/bin/env python3
"""Generates the schematic of the HamBird transmitter as SVG (German and English).

Usage:  python3 schematic_transmitter.py   ->  hambird-sender-schaltplan.svg, hambird-transmitter-schematic.svg
"""
import sys
from html import escape

W, H = 1780, 1270
INK, BLUE, BLUE_SOFT, ORANGE, ORANGE_SOFT = "#1e2227", "#16396f", "#d6dfee", "#b3620a", "#fbe6cf"
PANEL, RULE, MUTED = "#f5f6f2", "#c4c8c2", "#6b747d"

T = {
    "de": dict(
        file="hambird-sender-schaltplan.svg",
        title="HamBird-Sender", sub="Schaltplan · CSS-Paging-Sender 434,900 MHz",
        rev="Version 1.0 · Stand 12/2026", sheet="Blatt 1/1", site="hambird.de",
        s_pwr="Stromversorgung", s_ctl="Steuerung: Relais-Audio, Raspberry Pi, CSS-Exciter",
        s_bias="PA-Versorgung und Bias (Sequencer)", s_cool="Lüfter und Temperatur",
        s_rf="HF-Pfad 434,900 MHz", pad="3-dB-Dämpfungsglied", lpf="Tiefpass, fg ≈ 500 MHz",
        ext="extern am Standort", cav1="Cavity-", cav2="Bandpass", cav3="70 cm", ant="Rundstrahler",
        rx1="RX", rx2="Relais-", rx3="Empfänger", af="NF", usb1="USB-", usb2="Audio", buck="DC/DC-Wandler",
        pi2="Zero 2 W", pi3="VOSK · Protokoll", pi4="Beacon-Takt", pi5="Web-Dashboard", pi6="Zeit: NTP (WLAN)",
        mod="SX1268-Modul", mod2="mit TCXO, +22 dBm", mod3="z. B. E22-400M22S",
        fan="Lüfter 12 V", heat="am Kühlkörper", pa="PA-Modul 378–470 MHz", flange="Flansch",
        pin="Pin", pout="Pout", pwr_in="12,5 V / ≥ 15 A", coax="Koax 50 Ω", nsock="N-Buchse",
        level1="+22 dBm max.", level2="≈ +18,5 dBm", level3="≈ 60 W (+48 dBm)",
        notes_h="Hinweise",
        notes=[
            "1. Entwurf zur Diskussion. Bauteilwerte sind Richtwerte, der HF-Teil ist noch nicht aufgebaut und gemessen.",
            "2. Pegelplan: SX1268 max. +22 dBm − 3 dB (R1–R3) − ≈ 0,5 dB (Tiefpass) ≈ +18,5 dBm (71 mW) am PA-Eingang.",
            "    Grenzwert RA60H3847M1: 100 mW. Nennleistung schon bei ≈ 50 mW: Sendepegel per Software auf ≈ +20 dBm stellen.",
            "3. Sequenz: PA_EN ein (VGG) → ≥ 10 ms → SX1268 sendet → Frame-Ende → PA_EN aus. R4 hält die PA beim Booten gesperrt.",
            "4. RV1 stellt VGG ein (Nennwert 5 V, absolut max. 6 V). U4 begrenzt auf 5 V. VDD liegt dauernd an, ohne VGG fließt kein Ruhestrom.",
            "5. U3 mit Wärmeleitpaste auf Kühlkörper: bei 60 W HF rund 150 W Aufnahme. M1 läuft temperaturgeführt über U8.",
            "6. Cavity-Bandpass vor der Antenne ist Pflicht (Oberwellen). HF-Leiterbahnen 50 Ω, C1–C3 NP0/C0G, L1–L2 mit hoher Güte.",
        ],
    ),
    "en": dict(
        file="hambird-transmitter-schematic.svg",
        title="HamBird transmitter", sub="Schematic · CSS paging transmitter 434.900 MHz",
        rev="Version 1.0 · as of 12/2026", sheet="Sheet 1/1", site="hambird.de",
        s_pwr="Power supply", s_ctl="Control: repeater audio, Raspberry Pi, CSS exciter",
        s_bias="PA supply and bias (sequencer)", s_cool="Fan and temperature",
        s_rf="RF path 434.900 MHz", pad="3 dB attenuator", lpf="Low-pass, fc ≈ 500 MHz",
        ext="external, on site", cav1="Cavity", cav2="band-pass", cav3="70 cm", ant="Omni antenna",
        rx1="RX", rx2="repeater", rx3="receiver", af="AF", usb1="USB", usb2="audio", buck="DC/DC converter",
        pi2="Zero 2 W", pi3="VOSK · protocol", pi4="Beacon timing", pi5="Web dashboard", pi6="Time: NTP (Wi-Fi)",
        mod="SX1268 module", mod2="with TCXO, +22 dBm", mod3="e.g. E22-400M22S",
        fan="Fan 12 V", heat="on heat sink", pa="PA module 378–470 MHz", flange="flange",
        pin="Pin", pout="Pout", pwr_in="12.5 V / ≥ 15 A", coax="Coax 50 Ω", nsock="N socket",
        level1="+22 dBm max.", level2="≈ +18.5 dBm", level3="≈ 60 W (+48 dBm)",
        notes_h="Notes",
        notes=[
            "1. Draft for discussion. Component values are starting points; the RF section has not been built and measured yet.",
            "2. Level plan: SX1268 max. +22 dBm − 3 dB (R1–R3) − ≈ 0.5 dB (low-pass) ≈ +18.5 dBm (71 mW) at the PA input.",
            "    RA60H3847M1 limit: 100 mW. Rated output needs only ≈ 50 mW: set the TX level to ≈ +20 dBm in software.",
            "3. Sequence: PA_EN on (VGG) → ≥ 10 ms → SX1268 transmits → end of frame → PA_EN off. R4 keeps the PA off during boot.",
            "4. RV1 sets VGG (nominal 5 V, absolute max. 6 V). U4 limits it to 5 V. VDD is always present; without VGG no idle current flows.",
            "5. Mount U3 on a heat sink with thermal compound: 60 W RF means about 150 W DC input. M1 is temperature-controlled via U8.",
            "6. The cavity band-pass before the antenna is mandatory (harmonics). 50 Ω RF traces, C1–C3 NP0/C0G, high-Q L1–L2.",
        ],
    ),
}


class Svg:
    def __init__(self):
        self.o = []

    def add(self, s):
        self.o.append(s)

    # --- Basic elements -------------------------------------------------
    def wire(self, *pts, rf=False, dash=False):
        d = " ".join(f"{x},{y}" for x, y in pts)
        cls = "rf" if rf else "w"
        extra = ' stroke-dasharray="6 5"' if dash else ""
        self.add(f'<polyline class="{cls}" points="{d}"{extra}/>')

    def dot(self, x, y, rf=False):
        self.add(f'<circle cx="{x}" cy="{y}" r="3.6" fill="{ORANGE if rf else INK}"/>')

    def text(self, x, y, s, cls="v", anchor="start"):
        self.add(f'<text x="{x}" y="{y}" class="{cls}" text-anchor="{anchor}">{escape(s)}</text>')

    def refval(self, x, y, ref, val, anchor="start"):
        self.text(x, y, ref, "r", anchor)
        if val:
            self.text(x, y + 15, val, "v", anchor)

    def gnd(self, x, y):
        self.add(f'<path class="c" d="M{x} {y}v6M{x-11} {y+6}h22M{x-7} {y+10}h14M{x-3} {y+14}h6"/>')

    def panel(self, x, y, w, h, title):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{PANEL}" stroke="{RULE}"/>')
        self.text(x + 12, y + 22, title, "h")

    def dashed(self, x, y, w, h, title, anchor_x=None):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="none" stroke="{MUTED}" stroke-dasharray="7 5"/>')
        self.text(x + 8 if anchor_x is None else anchor_x, y + 16, title, "s")

    def label(self, x, y, name, d="R", kind="sig"):
        """Net label; connection point (x, y), flag points in direction d."""
        w = 9 * len(name) + 22
        fill = {"sig": "#fff", "pwr": BLUE_SOFT, "rf": ORANGE_SOFT}[kind]
        stroke = ORANGE if kind == "rf" else BLUE
        if d == "R":
            pts = [(x, y), (x + 9, y - 10), (x + w, y - 10), (x + w, y + 10), (x + 9, y + 10)]
            tx = x + w / 2 + 4
        else:
            pts = [(x, y), (x - 9, y - 10), (x - w, y - 10), (x - w, y + 10), (x - 9, y + 10)]
            tx = x - w / 2 - 4
        p = " ".join(f"{a},{b}" for a, b in pts)
        self.add(f'<polygon points="{p}" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')
        self.text(tx, y + 4.5, name, "n", "middle")

    # --- Components - --------------------------------------------------------
    def res_h(self, x, y, ref, val, rf=False):
        """Terminals (x-30, y) and (x+30, y)."""
        self.wire((x - 30, y), (x - 20, y), rf=rf); self.wire((x + 20, y), (x + 30, y), rf=rf)
        self.add(f'<rect class="c f" x="{x-20}" y="{y-7}" width="40" height="14"/>')
        self.text(x, y - 13, ref, "r", "middle"); self.text(x, y + 23, val, "v", "middle")

    def res_v(self, x, y, ref, val, side="R"):
        """Terminals (x, y-30) and (x, y+30)."""
        self.wire((x, y - 30), (x, y - 20)); self.wire((x, y + 20), (x, y + 30))
        self.add(f'<rect class="c f" x="{x-7}" y="{y-20}" width="14" height="40"/>')
        if side == "R":
            self.refval(x + 13, y - 3, ref, val)
        else:
            self.refval(x - 13, y - 3, ref, val, "end")

    def pot_v(self, x, y, ref, val):
        """Trimmer; ends (x, y±30), wiper (x+30, y)."""
        self.wire((x, y - 30), (x, y - 20)); self.wire((x, y + 20), (x, y + 30))
        self.add(f'<rect class="c f" x="{x-7}" y="{y-20}" width="14" height="40"/>')
        self.wire((x + 30, y), (x + 10, y))
        self.add(f'<path d="M{x+8} {y}l9 -5v10z" fill="{INK}"/>')
        self.refval(x - 13, y - 3, ref, val, "end")

    def cap_v(self, x, y, ref, val, pol=False, side="R"):
        """Terminals (x, y-20) and (x, y+20)."""
        self.wire((x, y - 20), (x, y - 4)); self.wire((x, y + 4), (x, y + 20))
        self.add(f'<path class="c" stroke-width="2.6" d="M{x-12} {y-4}h24M{x-12} {y+4}h24"/>')
        if pol:
            self.text(x - 20, y - 8, "+", "v", "middle")
        if side == "R":
            self.refval(x + 16, y - 2, ref, val)
        else:
            self.refval(x - 16, y - 2, ref, val, "end")

    def ind_h(self, x, y, ref, val, rf=True):
        """Terminals (x-30, y) and (x+30, y)."""
        self.wire((x - 30, y), (x - 24, y), rf=rf); self.wire((x + 24, y), (x + 30, y), rf=rf)
        d = f"M{x-24} {y}" + "".join("a6 7 0 0 1 12 0" for _ in range(4))
        self.add(f'<path class="c" d="{d}"/>')
        self.text(x, y - 15, ref, "r", "middle"); self.text(x, y + 20, val, "v", "middle")

    def coil_v(self, x, y1, y2, bulge):
        n = 3
        r = (y2 - y1) / (2 * n)
        sweep = 1 if bulge > 0 else 0
        d = f"M{x} {y1}" + "".join(f"a{r*0.8} {r} 0 0 {sweep} 0 {2*r}" for _ in range(n))
        self.add(f'<path class="c" d="{d}"/>')

    def fuse_h(self, x, y, ref, val):
        self.wire((x - 30, y), (x + 30, y))
        self.add(f'<rect class="c" fill="none" x="{x-20}" y="{y-7}" width="40" height="14"/>')
        self.text(x, y - 13, ref, "r", "middle"); self.text(x, y + 23, val, "v", "middle")

    def diode_v(self, x, y, ref, val, side="R"):
        """Cathode at the top (x, y-20), anode at the bottom (x, y+20)."""
        self.wire((x, y - 20), (x, y - 8)); self.wire((x, y + 8), (x, y + 20))
        self.add(f'<path class="c f" d="M{x-9} {y+8}h18l-9 -16z"/>')
        self.add(f'<path class="c" stroke-width="2.4" d="M{x-9} {y-8}h18"/>')
        if side == "R":
            self.refval(x + 15, y - 2, ref, val)
        else:
            self.refval(x - 15, y - 2, ref, val, "end")

    def nmos(self, x, y, ref, val):
        """Drain (x, y-30), Source (x, y+30), Gate (x-30, y)."""
        self.add(f'<circle class="c f" cx="{x-6}" cy="{y}" r="21"/>')
        self.wire((x - 30, y), (x - 17, y))
        self.add(f'<path class="c" d="M{x-17} {y-11}v22M{x-11} {y-14}v28M{x-11} {y-9}h11v-21M{x-11} {y+9}h11v21"/>')
        self.add(f'<path d="M{x-10} {y+9}l8 -4v8z" fill="{BLUE}"/>')
        self.refval(x + 22, y - 3, ref, val)

    def ic(self, x, y, w, h, lines, pins):
        """Box with pins. pins: (side, position, name, number). Returns the connection coordinates."""
        self.add(f'<rect class="c ic" x="{x}" y="{y}" width="{w}" height="{h}" rx="3"/>')
        out = {}
        L = 30
        for side, pos, name, num in pins:
            if side == "L":
                self.wire((x - L, pos), (x, pos)); out[name] = (x - L, pos)
                self.text(x + 7, pos + 4.5, name, "p"); self.text(x - 5, pos - 5, num, "q", "end")
            elif side == "R":
                self.wire((x + w, pos), (x + w + L, pos)); out[name] = (x + w + L, pos)
                self.text(x + w - 7, pos + 4.5, name, "p", "end"); self.text(x + w + 5, pos - 5, num, "q")
            elif side == "T":
                self.wire((pos, y - L), (pos, y)); out[name] = (pos, y - L)
                self.text(pos, y + 16, name, "p", "middle"); self.text(pos + 5, y - 6, num, "q")
            else:
                self.wire((pos, y + h), (pos, y + h + L)); out[name] = (pos, y + h + L)
                self.text(pos, y + h - 8, name, "p", "middle"); self.text(pos + 5, y + h + 14, num, "q")
        cx, cy, anchor = lines[0]
        for i, (s, cls) in enumerate(lines[1:]):
            self.text(cx, cy + i * 17, s, cls, anchor)
        return out


def build(t):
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
    s.panel(30, 30, 1720, 220, t["s_pwr"])
    y = 120
    s.add(f'<rect class="c ic" x="60" y="{y-25}" width="60" height="90" rx="3"/>')
    s.text(90, y - 33, "J1", "r", "middle"); s.text(60, y + 88, t["pwr_in"], "v")
    s.text(72, y + 5, "+", "b"); s.text(72, y + 45, "−", "b")
    s.wire((120, y), (160, y)); s.fuse_h(190, y, "F1", "20 A")
    s.wire((220, y), (500, y))
    s.wire((120, y + 40), (160, y + 40), (160, y + 62)); s.gnd(160, y + 62)
    for x, ref, val, pol in ((370, "C4", "1000 µF / 25 V", True),):
        s.dot(x, y); s.cap_v(x, y + 30, ref, val, pol); s.wire((x, y), (x, y + 10)); s.gnd(x, y + 50)
    s.dot(270, y); s.wire((270, y), (270, y + 10)); s.diode_v(270, y + 30, "D1", "SMBJ15A"); s.gnd(270, y + 50)
    s.label(500, y, "+12V5", "R", "pwr")

    s.label(680, y, "+12V5", "L", "pwr"); s.wire((680, y), (710, y))
    u5 = s.ic(740, y - 25, 150, 95, [(815, y + 22, "middle"), ("U5", "b"), (t["buck"], "v"), ("12 V → 5 V / 3 A", "v")],
              [("L", y, "IN", ""), ("R", y, "OUT", ""), ("B", 815, "", "")])
    s.gnd(*u5[""])
    s.wire(u5["OUT"], (1010, y)); s.dot(960, y); s.wire((960, y), (960, y + 10))
    s.cap_v(960, y + 30, "C6", "220 µF", True); s.gnd(960, y + 50)
    s.label(1010, y, "+5V", "R", "pwr")

    s.label(1180, y, "+5V", "L", "pwr"); s.wire((1180, y), (1250, y))
    s.dot(1215, y); s.wire((1215, y), (1215, y + 10)); s.cap_v(1215, y + 30, "C7", "1 µF", side="L"); s.gnd(1215, y + 50)
    u6 = s.ic(1280, y - 25, 130, 95, [(1345, y + 22, "middle"), ("U6", "b"), ("AP2112K-3.3", "v"), ("LDO 3,3 V" if t is T["de"] else "LDO 3.3 V", "v")],
              [("L", y, "IN", ""), ("R", y, "OUT", ""), ("B", 1345, "", "")])
    s.gnd(*u6[""])
    s.wire(u6["OUT"], (1620, y))
    for x, ref, val in ((1480, "C8", "10 µF"), (1560, "C9", "100 nF")):
        s.dot(x, y); s.wire((x, y), (x, y + 10)); s.cap_v(x, y + 30, ref, val); s.gnd(x, y + 50)
    s.label(1620, y, "+3V3", "R", "pwr")

    # ================= Control =========================================
    s.panel(30, 270, 1160, 580, t["s_ctl"])
    # Repeater receiver (external)
    s.dashed(50, 380, 110, 150, "")
    s.text(105, 420, t["rx1"], "b", "middle"); s.text(105, 440, t["rx2"], "v", "middle"); s.text(105, 456, t["rx3"], "v", "middle")
    s.text(152, 414, t["af"], "p", "end"); s.text(152, 514, "GND", "p", "end")
    s.wire((160, 410), (220, 410)); s.wire((160, 510), (330, 510), (330, 490))
    s.pot_v(220, 460, "RV2", "10 kΩ"); s.wire((220, 410), (220, 430)); s.wire((220, 490), (220, 510)); s.dot(220, 510)
    s.wire((250, 460), (280, 460), (280, 430), (330, 430))
    s.coil_v(330, 430, 490, +1); s.coil_v(366, 430, 490, -1)
    s.add(f'<path class="c" d="M345 432v56M351 432v56"/>')
    s.text(348, 420, "T1", "r", "middle"); s.text(348, 532, "600 Ω 1:1", "v", "middle")
    u7 = s.ic(420, 400, 90, 120, [(465, 390, "middle"), ("U7 " + t["usb1"] + (t["usb2"] if t["usb1"].endswith("-") else " " + t["usb2"]), "r")],
              [("L", 430, "IN", ""), ("L", 490, "GND", ""), ("R", 460, "USB", "")])
    s.wire((366, 430), u7["IN"]); s.wire((366, 490), u7["GND"])

    pins = [("L", 460, "USB", ""), ("R", 350, "5V", "2"), ("R", 380, "GND", "6"),
            ("R", 440, "GPIO10 MOSI", "19"), ("R", 470, "GPIO9 MISO", "21"), ("R", 500, "GPIO11 SCLK", "23"),
            ("R", 530, "GPIO8 CE0", "24"), ("R", 560, "GPIO24", "18"), ("R", 590, "GPIO25", "22"),
            ("R", 620, "GPIO22", "15"), ("R", 690, "GPIO23", "16"), ("R", 730, "GPIO18", "12"), ("R", 770, "GPIO4", "7")]
    u1 = s.ic(570, 320, 200, 480, [(590, 560, "start"), ("U1", "b"), ("Raspberry Pi", "r"), (t["pi2"], "v"), ("", "v"),
                                   (t["pi3"], "v"), (t["pi4"], "v"), (t["pi5"], "v"), (t["pi6"], "v")], pins)
    s.wire(u7["USB"], u1["USB"])
    s.wire(u1["5V"], (840, 350)); s.label(840, 350, "+5V", "R", "pwr")
    s.wire(u1["GND"], (820, 380), (820, 392)); s.gnd(820, 392)
    for name, net in (("GPIO23", "PA_EN"), ("GPIO18", "FAN_PWM"), ("GPIO4", "1WIRE")):
        x, yy = u1[name]; s.wire((x, yy), (840, yy)); s.label(840, yy, net, "R")

    mpins = [("L", 440, "MOSI", ""), ("L", 470, "MISO", ""), ("L", 500, "SCK", ""), ("L", 530, "NSS", ""),
             ("L", 560, "BUSY", ""), ("L", 590, "DIO1", ""), ("L", 620, "NRST", ""),
             ("T", 1020, "VCC", ""), ("B", 960, "GND", ""),
             ("R", 440, "ANT", ""), ("R", 530, "DIO2", ""), ("R", 560, "TXEN", ""), ("R", 600, "RXEN", "")]
    u2 = s.ic(900, 330, 150, 320, [(910, 358, "start"), ("U2", "b"), (t["mod"], "r"), (t["mod2"], "v"), (t["mod3"], "v")], mpins)
    for a, b in (("GPIO10 MOSI", "MOSI"), ("GPIO9 MISO", "MISO"), ("GPIO11 SCLK", "SCK"), ("GPIO8 CE0", "NSS"),
                 ("GPIO24", "BUSY"), ("GPIO25", "DIO1"), ("GPIO22", "NRST")):
        s.wire(u1[a], u2[b])
    s.text(835, 432, "SPI0", "s", "middle")
    x, yy = u2["VCC"]; s.wire((x, yy), (1060, yy)); s.label(1060, yy, "+3V3", "R", "pwr")
    s.gnd(*u2["GND"])
    s.wire(u2["DIO2"], (1100, 530), (1100, 560), u2["TXEN"])
    s.wire(u2["RXEN"], (1100, 600), (1100, 615)); s.gnd(1100, 615)
    s.wire(u2["ANT"], (1095, 440), rf=True); s.label(1095, 440, "RF_DRV", "R", "rf")

    # ================= PA supply and bias =============================
    s.panel(1210, 270, 540, 350, t["s_bias"])
    s.label(1320, 340, "+12V5", "L", "pwr"); s.wire((1320, 340), (1400, 340))
    s.dot(1360, 340); s.wire((1360, 340), (1360, 350)); s.cap_v(1360, 370, "C14", "1 µF", side="L"); s.gnd(1360, 390)
    u4 = s.ic(1430, 315, 120, 150, [(1490, 375, "middle"), ("U4", "b"), ("MIC5205-5.0", "v")],
              [("L", 340, "IN", ""), ("L", 440, "EN", ""), ("R", 340, "OUT", ""), ("B", 1490, "GND", "")])
    s.gnd(*u4["GND"])
    s.label(1320, 440, "PA_EN", "L"); s.wire((1320, 440), u4["EN"])
    s.dot(1370, 440); s.res_v(1370, 470, "R4", "100 kΩ", side="L"); s.gnd(1370, 500)
    s.wire(u4["OUT"], (1650, 340), (1650, 360))
    s.dot(1610, 340); s.wire((1610, 340), (1610, 350)); s.cap_v(1610, 370, "C15", "2,2 µF" if t is T["de"] else "2.2 µF", side="L"); s.gnd(1610, 390)
    s.pot_v(1650, 390, "", ""); s.text(1663, 368, "RV1 1 kΩ", "r")
    s.wire((1650, 420), (1650, 430)); s.gnd(1650, 430)
    s.wire((1680, 390), (1700, 390), (1700, 470), (1690, 470))
    s.dot(1700, 470); s.wire((1700, 470), (1700, 480)); s.cap_v(1700, 500, "C16", "100 nF", side="L"); s.gnd(1700, 520)
    s.label(1690, 470, "VGG", "L")

    s.label(1320, 560, "+12V5", "L", "pwr"); s.wire((1320, 560), (1630, 560))
    for x, ref, val, pol in ((1400, "C17", "470 µF", True), (1480, "C18", "100 nF", False), (1560, "C19", "1 nF", False)):
        s.dot(x, 560); s.wire((x, 560), (x, 566)); s.cap_v(x, 586, ref, val, pol); s.gnd(x, 606 - 8)
    s.label(1630, 560, "VDD_PA", "R", "pwr")

    # ================= Fan and temperature ============================
    s.panel(1210, 640, 540, 210, t["s_cool"])
    s.label(1320, 690, "+12V5", "L", "pwr"); s.wire((1320, 690), (1420, 690))
    s.dot(1370, 690)
    s.wire((1370, 690), (1370, 700)); s.add(f'<circle class="c f" cx="1370" cy="722" r="22"/>'); s.text(1370, 727, "M", "r", "middle")
    s.text(1345, 716, "M1", "r", "end"); s.text(1345, 731, t["fan"], "v", "end")
    s.wire((1370, 744), (1370, 760)); s.dot(1370, 752)
    s.wire((1420, 690), (1420, 702)); s.diode_v(1420, 722, "D2", "1N4148"); s.wire((1420, 742), (1420, 752), (1370, 752))
    s.nmos(1370, 790, "Q1", "IRLML6344")
    s.wire((1370, 820), (1370, 822)); s.gnd(1370, 822)
    s.label(1250 + 9 * 7 + 22, 790, "FAN_PWM", "L"); s.wire((1335, 790), (1340, 790))

    s.label(1560, 690, "+3V3", "L", "pwr"); s.wire((1560, 690), (1630, 690))
    s.dot(1595, 690); s.res_v(1595, 730, "R8", "4,7 kΩ" if t is T["de"] else "4.7 kΩ", side="L"); s.wire((1595, 690), (1595, 700))
    u8 = s.ic(1660, 670, 70, 120, [(1695, 722, "middle"), ("U8", "b")],
              [("L", 690, "VDD", ""), ("L", 770, "DQ", ""), ("B", 1695, "", "")])
    s.text(1695, 742, "DS18", "v", "middle"); s.text(1695, 756, "B20", "v", "middle")
    s.wire((1595, 760), (1595, 770)); s.dot(1595, 770)
    s.label(1560, 770, "1WIRE", "L"); s.wire((1560, 770), u8["DQ"])
    s.gnd(*u8[""])
    s.text(1652, 818, t["heat"], "s", "end")

    # ================= RF path =========================================
    s.panel(30, 870, 1720, 230, t["s_rf"])
    y = 980
    s.label(140, y, "RF_DRV", "L", "rf")
    s.wire((140, y), (230, y), rf=True)
    s.dashed(170, 915, 240, 165, t["pad"])
    s.res_h(290, y, "R2", "18 Ω", rf=True); s.wire((230, y), (260, y), rf=True)
    for x, ref, side in ((230, "R1", "L"), (350, "R3", "R")):
        s.dot(x, y, rf=True); s.res_v(x, y + 40, ref, "300 Ω", side=side); s.wire((x, y), (x, y + 10)); s.gnd(x, y + 70)
    s.wire((320, y), (530, y), rf=True)
    s.dashed(440, 915, 360, 165, t["lpf"])
    s.ind_h(560, y, "L1", "22 nH"); s.wire((590, y), (650, y), rf=True)
    s.ind_h(680, y, "L2", "22 nH"); s.wire((710, y), (870, y), rf=True)
    for x, ref, val, side in ((500, "C1", "6,8 pF", "L"), (620, "C2", "12 pF", "R"), (740, "C3", "6,8 pF", "R")):
        if t is T["en"]:
            val = val.replace(",", ".")
        s.dot(x, y, rf=True); s.wire((x, y), (x, y + 16)); s.cap_v(x, y + 36, ref, val, side=side); s.gnd(x, y + 56)
    s.text(95, y + 30, t["level1"], "o", "middle")
    s.text(806, y - 10, t["level2"], "o")

    u3 = s.ic(900, 940, 220, 100, [(1010, 990, "middle"), ("U3  RA60H3847M1", "b"), (t["pa"], "v")],
              [("L", y, t["pin"], "1"), ("R", y, t["pout"], "4"), ("T", 960, "VGG", "2"), ("T", 1060, "VDD", "3"), ("B", 1010, "GND", "5")])
    s.gnd(*u3["GND"]); s.text(1030, 1084, t["flange"], "s")
    x, yy = u3["VGG"]; s.wire((x, yy), (x, 895), (945, 895)); s.label(945, 895, "VGG", "L")
    x, yy = u3["VDD"]; s.wire((x, yy), (x, 895), (1075, 895)); s.label(1075, 895, "VDD_PA", "R", "pwr")
    s.wire(u3[t["pout"]], (1248, y), rf=True)
    s.text(1190, y + 22, t["level3"], "o", "middle")
    # N socket
    s.add(f'<circle class="c f" cx="1260" cy="{y}" r="12"/><circle cx="1260" cy="{y}" r="3.6" fill="{ORANGE}"/>')
    s.text(1260, y - 34, "J2", "r", "middle"); s.text(1260, y - 19, t["nsock"], "v", "middle")
    s.wire((1260, y + 12), (1260, y + 40)); s.gnd(1260, y + 40)
    # external
    s.dashed(1310, 900, 420, 185, t["ext"])
    s.wire((1272, y), (1380, y), rf=True); s.text(1345, y + 20, t["coax"], "s", "middle")
    s.add(f'<rect class="c ic" x="1380" y="{y-40}" width="120" height="80" rx="3"/>')
    s.text(1440, y - 12, "FL1", "b", "middle"); s.text(1440, y + 5, t["cav1"] + (t["cav2"] if t is T["de"] else " " + t["cav2"]), "v", "middle")
    s.text(1440, y + 21, t["cav3"], "v", "middle")
    s.wire((1500, y), (1620, y), (1620, y - 20), rf=True)
    s.add(f'<path class="c" stroke-width="2.2" d="M1620 {y-20}v-34M1620 {y-34}l-16 -22M1620 {y-34}l16 -22"/>')
    s.text(1645, y - 38, "ANT1", "r"); s.text(1645, y - 23, t["ant"], "v"); s.text(1645, y - 8, "+3 dBi", "v")

    # ================= Notes and title block ==========================
    s.text(42, 1128, t["notes_h"], "h")
    for i, line in enumerate(t["notes"]):
        s.add(f'<text x="42" y="{1148 + i*16}" class="v" xml:space="preserve">{escape(line)}</text>')
    bx, by, bw, bh = 1330, 1120, 420, 120
    s.add(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" fill="#fff" stroke="{INK}" stroke-width="1.6"/>')
    s.add(f'<path d="M{bx} {by+62}h{bw}M{bx} {by+91}h{bw}M{bx+250} {by+62}v58" stroke="{INK}" stroke-width="1.2" fill="none"/>')
    s.text(bx + 14, by + 32, t["title"], "t1"); s.text(bx + 14, by + 52, t["sub"], "t2")
    s.text(bx + 14, by + 81, t["rev"], "t2"); s.text(bx + 264, by + 81, t["sheet"], "t2")
    s.text(bx + 14, by + 110, "DJ0SH · " + t["site"], "t2"); s.text(bx + 264, by + 110, "434,900 MHz · SF9" if t is T["de"] else "434.900 MHz · SF9", "t2")
    s.add("</svg>")
    return "\n".join(s.o) + "\n"


if __name__ == "__main__":
    outdir = sys.argv[1] if len(sys.argv) > 1 else "."
    for lang, t in T.items():
        path = f"{outdir}/{t['file']}"
        with open(path, "w", encoding="utf-8") as f:
            f.write(build(t))
        print(path)
