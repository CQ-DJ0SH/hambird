"""Draws the board of the transmitter unit: a Eurocard of 160 x 100 mm, four layers, 1.6 mm FR4, from the
netlist of the schematic. build_transmitter_pico_pcb.sh runs all of it; by hand, with KiCad's own Python, after
gen_transmitter_pico.py:

    kicad-cli sch export netlist --format kicadxml -o net.xml hambird-transmitter-pico/hambird-transmitter-pico.kicad_sch
    <KiCad>/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 gen_transmitter_pico_pcb.py net.xml hambird-logo-silk.json

hambird-logo-silk.json holds the logo as runs of pixels (x from, row, x to) taken from docs/manual/img/HamBird-bird.png.

What is drawn by hand here: where every part sits, the RF path, the coupler and the supply of the power
amplifier. The signal nets are laid by Freerouting when HAMBIRD_FREEROUTING names its jar, else by router.py.

Layers: top parts, RF and signals; inner 1 ground; inner 2 signals; bottom ground, the plane of the RF lines.
Under the RF lines and the coupler the inner layers carry no copper. The bottom takes signal tracks in the
digital part only.

RF lines: microstrip over the bottom plane, 2.9 mm wide. With er = 4.5, h = 1.6 mm and 35 um copper that is
50.7 ohm (Hammerstad and Jensen); 4.3 to 4.7 gives 51.7 to 49.7 ohm. The copper pour of the top layer keeps
3 mm away from them, so they stay microstrip and do not become coplanar lines.

This is a draft that has not been built. Not verified by measurement or field simulation: the coupler (gap and
length calculated for about -19 dB), and the land patterns drawn here from the makers' drawings (E22-400M22S,
RA60H4047M1, TMR 6-1211, the ferrite 7427931).
"""
import json
import math, os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).parent))
from router import BOTTOM, TOP, WALL, Grid  # noqa: E402

LIB = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/"
OUT = Path(__file__).parent / "hambird-transmitter-pico" / "hambird-transmitter-pico.kicad_pcb"
OX, OY = 30.0, 30.0                 # where the board's corner sits on the sheet
W, H = 160.0, 100.0
RF_W = 2.9                          # 50 ohm microstrip on 1.6 mm FR4
RF_KEEP = 3.0                       # the top pour stays this far from an RF line
PITCH, TRACK, CLEAR = 0.635, 0.35, 0.2
COUPLER_GAP, COUPLER_LEN = 1.3, 28.0
STEP_GAP, STEP_LEN = 0.3, 10.0                          # the gap at the two ends of the coupler, and how long it stays that narrow
STEP_W = (COUPLER_GAP - STEP_GAP) / 2                    # each line grows by this much towards the other

mm = pcbnew.FromMM
INNER = 7                                                # the signal layer inside, not known to the router's grid
LAYER = {TOP: pcbnew.F_Cu, BOTTOM: pcbnew.B_Cu, INNER: pcbnew.In2_Cu}


def V(x, y):
    return pcbnew.VECTOR2I(mm(x + OX), mm(y + OY))


board = pcbnew.NewBoard(str(OUT))
# Four layers, 1.6 mm: parts and RF on top, ground inside (In1), signals inside (In2), ground at the bottom. Under
# the RF lines and the coupler the two inner layers carry no copper, so the lines still see the bottom layer 1.6 mm
# below them and their width of 2.9 mm and the coupler's figures stay as calculated.
board.SetCopperLayerCount(4)

# ---- nets
nets, pin_net = {}, {}
root = ET.parse(sys.argv[1]).getroot()
for n in root.find("nets"):
    name = n.get("name")
    if name.startswith("unconnected-"):
        continue
    item = pcbnew.NETINFO_ITEM(board, name)
    board.Add(item)
    nets[name] = item
    for node in n:
        pin_net[(node.get("ref"), node.get("pin"))] = name
values = {c.get("ref"): c.findtext("value") for c in root.find("components")}
parts = {}


def net(name):
    return nets[name if name in nets else "/" + name]


def finish(fp, ref, x, y, rot):
    fp.SetReference(ref)
    fp.SetValue(values.get(ref, ""))
    fp.SetPosition(V(x, y))
    fp.SetOrientationDegrees(rot)
    for pad in fp.Pads():
        name = pin_net.get((ref, pad.GetNumber()))
        if name:
            pad.SetNet(nets[name])
    fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
    fp.Reference().SetTextThickness(mm(0.12))
    fp.Value().SetVisible(False)
    if ref[0] == "H" or ref[:2] == "SW":
        fp.Reference().SetVisible(False)
    board.Add(fp)
    parts[ref] = fp
    return fp


def place(ref, lib, name, x, y, rot=0):
    """A footprint of KiCad's library; x, y is where its anchor goes (pad 1 of a through-hole part, the centre of
    a surface-mount part). rot in degrees, counter-clockwise: 0 pad 2 to the right, 90 up, 180 left, 270 down."""
    fp = pcbnew.FootprintLoad(LIB + lib + ".pretty", name)
    assert fp, name
    return finish(fp, ref, x, y, rot)


def own(ref, pads, x, y, rot=0, ties=(), outline=None, ref_at=(0, 0), shapes=()):
    """A footprint drawn here. pads: (name, x, y, width, height) for a land, with a sixth value for a drilled pad.
    shapes: (name, x, y, points) for a land of any outline; x, y is a point inside it."""
    fp = pcbnew.FOOTPRINT(board)
    for name, px, py, points in shapes:
        pad = pcbnew.PAD(fp)
        pad.SetNumber(name)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        pad.SetLayerSet(pad.SMDMask())
        pad.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CUSTOM)
        pad.SetAnchorPadShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_RECT)
        pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(mm(0.1), mm(0.1)))
        pad.AddPrimitivePoly(pcbnew.F_Cu, pcbnew.VECTOR_VECTOR2I([pcbnew.VECTOR2I(mm(qx - px), mm(qy - py)) for qx, qy in points]), 0, True)
        pad.SetPosition(pcbnew.VECTOR2I(mm(px), mm(py)))
        fp.Add(pad)
    for name, px, py, w, h, *drill in pads:
        pad = pcbnew.PAD(fp)
        pad.SetNumber(name)
        pad.SetShape(pcbnew.PAD_SHAPE_RECT if not drill else pcbnew.PAD_SHAPE_CIRCLE)
        if drill:
            pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
            pad.SetLayerSet(pad.PTHMask())
            pad.SetDrillSize(pcbnew.VECTOR2I(mm(drill[0]), mm(drill[0])))
        else:
            pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
            pad.SetLayerSet(pad.SMDMask())
        try:
            pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(mm(w), mm(h)))
        except TypeError:
            pad.SetSize(pcbnew.VECTOR2I(mm(w), mm(h)))
        pad.SetPosition(pcbnew.VECTOR2I(mm(px), mm(py)))
        fp.Add(pad)
    for group in ties:
        fp.AddNetTiePadGroup(group)
    if outline:
        x0, y0, x1, y1, layer = outline
        s = pcbnew.PCB_SHAPE(fp)
        s.SetShape(pcbnew.SHAPE_T_RECT)
        s.SetStart(pcbnew.VECTOR2I(mm(x0), mm(y0)))
        s.SetEnd(pcbnew.VECTOR2I(mm(x1), mm(y1)))
        s.SetLayer(layer)
        s.SetWidth(mm(0.15))
        fp.Add(s)
    fp.Reference().SetPosition(pcbnew.VECTOR2I(mm(ref_at[0]), mm(ref_at[1])))
    return finish(fp, ref, x, y, rot)


R, CD = ("Resistor_SMD", "R_1206_3216Metric"), ("Capacitor_SMD", "C_1206_3216Metric")
SOIC, C1210, COIL = ("Package_SO", "SOIC-8_3.9x4.9mm_P1.27mm"), ("Capacitor_SMD", "C_1210_3225Metric"), ("Inductor_SMD", "L_Coilcraft_2222SQ-221")
RIGHT, UP, LEFT, DOWN = 0, 90, 180, 270

# ---- the radio module in the upper left corner, upright: the row with its seven control lines on its right side,
# the antenna pad at the upper end of that row, level with the input land of the power module
e22 = []
for i in range(11):                                   # left edge, pins 12 to 22 from the top
    y = -8.0 + 1.27 * i if i < 8 else -8.0 + 1.27 * 7 + 5.57 + 1.27 * (i - 8)
    e22.append((["GND", "DIO1", "BUSY", "NRST", "MISO", "MOSI", "SCK", "NSS", "GND", "ANT", "GND"][i], -6.85, y, 1.5, 0.8))
    e22.append((["GND", "GND", "VCC", "DIO2", "TXEN", "RXEN", "GND", "GND", "GND", "GND", "GND"][i], 6.85, y, 1.5, 0.8))
