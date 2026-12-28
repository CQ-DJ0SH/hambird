"""Block diagram of the transmitter unit with the Pico 2 W, in the look of the site's schematics.
Writes hambird-sendeeinheit-blockschaltbild.svg (German) and hambird-transmitter-unit-block-diagram.svg."""
import sys
from xml.sax.saxutils import escape

from schematic_transmitter import BLUE, BLUE_SOFT, INK, MUTED, ORANGE, ORANGE_SOFT, PANEL, RULE

W, H = 1560, 560
T = {
    "de": dict(
        file="hambird-sendeeinheit-blockschaltbild.svg", title="HamBird-Sendeeinheit: Blockschaltbild",
        server=("HamBird-Server", "Dashboard", "Raspberry Pi am Relais"), link="WLAN · WebSocket, versiegelt",
        call="Der Server ruft die Einheit an.", down="→ Einstellungen, Rufe, Gehört-Liste, Firmware", up="← Status, Leistung, SWR, Temperatur",
        pico=("Raspberry Pi Pico 2 W", "Minutentakt · Zeit per SNTP", "baut Beacon, Ruf, Broadcast", "Wächter: SWR, Temperatur,", "Sendezeit, Kontakt"),
        radio=("SX1268-Modul", "CSS 434,900 MHz", "+20 dBm"), pad=("−3 dB",), pa=("Endstufe", "RA60H4047M1", "50 W"),
        lpf=("Tiefpass", "7 Elemente"), coupler=("Richtkoppler", "auf der Platine"), ant="Cavity-Bandpass und Antenne",
        dac=("D/A-Wandler + Verstärker", "Gate-Spannung: Pegel und", "Tastung je Frame"), gate="VGG",
        meas=("Messung", "2 × AD8307: Vorlauf, Rücklauf", "NTC am Kühlkörper"), adc="A/D: Vorlauf, Rücklauf, Temperatur",
        leds=("4 LEDs", "Error · Sync · TX · Beacon"), spi="SPI", fwd="Vor-/Rücklauf", temp="Temperatur",
        supply="Versorgung", s1=("12,5 bis 13,8 V", "Netzteil, 15 A"), s2=("DC/DC-Wandler", "galvanisch getrennt, 5 V"), s3=("Linearregler", "3,3 V"),
        to1="→ Endstufe", to2="→ Pico 2 W, LEDs", to3="→ Funkmodul, D/A-Wandler, Detektoren",
        note="Entwurf, nicht aufgebaut. Der Pico hält den Takt selbst: fällt der Server aus, sendet er bis zur eingestellten Frist weiter und schaltet dann ab."),
    "en": dict(
        file="hambird-transmitter-unit-block-diagram.svg", title="HamBird transmitter unit: block diagram",
        server=("HamBird server", "Dashboard", "Raspberry Pi at the repeater"), link="Wi-Fi · WebSocket, sealed",
        call="The server calls the unit.", down="→ settings, calls, heard list, firmware", up="← status, power, SWR, temperature",
        pico=("Raspberry Pi Pico 2 W", "minute timing · time by SNTP", "builds beacon, call, broadcast", "guards: SWR, temperature,", "airtime, contact"),
        radio=("SX1268 module", "CSS 434.900 MHz", "+20 dBm"), pad=("−3 dB",), pa=("Power amplifier", "RA60H4047M1", "50 W"),
        lpf=("Low-pass", "7 elements"), coupler=("Coupler", "on the board"), ant="Cavity band-pass and antenna",
        dac=("D/A converter + amplifier", "gate voltage: level and", "keying per frame"), gate="VGG",
        meas=("Measurement", "2 × AD8307: forward, reflected", "NTC on the heat sink"), adc="A/D: forward, reflected, temperature",
        leds=("4 LEDs", "Error · Sync · TX · Beacon"), spi="SPI", fwd="forward / reflected", temp="temperature",
        supply="Supply", s1=("12.5 to 13.8 V", "power supply, 15 A"), s2=("DC/DC converter", "isolated, 5 V"), s3=("Linear regulator", "3.3 V"),
        to1="→ power amplifier", to2="→ Pico 2 W, LEDs", to3="→ radio module, D/A converter, detectors",
        note="Draft, not built. The Pico keeps the timing itself: if the server fails it goes on sending until the time set, then switches off."),
}