E22_X, E22_Y = 24.0, 12.83                            # 10 mm clear of the corner screw; the antenna pad at y 5.1
own("U2", e22, E22_X, E22_Y, 180, outline=(-5.8, -10, 5.8, 10, pcbnew.F_SilkS))
ANT = next((pcbnew.ToMM(q.GetPosition().x) - OX, pcbnew.ToMM(q.GetPosition().y) - OY) for q in parts["U2"].Pads() if q.GetNumber() == "ANT")

# ---- the power module is screwed to the housing, which cools it, and stays off the board: only the lands of its
# four leads are here, at the top edge. Its flange is its ground; two plated holes near the leads take screws
# (with spacers) into the same metal, so that the ground of the board meets the module's over a short way.
PA_X = 38.0                                           # where the left end of the 67 mm flange is
LEAD_Y = 0.6 + 4.5
own("U3", [("1", 12.5, 0, 3.0, 9.0), ("2", 17.0, 0, 3.0, 9.0), ("3", 44.0, 0, 3.0, 9.0), ("4", 56.0, 0, 3.0, 9.0),
           ("5", 30.0, -0.6, 6.4, 6.4, 3.2), ("5", 63.5, -0.6, 6.4, 6.4, 3.2)], PA_X, LEAD_Y, 0,
    outline=(0, -8.1 - 19.4, 67, -8.1, pcbnew.Dwgs_User), ref_at=(23.5, 1.5))
PIN, VGG, VDD, POUT = (PA_X + 12.5, LEAD_Y), (PA_X + 17.0, LEAD_Y), (PA_X + 44.0, LEAD_Y), (PA_X + 56.0, LEAD_Y)

# ---- 3 dB pad between the radio module and the power module
LINE_Y = 5.1                                          # the drive line: straight from the antenna pad to the input land, no corner
place("R9", *R, 36.0, LINE_Y + 1.4625, DOWN)          # pad 1 on the line, pad 2 to ground
place("R10", *R, 40.0, LINE_Y, RIGHT)                  # in the line
place("R11", *R, 44.0, LINE_Y + 1.4625, DOWN)

# ---- gate voltage: amplifier, its resistors, the clamp and the switch that holds the gate at 0 V
place("C9", *CD, 65.5, 12.5, DOWN)
place("D6", "Diode_SMD", "D_SOD-123", 69.0, 13.0, DOWN)
place("Q1", "Package_TO_SOT_SMD", "SOT-23", 72.6925, 13.655)   # its pads are too narrow for the grid: placed so that the ground pad lies on a grid point
place("R7", *R, 60.5, 18.5, UP)                       # above pin 1 of U7, on the way to the gate land
place("R8", *R, 36.2, 42.0, UP)                       # the pull-up of PA_INHIBIT, beside the Pico
place("U7", *SOIC, 63.0, 25.0)
place("R5", *R, 57.6, 23.7, DOWN)                      # across pins 1 and 2 of U7
place("R6", *R, 57.6, 28.4, DOWN)
place("C8", *CD, 68.0, 21.64, UP)                      # pad 1 level with pin 8 of U7, its ground pad above

# ---- supply: terminal, fuse, clamp diode and the wide path to the drain of the power module
place("J1", "TerminalBlock_Phoenix", "TerminalBlock_Phoenix_MKDS-3-2-5.08_1x02_P5.08mm_Horizontal", 79.0, 92.5)
place("F1", "Fuse", "Fuseholder_Blade_ATO_Littelfuse_Pudenz_2_Pin", 79.0, 80.0)
place("D1", "Diode_SMD", "D_SMB", 89.5, 73.0, RIGHT)      # cathode in the supply area, anode just outside it
place("C1", "Capacitor_SMD", "CP_Elec_10x10.5", 82.0, 49.0, LEFT)     # pad 1 in the supply area, pad 2 outside it
place("C10", "Capacitor_SMD", "CP_Elec_8x10", 82.3, 27.0, LEFT)
place("C11", *CD, 82.2, 13.0, LEFT)                    # pad 1 in the supply area, pad 2 just outside it
place("C12", *CD, 82.2, 16.5, LEFT)

# ---- the isolated 5 V and the 3.3 V of the radio side
# U5, Traco TMR 6-1211 (SIP-8, stands upright): pins 1 -Vin, 2 +Vin, 3 remote (open: on), 5 and 8 not connected,
# 6 +Vout, 7 -Vout; no pin 4. Its pin row is 3.5 mm from one long side of the 9.1 mm body and 5.6 mm from the
# other; the outline here leaves 5.6 mm on both sides. It keeps its distance from the Pico.
U5_X, U5_Y = 58.0, 78.0
own("U5", [(n, 0, d, 1.6, 1.6, 0.9) for n, d in (("1", 0), ("2", 2.54), ("3", 5.08), ("5", 10.16), ("6", 12.7), ("7", 15.24), ("8", 17.78))],
    U5_X, U5_Y, 0, outline=(-5.6, -2.0, 5.6, 19.8, pcbnew.F_SilkS), ref_at=(3.5, 8.9))
# L1, ferrite in the feed (Wuerth 7427931, 17 A): lands as in its data sheet, 11.0 mm over all, 5.0 mm between
own("L1", [("1", 0, 4.0, 1.47, 3.0), ("2", 0, -4.0, 1.47, 3.0)], 86.65, 62.0, 0, outline=(-1.7, -2.3, 1.7, 2.3, pcbnew.F_SilkS), ref_at=(3.2, 0))
place("L2", "Inductor_SMD", "L_Bourns_SRR1260", 70.0, 62.0, DOWN)     # Bourns SRR1260-101M; pad 1 above, pad 2 towards C2
place("C2", "Capacitor_SMD", "CP_Elec_6.3x7.7", 68.5, 75.0, RIGHT)
# Placed by what the routing taught: every part beside the pins it serves, the regulator with room around it in the
# space above, nothing between the Pico's pins and the parts they drive.
# the regulator, SOT-223: pins 1 ground, 2 output, 3 input towards the bottom, its tab (the output) towards the top
place("U10", "Package_TO_SOT_SMD", "SOT-223-3_TabPin2", 42.0, 48.0, UP)
place("C3", "Capacitor_SMD", "CP_Elec_6.3x7.7", 53.75, 44.5, RIGHT)
place("C4", *CD, 48.0, 51.5, RIGHT)                    # at the regulator's input pin
place("C5", "Capacitor_SMD", "CP_Elec_5x5.4", 57.0, 53.5, RIGHT)
place("C7", *CD, 13.0, 19.8, DOWN)                     # pad 1 level with the module's supply pin, pad 2 towards the logic ground
place("NT1", "NetTie", "NetTie-2_SMD_Pad2.0mm", 56.0, 38.0, 90)      # pad 1 (isolated ground) below, pad 2 above

# ---- the Pico soldered flat by its edge lands, its USB socket at the lower edge; LEDs and buttons beside it
place("U1", "Module", "RaspberryPi_Pico_Common_SMD", 22.54, 69.5, 180)    # its middle; 11 mm to the left edge: room for the lines that pass there
for i, (led, res) in enumerate((("D2", "R1"), ("D3", "R2"), ("D4", "R3"), ("D5", "R4"))):
    y = 85.99 - 2.54 * i                                 # each row level with the pin that drives it: pins 4 to 7
    place(res, "Resistor_SMD", "R_1206_3216Metric", 37.2, y, RIGHT)
    place(led, "LED_SMD", "LED_1206_3216Metric", 42.7, y, LEFT)
place("SW1", "Button_Switch_SMD", "SW_SPST_PTS645Sx43SMTR92", 37.5, 94.0, UP)     # C&K PTS645, 6 x 6 mm
place("SW2", "Button_Switch_SMD", "SW_SPST_PTS645Sx43SMTR92", 45.5, 94.0, UP)
place("R21", *R, 50.5, 58.095, RIGHT)                  # from the D/A converter's output (pin 8 of U6) to the logic ground
place("U6", *SOIC, 43.5, 60.0)                         # the D/A converter beside the Pico's pins 14 to 17
place("C6", *CD, 37.0, 58.1, RIGHT)                    # at pin 1 of U6
place("R20", *R, 8.5, 81.0, UP)                        # the divider of the temperature sensor at the Pico's pins 34 and 36
place("TH1", "Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical_SMD_Pin1Left", 6.0, 87.77)
place("C19", *CD, 7.5, 69.5, LEFT)                     # the two filter capacitors sit at the Pico's A/D pins
place("C22", *CD, 7.5, 73.5, LEFT)

# ---- low-pass behind the power module: three air coils in the line, four capacitors to ground
LPF_Y = 15.0
for ref, x in (("L3", 105.0), ("L4", 121.0), ("L5", 137.0)):
    place(ref, *COIL, x, LPF_Y)
SHUNTS = (("C13", 97.0), ("C14", 113.0), ("C15", 129.0), ("C16", 145.5))
for ref, x in SHUNTS:
    place(ref, *C1210, x, LPF_Y + 1.48, 270)          # pad 1 on the line, pad 2 below it

# ---- the coupler: two lines side by side, each made of two lands that touch. The upper half of the main line
# is the input, the lower half the output; the coupled line gives the forward sample at its upper end (the end
# beside the input) and the reflected one at its lower end.
CPL_X, CPL_Y = 150.0, 26.0 + COUPLER_LEN / 2
SIDE = -(RF_W + COUPLER_GAP)
own("U4", [("IN", 0, -COUPLER_LEN / 4, RF_W, COUPLER_LEN / 2), ("OUT", 0, COUPLER_LEN / 4, RF_W, COUPLER_LEN / 2),
           ("FWD", SIDE, -COUPLER_LEN / 4, RF_W, COUPLER_LEN / 2), ("REV", SIDE, COUPLER_LEN / 4, RF_W, COUPLER_LEN / 2),
           ("GND", 5.2, 0, 1.0, 1.0, 0.5)]              # the schematic's ground pin: the plane under the lines
    + [(name, x, y, STEP_W + 0.1, STEP_LEN) for y, pair in ((-(COUPLER_LEN - STEP_LEN) / 2, ("IN", "FWD")), ((COUPLER_LEN - STEP_LEN) / 2, ("OUT", "REV")))
       for name, x in zip(pair, (-RF_W / 2 - STEP_W / 2 + 0.05, SIDE + RF_W / 2 + STEP_W / 2 - 0.05))],
    CPL_X, CPL_Y, 0, ties=("IN, OUT", "FWD, REV"), ref_at=(5.0, -10.0),
    # where the narrow gap ends, the step runs out at 45 degrees instead of ending in a square corner
    shapes=[(name, ex + 0.1 * sx, ey + 0.1 * sy, [(ex - 0.05 * sx, ey - 0.1 * sy), (ex + STEP_W * sx, ey - 0.1 * sy), (ex + STEP_W * sx, ey), (ex - 0.05 * sx, ey + (STEP_W + 0.05) * sy)])
            for names, sy in ((("IN", "FWD"), 1), (("OUT", "REV"), -1)) for ey in (-sy * (COUPLER_LEN / 2 - STEP_LEN),)
            for name, ex, sx in zip(names, (-RF_W / 2, SIDE + RF_W / 2), (-1, 1))])
# Over the last 10 mm at either end the two lines come as close as 0.3 mm: a capacitance printed in copper. The two
# modes of a pair of microstrip lines travel at different speeds (calculated: 57.4 ohm, er 3.60 and 43.1 ohm,
# er 3.04), which leaves only 10 dB of directivity; the narrow ends bring it to about 21 dB, the coupling to
# -19 dB and the match of the main line to -25 dB. Calculated with a field solver, to be measured.
OUT_Y = CPL_Y + COUPLER_LEN / 2 + 10.0
own("J2", [("1", 0, 0, RF_W, 4.0), ("2", -4.5, 0, 3.0, 4.0), ("2", 4.5, 0, 3.0, 4.0)], CPL_X, OUT_Y, 0, ref_at=(-8.0, 0))

# ---- the two detectors, forward above, reflected below. Seen from the coupler the two branches are mirror images:
# each row lies 1.9 mm beyond its end of the coupled line, the two resistors to ground point towards the middle.
TAP = 1.9
for dy, turn, (rt, rs, rd, ci, cm, u, ro) in ((0, DOWN, ("R12", "R13", "R14", "C17", "C18", "U8", "R15")), (COUPLER_LEN + 2 * TAP, UP, ("R16", "R17", "R18", "C20", "C21", "U9", "R19"))):
    place(rs, *R, 138.5, 24.1 + dy, LEFT)              # one row from the tap to pin 8 of the detector
    place(rt, *R, 142.5, 24.1 + dy + (1.46 if turn == DOWN else -1.46), turn)
    place(rd, *R, 134.5, 24.1 + dy + (1.46 if turn == DOWN else -1.46), turn)
    place(ci, *CD, 130.5, 24.1 + dy, LEFT)
    place(u, *SOIC, 124.5, 26.0 + dy)
    place(cm, *CD, 118.3, 24.1 + dy, LEFT)
    place(ro, *R, 118.3, 27.9 + dy, LEFT)

for i, (x, y) in enumerate(((4, 4), (156, 4), (4, 96), (156, 96))):
    place(f"H{i + 1}", "MountingHole", "MountingHole_3.2mm_M3", x, y)

# ---- the grid of the router: every pad enters it, after every part was moved the little bit that puts a grid
# point on each of its pads
grid = Grid(W, H, PITCH, TRACK, CLEAR)
ids = {name: i + 1 for i, name in enumerate(nets)}


def box(pad):
    b = pad.GetBoundingBox()
    return (pcbnew.ToMM(b.GetLeft()) - OX, pcbnew.ToMM(b.GetTop()) - OY, pcbnew.ToMM(b.GetRight()) - OX, pcbnew.ToMM(b.GetBottom()) - OY)


def on_grid(fp):
    inner = TRACK / 2 - 0.01
    return all(any(True for _ in grid.cells(b[0] + inner, b[1] + inner, b[2] - inner, b[3] - inner)) for b in map(box, fp.Pads()) if b[2] - b[0] < 3 and b[3] - b[1] < 3)


FIXED = {"U2", "U3", "U4", "J2", "L1", "Q1", "R9", "R10", "R11", "L3", "L4", "L5", "C13", "C14", "C15", "C16", "H1", "H2", "H3", "H4"}
for ref, fp in parts.items():
    if ref in FIXED or on_grid(fp):
        continue
    home = fp.GetPosition()
    for dx, dy in sorted(((a * 0.0635, b * 0.0635) for a in range(-5, 6) for b in range(-5, 6)), key=lambda d: abs(d[0]) + abs(d[1])):
        fp.SetPosition(pcbnew.VECTOR2I(home.x + mm(dx), home.y + mm(dy)))
        if on_grid(fp):
            break
    else:
        raise SystemExit(f"{ref}: no grid point on every pad")

ends = {}                                                # net -> one list of cells per pad
for fp in parts.values():                                # what a footprint keeps free of copper, like the Pico's antenna
    for area in fp.Zones():
        b = area.GetBoundingBox()
        where = tuple(layer for layer, cu in ((TOP, pcbnew.F_Cu), (BOTTOM, pcbnew.B_Cu)) if area.GetLayerSet().Contains(cu))
        if not where or not area.GetDoNotAllowTracks():      # an area that only marks room, like the one for the USB plug
            continue
        grid.block(where, pcbnew.ToMM(b.GetLeft()) - OX, pcbnew.ToMM(b.GetTop()) - OY, pcbnew.ToMM(b.GetRight()) - OX, pcbnew.ToMM(b.GetBottom()) - OY, TRACK)
for ref, fp in parts.items():
    for pad in fp.Pads():
        b = box(pad)
        layers = (TOP, BOTTOM) if pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) else (TOP,)
        name = pad.GetNetname()
        if not name:                                     # a pad without a net: a net of its own that nothing is routed to
            grid.pad(10000 + len(ends) + sum(map(len, ends.values())), layers, *b)
            continue
        cells = grid.pad(ids[name], layers, *b)
        ends.setdefault(name, []).append((ref, pad, cells))
        if len(layers) == 1 and min(b[2] - b[0], b[3] - b[1]) < 1.2 and ref not in FIXED - {"U2"}:
            # a narrow land keeps a way out for itself: three cells outwards along its length, so that a track of
            # another net laid earlier cannot shut it in
            c = fp.GetPosition()
            cx, cy = pcbnew.ToMM(c.x) - OX, pcbnew.ToMM(c.y) - OY
            px, py = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            reach = CLEAR + TRACK / 2 + 3 * PITCH
            if b[2] - b[0] > b[3] - b[1]:
                grid.block(layers, *((b[2], py, b[2] + reach, py) if px > cx else (b[0] - reach, py, b[0], py)), 0.05, ids[name])
            else:
                grid.block(layers, *((px, b[3], px, b[3] + reach) if py > cy else (px, b[1] - reach, px, b[1])), 0.05, ids[name])

b = parts["NT1"].GetBoundingBox(False, False) if hasattr(parts["NT1"], "GetBoundingBox") else None
grid.block((TOP, BOTTOM), pcbnew.ToMM(b.GetLeft()) - OX, pcbnew.ToMM(b.GetTop()) - OY, pcbnew.ToMM(b.GetRight()) - OX, pcbnew.ToMM(b.GetBottom()) - OY, 0.3)      # the bridge of the star point
tracks_drawn = 0


def track(name, x0, y0, x1, y1, width, layer=TOP, keep=None):
    global tracks_drawn
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(V(x0, y0)); t.SetEnd(V(x1, y1)); t.SetWidth(mm(width)); t.SetLayer(LAYER[layer]); t.SetNet(net(name))
    board.Add(t)
    tracks_drawn += 1
    if keep is not None:
        grid.block((layer,), min(x0, x1) - width / 2, min(y0, y1) - width / 2, max(x0, x1) + width / 2, max(y0, y1) + width / 2, keep)