def build(t):
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{escape(t["title"])}">',
         f"""<style>
text{{font-family:"Barlow","Helvetica Neue",Helvetica,Arial,sans-serif;fill:{INK};font-size:15px}}
.b{{font-weight:700;font-size:16px}} .m{{fill:{MUTED};font-size:14px}} .h{{font-weight:700;font-size:17px;fill:{BLUE}}}
.w{{fill:none;stroke:{INK};stroke-width:1.8}} .rf{{fill:none;stroke:{ORANGE};stroke-width:3.2}} .l{{fill:none;stroke:{BLUE};stroke-width:2;stroke-dasharray:8 6}}
.o{{fill:{ORANGE};font-weight:600;font-size:14px}} .u{{fill:{BLUE};font-size:14px}}
</style>
<defs>
<marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{INK}"/></marker>
<marker id="r" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="{ORANGE}"/></marker>
<marker id="k" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{BLUE}"/></marker>
</defs>
<rect width="{W}" height="{H}" fill="#fff"/>"""]

    def box(x, y, w, h, lines, fill="#fff", stroke=INK):
        o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        top = y + h / 2 - (len(lines) - 1) * 9.5 + 5
        for i, line in enumerate(lines):
            o.append(f'<text x="{x + w / 2}" y="{top + i * 19}" text-anchor="middle" class="{"b" if i == 0 else "m"}">{escape(line)}</text>')

    def line(cls, *pts, marker=""):
        d = " ".join(f"{x},{y}" for x, y in pts)
        o.append(f'<polyline class="{cls}" points="{d}"{f" marker-end=\"url(#{marker})\"" if marker else ""}/>')

    def text(x, y, s, cls="m", anchor="middle"):
        o.append(f'<text x="{x}" y="{y}" class="{cls}" text-anchor="{anchor}">{escape(s)}</text>')

    y = 130                                                # the RF path's height
    box(30, 80, 190, 100, t["server"], BLUE_SOFT, BLUE)
    o.append(f'<polyline class="l" points="222,{y} 468,{y}" marker-start="url(#k)" marker-end="url(#k)"/>')
    text(345, y - 12, t["link"], "u")
    text(30, 206, t["call"], "u", "start")
    text(30, 226, t["down"], "u", "start")
    text(30, 246, t["up"], "u", "start")
    box(470, 60, 220, 140, t["pico"], BLUE_SOFT, BLUE)
    line("w", (690, y), (758, y), marker="a")
    text(724, y - 8, t["spi"])
    box(760, 90, 130, 80, t["radio"], ORANGE_SOFT, ORANGE)
    line("rf", (890, y), (928, y), marker="r")
    box(930, 105, 60, 50, t["pad"], ORANGE_SOFT, ORANGE)
    line("rf", (990, y), (1028, y), marker="r")
    box(1030, 85, 140, 90, t["pa"], ORANGE_SOFT, ORANGE)
    line("rf", (1170, y), (1198, y), marker="r")
    box(1200, 100, 100, 60, t["lpf"], ORANGE_SOFT, ORANGE)
    line("rf", (1300, y), (1328, y), marker="r")
    box(1330, 95, 120, 70, t["coupler"], ORANGE_SOFT, ORANGE)
    line("rf", (1450, y), (1500, y), (1500, 62))
    o.append(f'<path class="rf" d="M1484 40L1500 62L1516 40M1500 40V62" stroke-linejoin="round"/>')
    text(1476, 48, t["ant"], "m", "end")
    # gate voltage
    box(700, 250, 230, 80, t["dac"])
    line("w", (650, 200), (650, 290), (698, 290), marker="a")
    text(674, 282, t["spi"])
    line("w", (930, 290), (1065, 290), (1065, 177), marker="a")
    text(1080, 240, t["gate"], "m", "start")
    # measurement
    box(1130, 250, 300, 80, t["meas"])
    line("w", (1390, 165), (1390, 248), marker="a")
    text(1400, 212, t["fwd"], "m", "start")
    line("w", (1140, 175), (1140, 248), marker="a")
    text(1150, 240, t["temp"], "m", "start")
    line("w", (1280, 330), (1280, 372), (590, 372), (590, 202), marker="a")
    text(935, 364, t["adc"])
    # LEDs
    box(380, 250, 200, 70, t["leds"])
    line("w", (520, 200), (520, 248), marker="a")
    # supply
    o.append(f'<rect x="30" y="410" width="{W - 60}" height="92" rx="4" fill="{PANEL}" stroke="{RULE}"/>')
    text(46, 434, t["supply"], "h", "start")
    box(190, 428, 170, 56, t["s1"])
    text(372, 461, t["to1"], "m", "start")
    line("w", (360, 446), (598, 446), marker="a")
    box(600, 428, 230, 56, t["s2"])
    text(842, 461, t["to2"], "m", "start")
    line("w", (830, 446), (1018, 446), marker="a")
    box(1020, 428, 150, 56, t["s3"])
    text(1182, 461, t["to3"], "m", "start")
    text(30, 538, t["note"], "m", "start")
    o.append("</svg>")
    return "\n".join(o) + "\n"


if __name__ == "__main__":
    outdir = sys.argv[1] if len(sys.argv) > 1 else "."
    for t in T.values():
        with open(f"{outdir}/{t['file']}", "w", encoding="utf-8") as f:
            f.write(build(t))
        print(f"{outdir}/{t['file']}")