def via(name, x, y, size=0.6, drill=0.3):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(V(x, y)); v.SetWidth(pcbnew.F_Cu, mm(size)); v.SetDrill(mm(drill)); v.SetNet(net(name))
    board.Add(v)


def zone(name, layer, points, priority=0, clearance=0.3, keepout=False):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    o = z.Outline(); o.NewOutline()
    for x, y in points:
        o.Append(mm(x + OX), mm(y + OY))
    if keepout:
        z.SetIsRuleArea(True)
        z.SetDoNotAllowZoneFills(True)
        z.SetDoNotAllowTracks(False); z.SetDoNotAllowVias(False); z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    else:
        z.SetNet(net(name))
        z.SetAssignedPriority(priority)
        z.SetLocalClearance(mm(clearance))
        z.SetMinThickness(mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    board.Add(z)


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


# ---- the RF path, drawn by hand. Each piece keeps the router away on both layers: on the top the pour and other
# tracks, on the bottom everything, because that is the line's ground.
RF = []                                                  # rectangles the RF copper covers, for the keep-out of the pour


def rf(name, points, width=RF_W, cut=2.0):
    """An RF line along the points. A corner is cut off at 45 degrees, `cut` mm back on both legs (less on a short
    leg): a square corner is a small extra capacitance, which costs nothing to avoid."""
    out = [points[0]]
    for a, b, c in zip(points, points[1:], points[2:]):
        la, lc = math.hypot(b[0] - a[0], b[1] - a[1]), math.hypot(c[0] - b[0], c[1] - b[1])
        d = min(cut, 0.45 * la, 0.45 * lc)
        out += [(b[0] + (a[0] - b[0]) * d / la, b[1] + (a[1] - b[1]) * d / la), (b[0] + (c[0] - b[0]) * d / lc, b[1] + (c[1] - b[1]) * d / lc)]
    points = out + [points[-1]]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        track(name, x0, y0, x1, y1, width, TOP, RF_KEEP)
        box_ = (min(x0, x1) - width / 2, min(y0, y1) - width / 2, max(x0, x1) + width / 2, max(y0, y1) + width / 2)
        RF.append(box_)
        grid.block((BOTTOM,), *box_, RF_KEEP)


rf("RF_DRV", [ANT, (ANT[0] + 2.6, LINE_Y)], 0.8)          # a neck as wide as the module's pad, between its two ground pads
rf("RF_DRV", [(ANT[0] + 2.6, LINE_Y), (37.5, LINE_Y)])    # the wide line begins clear of the two ground pads
for dy in (-1.27, 1.27):                                 # those two pads go into the plane under the module
    track("GND", ANT[0], ANT[1] + dy, ANT[0] - 1.85, ANT[1] + dy, 0.5)
    via("GND", ANT[0] - 1.85, ANT[1] + dy)
rf("RF_PA_IN", [(42.5, LINE_Y), (PIN[0], LINE_Y)])


def ground_by_hand(x0, y0, x1, y1):
    """Ground of a pad the router cannot reach (inside a keep-out or beside a supply area): a track to a via."""
    track("GND", x0, y0, x1, y1, 0.8)
    via("GND", x1, y1, 0.8, 0.4)
    grid.block((TOP, BOTTOM), min(x0, x1) - 0.4, min(y0, y1) - 0.4, max(x0, x1) + 0.4, max(y0, y1) + 0.4, 0.45, ids["GND"])


for x, y in ((4, 4), (156, 4), (4, 96), (156, 96)):      # a little more room around the mounting holes
    grid.block((TOP, BOTTOM), x - 1.6, y - 1.6, x + 1.6, y + 1.6, 0.45)
for x in (36.0, 44.0):                                   # the two shunt resistors of the attenuator
    ground_by_hand(x, LINE_Y + 2.925, x, LINE_Y + 4.8)
ground_by_hand(91.65, 73.0, 93.8, 73.0)                  # D1
for x, y in ((65.5, 13.96), (69.0, 14.65), (71.755, 14.605)):      # C9, D6, Q1: downwards, clear of the lines drawn between their lands
    ground_by_hand(x, y, x, y + 2.0)
for y in (13.0, 16.5):                                   # C11, C12
    ground_by_hand(80.74, y, 78.9, y)
rf("RF_PA_OUT", [(POUT[0], LEAD_Y + 3.0), (POUT[0], LPF_Y), (105.0 - 4.57, LPF_Y)])
rf("RF_F1", [(105.0 + 4.57, LPF_Y), (121.0 - 4.57, LPF_Y)])
rf("RF_F2", [(121.0 + 4.57, LPF_Y), (137.0 - 4.57, LPF_Y)])
rf("RF_FILT", [(137.0 + 4.57, LPF_Y), (CPL_X, LPF_Y), (CPL_X, CPL_Y - COUPLER_LEN / 2 + 1.0)])
rf("RF_OUT", [(CPL_X, CPL_Y + COUPLER_LEN / 2 - 1.0), (CPL_X, OUT_Y)])
for part in ("U4", "J2", "L3", "L4", "L5", "C13", "C14", "C15", "C16"):
    for pad in parts[part].Pads():
        if part == "U4" and pad.GetNumber() == "GND":
            continue
        b = box(pad)
        RF.append(b)
        grid.block((BOTTOM,), *b, RF_KEEP)
for ref, x in SHUNTS:                                    # each capacitor's ground: a short wide piece and two vias
    y = LPF_Y + 2.96
    track("GND", x, y, x, y + 3.2, 1.5, TOP, CLEAR + TRACK / 2)
    for vy in (y + 2.0, y + 3.2):
        via("GND", x, vy, 0.8, 0.4)
        grid.block((TOP, BOTTOM), x - 0.4, vy - 0.4, x + 0.4, vy + 0.4, CLEAR + TRACK / 2)
for x in (CPL_X - 4.5, CPL_X + 4.5):                     # the braid of the output cable
    for vy in (OUT_Y - 1.2, OUT_Y + 1.2):
        via("GND", x, vy, 0.8, 0.4)

# ---- supply of the power module: copper areas instead of tracks, 10 A
V12 = [(VDD[0] - 1.8, 0.8), (90.5, 0.8), (90.5, 59.7), (82.8, 59.7), (82.8, 11.0), (VDD[0] - 1.8, 11.0)]
V12_IN = [(82.8, 64.3), (90.5, 64.3), (90.5, 84.0), (86.0, 84.0), (86.0, 77.5), (82.8, 77.5)]      # from the fuse to the ferrite
VIN = rect(75.5, 77.5, 81.6, 95.5)
grid.block((TOP,), 75.5, 77.5, 81.6, 95.5, CLEAR + TRACK / 2)
own_12 = ids["/+12V5"]
for x0, y0, x1, y1 in ((VDD[0] - 1.8, 0.8, 90.5, 11.0), (82.8, 11.0, 90.5, 59.7)):
    grid.block((TOP,), x0, y0, x1, y1, CLEAR + TRACK / 2, own_12)
for x0, y0, x1, y1 in ((82.8, 59.7, 90.5, 77.5), (86.0, 77.5, 90.5, 84.0)):
    grid.block((TOP,), x0, y0, x1, y1, CLEAR + TRACK / 2)
plane_12 = [(TOP, ix, iy) for x0, y0, x1, y1 in ((83.4, 12.0, 89.9, 59.0),) for ix, iy in grid.cells(x0, y0, x1, y1) if grid.cell[TOP][iy][ix] == own_12]

# ---- what the router may not touch
for x0, y0, x1, y1 in ((0, 0, W, 0), (0, H, W, H), (0, 0, 0, H), (W, 0, W, H)):
    grid.block((TOP, BOTTOM), x0, y0, x1, y1, 0.9)
grid.block((TOP,), U5_X - 5.6, U5_Y - 2.0, U5_X + 5.6, U5_Y + 19.8)            # no tracks under the converter
grid.block((TOP,), E22_X - 5.3, E22_Y - 10, E22_X + 5.3, E22_Y + 10)               # nor under the radio module
ISO = [(2, 26), (26, 26), (26, 30), (32, 30), (32, 38), (63, 38), (63, 75), (50, 75), (50, 86), (64.5, 86), (64.5, 98), (2, 98)]


def inside(poly, x, y):
    hit = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (x1 - x0) * (y - y0) / (y1 - y0):
            hit = not hit
    return hit


for iy in range(grid.ny):                                # the bottom is the ground plane: a track there costs much more,
    for ix in range(grid.nx):                            # except under the logic, which has its own ground
        grid.cost[BOTTOM][iy][ix] = 1.3 if inside(ISO, ix * PITCH, iy * PITCH) else 6.0

# ---- the signal nets. A net that finds no way asks which tracks of other nets stand in it, takes those nets up
# again, goes first and lets them find a new way afterwards.
from collections import deque  # noqa: E402

GROUND = "GND"
SKIP = {GROUND, "/VIN", "/V12_IN", "/RF_DRV", "/RF_PA_IN", "/RF_PA_OUT", "/RF_F1", "/RF_F2", "/RF_FILT", "/RF_OUT"}
laid, claimed, owner, via_owner = {}, {}, {}, {}         # per net: what was drawn, which cells it took; and whose a cell or via is
failed, taken_up = {}, {}
queue = deque()
# Supply tracks are 0.8 mm wide. Such a net keeps the cells on either side of its track for itself, except for the
# first and last steps of a path, where it has to pass between the pads of other nets; in the end every step of
# the track whose neighbours are all its own is drawn wide, the rest (the necks at the pins) stays at 0.35 mm.
# The order in which nets are taken up again follows Python's hashing: run with PYTHONHASHSEED=3 for the board in
# the repository. Other seeds give other, equally valid boards, and now and then one with a net left open.
WIDE = {"+5V", "+3V3", "/V12_LOGIC"}
WIDE_W, NECK, FINE_W = 0.8, 4, 0.5
DIGITAL_X = 64.5                                         # right of this the bottom layer is ground only
AROUND = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]


def lay(name, path, fixed=False):
    watch = set(path)
    for a, b in zip(path, path[1:]):
        if a[0] != b[0]:
            watch.update((layer, b[1] + dx, b[2] + dy) for layer in (TOP, BOTTOM) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    free = [c for c in watch if grid.cell[c[0]][c[2]][c[1]] == 0]
    before = set(grid.vias)
    pieces, holes = grid.commit(ids[name], path)
    if name in WIDE:
        for layer, ix, iy in path[NECK:-NECK]:
            for dx, dy in AROUND:
                if 0 <= ix + dx < grid.nx and 0 <= iy + dy < grid.ny and grid.cell[layer][iy + dy][ix + dx] == 0:
                    grid.cell[layer][iy + dy][ix + dx] = ids[name]
                    free.append((layer, ix + dx, iy + dy))
    laid.setdefault(name, []).extend(("track", name, layer, x0, y0, x1, y1) for layer, x0, y0, x1, y1 in pieces)
    laid[name].extend(("via", name, x, y) for x, y in holes)
    if not fixed:
        for c in free:
            if grid.cell[c[0]][c[2]][c[1]] == ids[name]:
                claimed.setdefault(name, []).append(c)
                owner[c] = name
        for v in set(grid.vias) - before:
            via_owner[v] = name


def take_up(name, fought_over=False):
    for c in claimed.pop(name, []):
        grid.cell[c[0]][c[2]][c[1]] = 0
        if fought_over:                                  # ground two nets fight over gets dearer, so that one of them gives way
            grid.cost[c[0]][c[2]][c[1]] += 1.5
        owner.pop(c, None)
    for v in [v for v, n in via_owner.items() if n == name]:
        del grid.vias[v], via_owner[v]
    laid.pop(name, None)
    failed.pop(name, None)


def connect(name, pads, start=None):
    """Joins the pads of a net: each pad starts as a group of its own, and a group is joined to whichever other
    group the router reaches first, until one is left. A group no way leads out of is reported."""
    groups = [(f"{ref}.{pad.GetNumber()}", list(cells)) for ref, pad, cells in pads]
    if start:
        groups.insert(0, ("the supply area", list(start)))
    while len(groups) > 1:
        label, cells = groups.pop(1 if start else 0)     # with a supply area: every pad goes to it or to what hangs on it
        others = {c: k for k, (_, g) in enumerate(groups) for c in g}
        path = grid.route(ids[name], cells, others, via_cost=8.0)
        if not path:
            through = grid.route(ids[name], cells, others, via_cost=8.0, soft=owner, soft_vias=via_owner)
            in_the_way = set()
            for c in through or []:
                in_the_way.update(n for n in (owner.get(c), via_owner.get((c[1], c[2]))) if n and n != name)
            if in_the_way and all(taken_up.get(n, 0) < 25 for n in in_the_way):
                for n in in_the_way:
                    take_up(n, True)
                    taken_up[n] = taken_up.get(n, 0) + 1
                    if n not in queue:
                        queue.append(n)
                path = grid.route(ids[name], cells, others, via_cost=8.0)
        if not path:
            failed.setdefault(name, []).append(label)
            print("no way:", name, label, "| in the way:", sorted(in_the_way) if through else "walls only", {n: taken_up.get(n, 0) for n in in_the_way})
            continue
        lay(name, path)
        k = others[path[-1]]
        groups[k] = (groups[k][0], groups[k][1] + path + cells)


def ground(ref, pad, cells, name=GROUND):
    """Ground of a surface-mount pad: a short track on top to a via into the plane. These stay where they are."""
    cx, cy = cells[0][1], cells[0][2]
    spots = [(TOP, ix, iy) for ix in range(cx - 12, cx + 13) for iy in range(cy - 12, cy + 13)
             if abs(ix - cx) + abs(iy - cy) >= 2 and grid._via_ok(ids[name], ix, iy) and grid.cell[TOP][iy][ix] == 0 and grid.cell[BOTTOM][iy][ix] == 0]
    path = grid.route(ids[name], cells, spots, layers=(TOP,))
    if not path:
        failed.setdefault(name, []).append(f"{ref}.{pad.GetNumber()}")
        return
    lay(name, path, fixed=True)
    _, ix, iy = path[-1]
    grid.vias[(ix, iy)] = ids[name]
    for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
        for layer in (TOP, BOTTOM):
            if grid.cell[layer][iy + dy][ix + dx] == 0:
                grid.cell[layer][iy + dy][ix + dx] = ids[name]
    laid[name].append(("via", name, *grid.xy(ix, iy)))


def span(pads):
    xs = [c[1] for _, _, cells in pads for c in cells]; ys = [c[2] for _, _, cells in pads for c in cells]
    return max(xs) - min(xs) + max(ys) - min(ys)


for ref, pad, cells in ends[GROUND]:
    beside_antenna = ref == "U2" and abs(box(pad)[0] + box(pad)[2] - 2 * ANT[0]) < 1 and abs(box(pad)[1] + box(pad)[3] - 2 * ANT[1]) < 3
    if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and ref not in ("C13", "C14", "C15", "C16", "J2", "U4", "R9", "R11", "D1", "C11", "C12", "C9", "D6", "Q1") and not (os.environ.get("HAMBIRD_FREEROUTING") and ref == "U2") and not beside_antenna:
        ground(ref, pad, cells)
FREEROUTING = os.environ.get("HAMBIRD_FREEROUTING")       # path of freerouting.jar: it then lays the signal tracks
OWN = WIDE | {"/+12V5"}                                  # these the router here lays when it works alone
if FREEROUTING:                                          # with Freerouting every track is 0.8 mm; only the short way from
    OWN = {"/+12V5"}                                     # the supply area to the gate amplifier and the converter stays here
    WIDE = WIDE | OWN
if FREEROUTING:                                          # the logic ground as well: each pad in its area gets its own via to the
    for ref, pad, cells in ends["/GND_ISO"]:             # layer below, so that a track cutting the top area leaves no pad alone
        x0, y0, x1, y1 = box(pad)
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and inside(ISO, (x0 + x1) / 2, (y0 + y1) / 2):
            ground(ref, pad, cells, "/GND_ISO")
queue.extend(sorted((n for n in ends if n not in SKIP and (not FREEROUTING or n in OWN)), key=lambda n: (n not in WIDE, span(ends[n]))))   # the supply first
while queue:
    name = queue.popleft()
    take_up(name)
    if name == "/+12V5":
        connect(name, [p for p in ends[name] if p[0] in ("U7", "C8", "L2")], plane_12)
    else:
        connect(name, ends[name])
via_count = 0
wide_mm = thin_mm = 0.0
for item in (i for n in WIDE for i in laid.get(n, []) if i[0] == "track"):     # all is routed: the necks take the room that is left
    _, name, layer, x0, y0, x1, y1 = item
    a, b = (round(x0 / PITCH), round(y0 / PITCH)), (round(x1 / PITCH), round(y1 / PITCH))
    n = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
    for k in range(n + 1):
        ix, iy = a[0] + (b[0] - a[0]) * k // n, a[1] + (b[1] - a[1]) * k // n
        for dx, dy in AROUND:
            if 0 <= ix + dx < grid.nx and 0 <= iy + dy < grid.ny and grid.cell[layer][iy + dy][ix + dx] == 0:
                grid.cell[layer][iy + dy][ix + dx] = ids[name]
for item in (i for items in laid.values() for i in items):
    if item[0] == "track" and item[1] in WIDE:
        _, name, layer, x0, y0, x1, y1 = item
        a, b = (round(x0 / PITCH), round(y0 / PITCH)), (round(x1 / PITCH), round(y1 / PITCH))
        n = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
        cells = [(a[0] + (b[0] - a[0]) * k // n, a[1] + (b[1] - a[1]) * k // n) for k in range(n + 1)]
        roomy = [all(grid.cell[layer][iy + dy][ix + dx] == ids[name] for dx, dy in AROUND) for ix, iy in cells]
        if FREEROUTING and name in OWN:                  # no track under 0.8 mm: the rule check has the last word on the necks
            roomy = [True] * len(cells)
        k = 0
        while k < n:                                     # runs of steps of one width become one piece
            wide = roomy[k] and roomy[k + 1]
            m = k + 1
            while m < n and (roomy[m] and roomy[m + 1]) == wide:
                m += 1
            track(name, *grid.xy(*cells[k]), *grid.xy(*cells[m]), WIDE_W if wide else TRACK, layer)
            wide_mm += (m - k) * PITCH if wide else 0
            thin_mm += 0 if wide else (m - k) * PITCH
            k = m
    elif item[0] == "track":
        track(item[1], *item[3:], WIDE_W if FREEROUTING and item[1] in (GROUND, "/GND_ISO") else TRACK, item[2])
    else:
        via(item[1], item[2], item[3])
        via_count += 1
unrouted = [f"{n}: {label}" for n, labels in failed.items() for label in labels]
print("taken up again:", taken_up)
print(f"supply tracks: {wide_mm:.0f} mm at {WIDE_W} mm, {thin_mm:.0f} mm at {TRACK} mm")

# ---- the two ground layers are joined by vias: a row on either side of every RF line (4 mm apart, a fiftieth of
# the wavelength on the board), a close field where the current of the power module returns from the screws at
# its flange to the supply terminal, and a wider one over the rest. None in the isolated ground of the Pico's side.
stitches = 0


def stitch(x, y):
    global stitches
    ix, iy = round(x / PITCH), round(y / PITCH)
    g = ids[GROUND]
    if not (3 <= ix < grid.nx - 3 and 3 <= iy < grid.ny - 3) or abs(x - U5_X) < 7 and U5_Y - 3.5 < y < U5_Y + 21:      # not under the converter
        return
    if any(inside(ISO, x + dx, y + dy) for dx in (-1.6, 0, 1.6) for dy in (-1.6, 0, 1.6)):
        return
    if any(grid.cell[layer][iy + dy][ix + dx] != 0 for layer in (TOP, BOTTOM) for dx in (-1, 0, 1) for dy in (-1, 0, 1)) or not grid._via_ok(g, ix, iy):
        return
    if any((ix + dx, iy + dy) in grid.vias for dx in range(-3, 4) for dy in range(-3, 4)):
        return
    grid.vias[(ix, iy)] = g
    for layer in (TOP, BOTTOM):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                grid.cell[layer][iy + dy][ix + dx] = g
    via(GROUND, *grid.xy(ix, iy), 0.8, 0.4)
    stitches += 1


def steps(a, b, step):
    n = max(1, round((b - a) / step))
    return [a + (b - a) * i / n for i in range(n + 1)]


def stitch_all():
    for x0, y0, x1, y1 in RF:                                # beside the RF lines
        d = RF_KEEP + 0.8
        for x in steps(x0 - d, x1 + d, 4.0):
            stitch(x, y0 - d); stitch(x, y1 + d)
        for y in steps(y0 - d, y1 + d, 4.0):
            stitch(x0 - d, y); stitch(x1 + d, y)
    for x in steps(66.0, 98.0, 2.5):                         # the way back of the supply current
        for y in steps(2.0, 98.0, 2.5):
            stitch(x, y)
    for x in steps(2.0, 66.0, 2.5):                          # around the radio module and the gate circuit, where tracks cut the top
        for y in steps(2.0, 52.0, 2.5):
            stitch(x, y)
    for x in steps(2.5, W - 2.5, 5.0):
        for y in steps(2.5, H - 2.5, 5.0):
            stitch(x, y)


# ---- copper areas: ground on both layers, the isolated ground under the Pico's side, the supply on top
whole = rect(0.6, 0.6, W - 0.6, H - 0.6)
for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
    zone("GND", layer, whole, 0)
    zone("GND_ISO", layer, ISO, 1)
zone("+12V5", pcbnew.F_Cu, V12, 2, 0.5)
zone("VIN", pcbnew.F_Cu, VIN, 2, 0.5)
zone("V12_IN", pcbnew.F_Cu, V12_IN, 2, 0.5)
for x0, y0, x1, y1 in RF:
    zone("", pcbnew.F_Cu, rect(x0 - RF_KEEP, y0 - RF_KEEP, x1 + RF_KEEP, y1 + RF_KEEP), keepout=True)
for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu):             # inside: ground, poured around the signal tracks of In2
    zone("GND", layer, whole, 0)
    zone("GND_ISO", layer, ISO, 1)
    for x0, y0, x1, y1 in RF:                            # and nothing at all under the RF copper
        z = pcbnew.ZONE(board); z.SetLayer(layer)
        o = z.Outline(); o.NewOutline()
        for x, y in rect(x0 - RF_KEEP, y0 - RF_KEEP, x1 + RF_KEEP, y1 + RF_KEEP):
            o.Append(mm(x + OX), mm(y + OY))
        z.SetIsRuleArea(True); z.SetDoNotAllowZoneFills(True); z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(False); z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
        board.Add(z)

# ---- outline
edge = [(0, 0), (W, 0), (W, H), (0, H), (0, 0)]
for a, b in zip(edge, edge[1:]):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetStart(V(*a)); s.SetEnd(V(*b)); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1))
    board.Add(s)


def text(words, x, y, size, layer=pcbnew.F_SilkS, bold=False):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(words); t.SetPosition(V(x, y)); t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size))); t.SetTextThickness(mm(size * (0.2 if bold else 0.14)))
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    board.Add(t)


# ---- name and logo
LOGO_X, LOGO_Y, LOGO_W = 106.0, 78.0, 14.0     # the block of logo and name sits in the middle of the free area
logo = json.load(open(sys.argv[2]))
fp = pcbnew.FOOTPRINT(board)
scale = LOGO_W / logo["width"]
for x0, y, x1 in logo["runs"]:
    s = pcbnew.PCB_SHAPE(fp)
    s.SetShape(pcbnew.SHAPE_T_RECT)
    s.SetStart(pcbnew.VECTOR2I(mm(x0 * scale), mm(y * scale))); s.SetEnd(pcbnew.VECTOR2I(mm(x1 * scale), mm((y + 1) * scale)))
    s.SetLayer(pcbnew.F_SilkS); s.SetWidth(0); s.SetFilled(True)
    fp.Add(s)
fp.SetReference("LOGO"); fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
fp.SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
fp.SetPosition(V(LOGO_X, LOGO_Y))
board.Add(fp)
text("HamBird", LOGO_X + LOGO_W + 2.5, LOGO_Y + 4.0, 3.2, bold=True)
text("CSS transmitter unit 0.9", LOGO_X + LOGO_W + 2.5, LOGO_Y + 8.6, 1.4)
text("hambird.de", LOGO_X + LOGO_W + 2.5, LOGO_Y + 11.4, 1.4)
for words, x, y in (("+", 78.5, 99.0), ("GND", 82.8, 99.0), ("12.5-13.8 V", 88.0, 99.0), ("RF out", 153.0, 68.0), ("USB", 20.5, 98.3),
                    ("ERR", 44.8, 86.5), ("SYNC", 44.8, 84.0), ("TX", 44.8, 81.4), ("BCN", 44.8, 78.9), ("RESET", 36.8, 88.2), ("SETUP", 44.8, 88.2), ("NTC", 4.0, 91.6)):
    text(words, x, y, 1.0)



def freeroute(jar):
    """Hands the board to Freerouting for the signal nets. What is drawn so far (RF, supply, ground stubs) is locked;
    rule areas, taken away again afterwards, keep it off the supply areas, from under the RF lines and the converter."""
    fences = []
    EDGE = float(os.environ.get("HAMBIRD_FR_EDGE", "0.6"))   # Freerouting's result turns on small things: these three can be tried
    via_cost, bottom_cost = os.environ.get("HAMBIRD_FR_VIA", "50"), os.environ.get("HAMBIRD_FR_BOTTOM", "1.0")   # the second: tracks on In2
    def fence(layer, points, vias=False):
        z = pcbnew.ZONE(board); z.SetLayer(layer)
        o = z.Outline(); o.NewOutline()
        for x, y in points:
            o.Append(mm(x + OX), mm(y + OY))
        z.SetIsRuleArea(True); z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(not vias)
        z.SetDoNotAllowZoneFills(False); z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
        board.Add(z); fences.append(z)
    for area in (V12, VIN, V12_IN, rect(U5_X - 5.6, U5_Y - 2.0, U5_X + 5.6, U5_Y + 19.8)):
        fence(pcbnew.F_Cu, area)
    for x0, y0, x1, y1 in RF:
        fence(pcbnew.B_Cu, rect(x0 - RF_KEEP, y0 - RF_KEEP, x1 + RF_KEEP, y1 + RF_KEEP))
    # The bottom takes signal tracks in the digital part only, left of the supply. Freerouting reads a keep-out for
    # tracks as one for vias too, so the two detector lines get their via to the inner layer by hand, below.
    fence(pcbnew.B_Cu, rect(DIGITAL_X, 0, W, H))
    fence(pcbnew.F_Cu, rect(E22_X - 5.6, E22_Y - 9.6, E22_X + 5.6, E22_Y + 9.6))       # the radio module has a ground land underneath: no track under its body
    fence(pcbnew.F_Cu, rect(ANT[0] + 1.5, 0, PIN[0] + 2.5, LINE_Y + RF_KEEP))   # no track across the drive line or under the attenuator
    fence(pcbnew.F_Cu, rect(54.8, 35.8, 57.2, 40.2))                               # nor across the point where the two grounds meet (NT1)
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):             # and 0.6 mm off the board's edge
        for x0, y0, x1, y1 in ((0, 0, W, EDGE), (0, H - EDGE, W, H), (0, 0, EDGE, H), (W - EDGE, 0, W, H)):
            fence(layer, rect(x0, y0, x1, y1))
    nc = board.GetDesignSettings().m_NetSettings.GetDefaultNetclass()
    nc.SetTrackWidth(mm(WIDE_W)); nc.SetClearance(mm(0.2)); nc.SetViaDiameter(mm(0.8)); nc.SetViaDrill(mm(0.4))
    # The logic ground of U7 gets its track down to its area by hand.
    track("/GND_ISO", 65.475, 26.905, 67.6, 26.905, WIDE_W); track("/GND_ISO", 67.6, 26.905, 67.6, 35.0, WIDE_W)
    track("/GND_ISO", 67.6, 35.0, 61.0, 35.0, WIDE_W); track("/GND_ISO", 61.0, 35.0, 61.0, 39.5, WIDE_W)
    grid.block((TOP, BOTTOM), 65.475, 26.5, 68.0, 35.4, 0.45, ids["/GND_ISO"]); grid.block((TOP, BOTTOM), 60.6, 34.6, 68.0, 39.9, 0.45, ids["/GND_ISO"])
    hand_w, hand_v = {}, {}                              # what is drawn by hand here counts when a net is checked for completeness
    def by_hand(name, points, hole=None):
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            track(name, x0, y0, x1, y1, WIDE_W); hand_w.setdefault(name, []).append((TOP, WIDE_W, (x0, y0), (x1, y1)))
            grid.block((TOP,), min(x0, x1) - 0.4, min(y0, y1) - 0.4, max(x0, x1) + 0.4, max(y0, y1) + 0.4, 0.45, ids[name])
        if hole:
            via(name, *hole, 0.8, 0.4); hand_v.setdefault(name, []).append(hole)
            grid.block((TOP, BOTTOM), hole[0] - 0.4, hole[1] - 0.4, hole[0] + 0.4, hole[1] + 0.4, 0.5, ids[name])
            grid.vias[(round(hole[0] / PITCH), round(hole[1] / PITCH))] = ids[name]
    # the gate voltage: from the module's land along the row of C9, D6 and Q1, with a branch down to R7. Drawn here,
    # because the router kept shutting in the small lands of Q1. The inhibit line leaves Q1 between the lands of D6
    # and ends before C9.
    by_hand("/VGG", [(VGG[0], 8.5), (VGG[0], 11.1), (72.8, 11.1), (73.63, 11.93), (73.63, 13.655)])
    by_hand("/VGG", [(60.5, 11.1), (60.5, 17.04)])
    by_hand("/PA_INHIBIT", [(71.755, 12.705), (67.2, 12.705)])
    for name, y in (("/ADC_FWD", 27.9), ("/ADC_REV", 27.9 + COUPLER_LEN + 2 * TAP)):      # from the detector's output resistor to a via
        by_hand(name, [(116.8, y), (113.5, y)], (113.5, y))
    # the two taps of the coupler, drawn alike: from the end of the coupled line at 45 degrees out to the row of its detector
    for name, end, row in (("/CPL_FWD", CPL_Y - COUPLER_LEN / 2, CPL_Y - COUPLER_LEN / 2 - TAP), ("/CPL_REV", CPL_Y + COUPLER_LEN / 2, CPL_Y + COUPLER_LEN / 2 + TAP)):
        x = CPL_X + SIDE
        by_hand(name, [(x, end + (0.4 if row < end else -0.4)), (x, end), (x - TAP, row), (142.5, row)])
    cx, cy = next((pcbnew.ToMM(q.GetPosition().x) - OX, pcbnew.ToMM(q.GetPosition().y) - OY) for q in parts["C7"].Pads() if q.GetNumber() == "2")
    track("/GND_ISO", cx, cy, cx, 28.0, WIDE_W); via("/GND_ISO", cx, 28.0, 0.8, 0.4)     # C7: down into the logic ground, to all its layers
    grid.block((TOP, BOTTOM), cx - 0.4, cy, cx + 0.4, 28.4, 0.45, ids["/GND_ISO"])
    grid.vias[(round(cx / PITCH), round(28.0 / PITCH))] = ids["/GND_ISO"]
    before = {t.m_Uuid.AsString() for t in board.GetTracks()}
    for t in board.GetTracks():
        t.SetLocked(True)
    work = Path(os.environ.get("HAMBIRD_FREEROUTING_DIR", "."))
    dsn, ses = work / "hambird.dsn", work / "hambird.ses"
    ses.unlink(missing_ok=True)
    nc.SetClearance(mm(0.23))                            # Freerouting rounds the outline of a shaped land: it gets a little more to keep
    assert pcbnew.ExportSpecctraDSN(board, str(dsn)), "no DSN file"
    nc.SetClearance(mm(0.2))
    # The radio module's pads lie 1.27 mm apart: tracks of 0.8 mm cannot leave seven neighbours of them at an angle,
    # and Freerouting then leaves some open. The lines to the module get a class of their own, 0.5 mm wide.
    text = dsn.read_text()
    head, tail = text.split("(class kicad_default", 1)
    names, rest = tail.split("(circuit", 1)
    fine = [n for n in names.split() if n.startswith(("/LORA_", "/SPI_")) and os.environ.get("HAMBIRD_FR_FINE")]
    names = " ".join(n for n in names.split() if n not in fine)
    via_line = rest.split("(use_via", 1)[1].split(")", 1)[0]
    dsn.write_text(head + "(class fine " + " ".join(fine) + "\n      (circuit\n        (use_via" + via_line + ")\n      )\n      (rule\n        (width "
                   + str(int(FINE_W * 1000)) + ")\n        (clearance 200)\n      )\n    )\n    (class kicad_default " + names + "\n      (circuit" + rest)
    # Freerouting's result turns on small things: a setting that leaves a net open is followed by the next one, and
    # only a complete result (or the last one) is drawn.
    variants = [(via_cost, bottom_cost), ("30", "1.0"), ("80", "1.5"), ("120", "1.0"), ("20", "2.0"), ("200", "1.2"), ("40", "1.0"), ("60", "1.2"), ("25", "1.5"), ("100", "2.0")]
    turn, dry = 0, True
    while True:
        if dry:
            via_cost, bottom_cost = variants[turn]
            rules = work / "hambird.rules"                       # the bottom is the ground plane: a track there and a via cost a lot
            rules.write_text("""(rules PCB hambird
          (snap_angle fortyfive_degree)
          (autoroute_settings
            (fanout off)
            (autoroute on)
            (postroute on)
            (vias on)
            (via_costs VIA_COST)
            (plane_via_costs 5)
            (start_ripup_costs 100)
            (start_pass_no 1)
            (layer_rule F.Cu
              (active on)
              (preferred_direction horizontal)
              (preferred_direction_trace_costs 1.0)
              (against_preferred_direction_trace_costs 1.0)
            )
            (layer_rule In1.Cu
              (active off)
              (preferred_direction horizontal)
              (preferred_direction_trace_costs 1.0)
              (against_preferred_direction_trace_costs 1.0)
            )
            (layer_rule In2.Cu
              (active on)
              (preferred_direction vertical)
              (preferred_direction_trace_costs BOTTOM_COST)
              (against_preferred_direction_trace_costs BOTTOM_COST)
            )
            (layer_rule B.Cu
              (active on)
              (preferred_direction horizontal)
              (preferred_direction_trace_costs 1.5)
              (against_preferred_direction_trace_costs 1.5)
            )
          )
        )
        """.replace("VIA_COST", via_cost).replace("BOTTOM_COST", bottom_cost))
            subprocess.run(["java", "-jar", jar, "-de", str(dsn), "-do", str(ses), "-dr", str(rules), "-mp", os.environ.get("HAMBIRD_FREEROUTING_PASSES", "100"), "-l", "en", "-dct", "1"],
                           stdout=open(work / "freerouting.log", "w"), stderr=subprocess.STDOUT, check=False)
            assert ses.exists(), "Freerouting gave no session file"
            for z in fences:
                board.Remove(z)
            fences.clear()
            # the session file: per net its wires (paths of points) and vias, in tenths of a micrometre, y upwards
            import re
            routes = ses.read_text()
            routes = routes[routes.index("(network_out"):]
            n_tracks = n_vias = 0
            found = {}
            for block in re.split(r"\(net ", routes)[1:]:
                name = re.match(r'"([^"]*)"|(\S+)', block)
                name = name.group(1) or name.group(2)
                if name in OWN or name in SKIP:                  # those were laid here and only come back unchanged
                    continue
                wires = []
                for layer, width, points in re.findall(r"\(path (\S+) (\d+)\s+([-\d\s]+)\)", block):
                    v = [int(n) / 1e4 for n in points.split()]
                    pts = [(v[k] - OX, -v[k + 1] - OY) for k in range(0, len(v), 2)]
                    wires += [({"F.Cu": TOP, "In2.Cu": INNER}.get(layer, BOTTOM), int(width) / 1e4, a, b) for a, b in zip(pts, pts[1:])]
                holes = [(int(x) / 1e4 - OX, -int(y) / 1e4 - OY) for x, y in re.findall(r"\(via \S+ (-?\d+) (-?\d+)", block)]
                found[name] = (wires, holes)
        left = []
        for name in [n for n in ends if n not in SKIP and n not in OWN]:
            wires, holes = found.get(name, ([], []))
            came = wires, holes
            wires, holes = wires + hand_w.get(name, []), holes + hand_v.get(name, [])
            # does what came back join all pads of the net? Track pieces that touch on a layer are one (an end may lie
            # anywhere on another piece); a via or a drilled pad joins the layers
            group = {}
            def top(k):
                while group.setdefault(k, k) != k:
                    k = group[k]
                return k
            def join(a, b):
                group[top(a)] = top(b)
            def away(p, a, b):                               # distance of a point from a track piece
                dx, dy = b[0] - a[0], b[1] - a[1]
                t = 0 if dx == dy == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
                return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
            for m, (layer, _, a, b) in enumerate(wires):
                top(("w", m))
                for k in range(m):
                    l2, _, c, d = wires[k]
                    if l2 == layer and min(away(a, c, d), away(b, c, d), away(c, a, b), away(d, a, b)) < 0.02:
                        join(("w", m), ("w", k))
            for n_hole, h in enumerate(holes):
                for m, (layer, _, a, b) in enumerate(wires):
                    if away(h, a, b) < 0.02:
                        join(("v", n_hole), ("w", m))
            for n_pad, (ref, pad, cells) in enumerate(ends[name]):
                x0, y0, x1, y1 = box(pad)
                drilled = pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
                top(("pad", n_pad))
                for m, (layer, _, a, b) in enumerate(wires):
                    if (drilled or layer == TOP) and any(x0 - 0.01 <= x <= x1 + 0.01 and y0 - 0.01 <= y <= y1 + 0.01 for x, y in (a, b)):
                        join(("pad", n_pad), ("w", m))
                for n_hole, (x, y) in enumerate(holes):
                    if x0 - 0.01 <= x <= x1 + 0.01 and y0 - 0.01 <= y <= y1 + 0.01:
                        join(("pad", n_pad), ("v", n_hole))
            for n_pad, (ref, pad, cells) in enumerate(ends[name]):      # lands of one part that lie on each other are one (the coupler)
                for k in range(n_pad):
                    a, b = box(pad), box(ends[name][k][1])
                    if ends[name][k][0] == ref and a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]:
                        join(("pad", n_pad), ("pad", k))
            if name != "/GND_ISO" and len({top(("pad", k)) for k in range(len(ends[name]))}) > 1:   # the logic ground has its copper areas
                left.append(name)                            # not complete: the router here lays this net anew
                continue
            if dry:
                continue
            wires, holes = came
            for side, width, (x0, y0), (x1, y1) in wires:
                track(name, x0, y0, x1, y1, width, side)
                n = max(1, int(max(abs(x1 - x0), abs(y1 - y0)) / 0.3))
                for k in range(n + 1):
                    x, y = x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n
                    grid.block((BOTTOM,) if side == INNER else (side,), x, y, x, y, width / 2 + 0.35)   # a track inside bars the cell below it: no via there
                n_tracks += 1
            for x, y in holes:
                if name == "/GND_ISO" and not inside(ISO, x, y):     # a via to a plane that is not there
                    continue
                via(name, x, y, 0.8, 0.4)
                grid.block((TOP, BOTTOM), x - 0.4, y - 0.4, x + 0.4, y + 0.4, 0.5)
                grid.vias[(round(x / PITCH), round(y / PITCH))] = WALL
                n_vias += 1
        if not dry:
            break
        print(f"Freerouting, via cost {via_cost}, inner layer cost {bottom_cost}: open", left or "nothing")
        if not left or turn == len(variants) - 1:
            dry = False
        else:
            turn += 1
    owner.clear(); via_owner.clear()                     # what lies now stays: nothing is taken up again
    for name in left:
        connect(name, ends[name])
        for item in laid.get(name, []):
            if item[0] == "track":
                track(item[1], *item[3:], TRACK, item[2])   # narrow: a net that lands here is named in the output
            else:
                via(item[1], item[2], item[3])
    print("Freerouting left to the router here:", left or "nothing", "- still open:", {n: failed[n] for n in left if n in failed} or "nothing")
    return n_tracks, n_vias


if FREEROUTING:
    fr_tracks, fr_vias = freeroute(FREEROUTING)
    via_count += fr_vias
    print(f"Freerouting: {fr_tracks} track pieces, {fr_vias} vias")
stitch_all()
iso_vias = 0
for x in steps(3.2, 62.0, 1.27):                          # the logic ground: its two layers joined as well
    for y in steps(27.4, 96.6, 1.27):
        ix, iy = round(x / PITCH), round(y / PITCH)
        if all(inside(ISO, x + dx, y + dy) for dx in (-1.0, 0, 1.0) for dy in (-1.0, 0, 1.0)) \
                and all(grid.cell[layer][iy + dy][ix + dx] == 0 for layer in (TOP, BOTTOM) for dx in (-1, 0, 1) for dy in (-1, 0, 1)) \
                and not any((ix + dx, iy + dy) in grid.vias for dx in range(-4, 5) for dy in range(-4, 5)):
            grid.vias[(ix, iy)] = ids["/GND_ISO"]
            via("/GND_ISO", *grid.xy(ix, iy), 0.8, 0.4)
            iso_vias += 1
print(iso_vias, "vias in the logic ground")
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
# A piece of the logic ground on an outer layer that no via and no drilled pad reaches hangs in the air (tracks on
# the inner layer can leave no room for a via under it): such a piece is taken away with a rule area of its shape.
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
anchors = [v.GetPosition() for v in board.GetTracks() if v.Type() == pcbnew.PCB_VIA_T and v.GetNetname() == "/GND_ISO"]
anchors += [q.GetPosition() for f in board.GetFootprints() for q in f.Pads() if q.GetNetname() == "/GND_ISO"]
lonely = []
for z in list(board.Zones()):
    if z.GetIsRuleArea() or z.GetNetname() != "/GND_ISO":
        continue
    polys = z.GetFilledPolysList(z.GetLayer())
    for k in range(polys.OutlineCount()):
        o = polys.Outline(k)
        if not any(o.PointInside(pcbnew.VECTOR2I(a.x, a.y)) for a in anchors):
            lonely.append((z.GetLayer(), [(o.CPoint(m).x, o.CPoint(m).y) for m in range(o.PointCount())]))
for layer, points in lonely:
    z = pcbnew.ZONE(board); z.SetLayer(layer)
    o = z.Outline(); o.NewOutline()
    for x, y in points:
        o.Append(x, y)
    o.Inflate(mm(0.05), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, mm(0.01))
    z.SetIsRuleArea(True); z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowTracks(False); z.SetDoNotAllowVias(False); z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    board.Add(z)
print(len(lonely), "pieces of logic ground without a via taken away")
pcbnew.SaveBoard(str(OUT), board)
print(f"{len(parts)} footprints, {tracks_drawn} track pieces, {via_count} signal vias, {stitches} ground vias")
print("not routed:", unrouted or "nothing")

if len(sys.argv) > 3:                                    # a look at the router's grid: x0 y0 x1 y1 in mm
    x0, y0, x1, y1 = map(float, sys.argv[3:7])
    names = {v: k for k, v in ids.items()}
    seen = {}
    for layer in (TOP, BOTTOM):
        print("top" if layer == TOP else "bottom")
        for iy in range(int(y0 / PITCH), int(y1 / PITCH) + 1):
            row = ""
            for ix in range(int(x0 / PITCH), int(x1 / PITCH) + 1):
                c = grid.cell[layer][iy][ix]
                row += "." if c == 0 else "#" if c == WALL else seen.setdefault(c, chr(97 + len(seen) % 26))
            print(f"{iy * PITCH:6.2f} {row}")
    print({v: names.get(k, '-') for k, v in seen.items()})
