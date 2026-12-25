#!/usr/bin/env python3
"""Writes a KiCad schematic from a netlist given in Python. Used by gen_receiver.py and gen_transmitter.py.

All connections run through net labels on short stubs, so the schematic can be checked by
machine: ERC, and a comparison of the exported netlist with the nets intended here (check.py).
The generator comes from the cybersnip project.
"""
import json, math, os, re, uuid

SYMDIR = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols/"
HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "hambird"     # set by start()
NS = uuid.UUID("4a3b1d00-0000-4000-8000-000000000001")
_n = [0]
def uid(tag=""):
    _n[0] += 1
    return str(uuid.uuid5(NS, f"{tag}-{_n[0]}"))
ROOT = str(uuid.uuid5(NS, "root"))
POWER = {"GND"}     # nets drawn as power symbols; start() adds more

# ---------------------------------------------------------------- lib symbols
def block(txt, name):
    i = txt.find('(symbol "%s"' % name)
    if i < 0:
        raise KeyError(name)
    d = 0
    for j in range(i, len(txt)):
        if txt[j] == "(":
            d += 1
        elif txt[j] == ")":
            d -= 1
            if d == 0:
                return txt[i:j + 1]

_cache = {}
def libsym(lib_id):
    if lib_id in _cache:
        return _cache[lib_id]
    lib, name = lib_id.split(":")
    if lib == "hambird":
        b = PROJECT_SYMS[name]
    else:
        t = open(SYMDIR + lib + ".kicad_sym").read()
        b = block(t, name)
        m = re.search(r'\(extends "([^"]+)"\)', b)
        if m:
            parent = m.group(1)
            pb = block(t, parent)
            pb = pb.replace('(symbol "%s_' % parent, '(symbol "%s_' % name)
            pb = pb.replace('(symbol "%s"' % parent, '(symbol "%s"' % name, 1)
            pb = re.sub(r'\(property "Value" "[^"]*"', '(property "Value" "%s"' % name, pb, count=1)
            # the derived symbol overrides properties of its parent
            for k, v in re.findall(r'\(property "([^"]+)" "([^"]*)"', b):
                pb, n = re.subn(r'\(property "%s" "[^"]*"' % re.escape(k), lambda _m: '(property "%s" "%s"' % (k, v), pb, count=1)
            b = pb
    pins = {}
    for at_x, at_y, ang, num in re.findall(
            r'\(pin \w+ \w+\s*\(at ([-\d.]+) ([-\d.]+) (\d+)\)\s*\(length [\d.]+\)(?:\s*\(hide yes\))?\s*\(name "[^"]*".*?\(number "([^"]*)"',
            b, re.S):
        pins[num] = (float(at_x), float(at_y), int(ang))
    emb = b.replace('(symbol "%s"' % name, '(symbol "%s"' % lib_id, 1)
    _cache[lib_id] = (emb, pins)
    return _cache[lib_id]


def _pin(kind, num, name, x, y, ang):
    return (f'(pin {kind} line (at {x} {y} {ang}) (length 2.54) '
            f'(name "{name}" (effects (font (size 1.27 1.27)))) '
            f'(number "{num}" (effects (font (size 1.27 1.27)))))')

def make_box(name, ref, description, left, right, bottom=(), half=10.16, numbers=True):
    """Rectangular symbol; left/right/bottom: lists of (number, name, electrical type)."""
    rows = max(len(left), len(right), 3 if bottom else 1)
    top = round(2.54 * (rows - 1) / 2, 2)
    p = []
    for i, (num, pname, kind) in enumerate(left):
        p.append(_pin(kind, num, pname, -half - 2.54, round(top - 2.54 * i, 2), 0))
    for i, (num, pname, kind) in enumerate(right):
        p.append(_pin(kind, num, pname, half + 2.54, round(top - 2.54 * i, 2), 180))
    for i, (num, pname, kind) in enumerate(bottom):
        p.append(_pin(kind, num, pname, round(2.54 * (i - (len(bottom) - 1) / 2), 2), -top - 5.08, 90))
    PROJECT_SYMS[name] = sym = (f'(symbol "{name}"{"" if numbers else " (pin_numbers (hide yes))"} (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)\n'
            f'(property "Reference" "{ref}" (at {-half} {top + 3.81} 0) (effects (font (size 1.27 1.27)) (justify left)))\n'
            f'(property "Value" "{name}" (at {half} {top + 3.81} 0) (effects (font (size 1.27 1.27)) (justify right)))\n'
            '(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
            '(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
            f'(property "Description" "{description}" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
            f'(symbol "{name}_0_1" (rectangle (start {-half} {top + 2.54}) (end {half} {-top - 2.54}) (stroke (width 0.254) (type default)) (fill (type background))))\n'
            f'(symbol "{name}_1_1"\n' + "\n".join(p) + '))')
    return sym

P, B, I, O = "passive", "bidirectional", "input", "output"
PROJECT_SYMS = {}

# ---------------------------------------------------------------- primitives
items = []
used_libs = []
pwr_n = [0]

def rot(x, y, r):
    """Rotate screen coordinates (y down) counter-clockwise."""
    c, s = round(math.cos(math.radians(r))), round(math.sin(math.radians(r)))
    return (x * c + y * s, -x * s + y * c)

def f(v):
    return ("%.4f" % v).rstrip("0").rstrip(".")

def wire(x1, y1, x2, y2):
    items.append(f'(wire (pts (xy {f(x1)} {f(y1)}) (xy {f(x2)} {f(y2)})) (stroke (width 0) (type default)) (uuid "{uid("w")}"))')

def label(net, x, y, d):
    ang, just = {(1, 0): (0, "left"), (-1, 0): (180, "right"), (0, -1): (90, "left"), (0, 1): (270, "right")}[d]
    items.append(f'(label "{net}" (at {f(x)} {f(y)} {ang}) (effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid "{uid("l")}"))')

def noconn(x, y):
    items.append(f'(no_connect (at {f(x)} {f(y)}) (uuid "{uid("nc")}"))')

def text(s, x, y, size=1.5, bold=False):
    s = s.replace("\n", "\\n").replace('"', "'")
    b = " (bold yes)" if bold else ""
    items.append(f'(text "{s}" (exclude_from_sim no) (at {f(x)} {f(y)} 0) (effects (font (size {size} {size}){b}) (justify left top)) (uuid "{uid("t")}"))')

def box(x1, y1, x2, y2, title):
    items.append(f'(rectangle (start {x1} {y1}) (end {x2} {y2}) (stroke (width 0.2) (type dash)) (fill (type none)) (uuid "{uid("b")}"))')
    text(title, x1 + 2, y1 + 2, 2.2, True)

def instance(lib_id, ref, value, x, y, r=0, footprint="", props_at=None, hide_ref=False, extra=None, dnp=False):
    emb, pins = libsym(lib_id)
    if lib_id not in used_libs:
        used_libs.append(lib_id)
    rx, ry, vx, vy = props_at or (x + 2.54, y - 1.27, x + 2.54, y + 1.27)
    hr = " (hide yes)" if hide_ref else ""
    fa = 0
    s = [f'(symbol (lib_id "{lib_id}") (at {f(x)} {f(y)} {r}) (unit 1) (exclude_from_sim no) (in_bom {"no" if "TestPoint" in lib_id else "yes"}) (on_board yes) (dnp {"yes" if dnp else "no"}) (uuid "{uid("s")}")',
         f'(property "Reference" "{ref}" (at {f(rx)} {f(ry)} {fa}) (effects (font (size 1.27 1.27)) (justify left){hr}))',
         f'(property "Value" "{value}" (at {f(vx)} {f(vy)} {fa}) (effects (font (size 1.27 1.27)) (justify left)))',
         f'(property "Footprint" "{footprint}" (at {f(x)} {f(y)} 0) (effects (font (size 1.27 1.27)) (hide yes)))']
    for k, v in (extra or {}).items():
        s.append(f'(property "{k}" "{v}" (at {f(x)} {f(y)} 0) (effects (font (size 1.27 1.27)) (hide yes)))')
    for num in pins:
        s.append(f'(pin "{num}" (uuid "{uid("p")}"))')
    s.append(f'(instances (project "{NAME}" (path "/{ROOT}" (reference "{ref}") (unit 1)))))')
    items.append("\n".join(s))
    return pins

def power(net, x, y, d):
    """Power symbol at x, y; d = direction it points to."""
    pwr_n[0] += 1
    base = (0, 1) if net == "GND" else (0, -1)
    r = next(a for a in (0, 90, 180, 270) if tuple(round(v) for v in rot(base[0], base[1], a)) == d)
    lx, ly = x + d[0] * 4.5 - (2.5 if d[0] == 0 else (0 if d[0] > 0 else 5)), y + d[1] * 5.2
    instance("power:" + net, f"#PWR{pwr_n[0]:03d}", net, x, y, r, props_at=(x, y, lx, ly), hide_ref=True)

netmap = {}  # (ref, pin) -> net, for the check against the exported netlist

def snap(v):
    return round(round(v / 2.54) * 2.54, 2)

def part(lib_id, ref, value, x, y, nets, r=0, stub=2.54, stubs=None, **kw):
    x, y = snap(x), snap(y)
    pins = instance(lib_id, ref, value, x, y, r, **kw)
    for num, (px, py, ang) in pins.items():
        net = nets.get(num, "NC")
        ex, ey = rot(px, -py, r)
        ex, ey = x + ex, y + ey
        a = math.radians(ang)
        dx, dy = rot(-round(math.cos(a)), round(math.sin(a)), r)
        d = (round(dx), round(dy))
        if net == "NC":
            noconn(ex, ey)
            continue
        netmap[(ref, num)] = net
        st = (stubs or {}).get(num, stub)
        sx, sy = ex + d[0] * st, ey + d[1] * st
        wire(ex, ey, sx, sy)
        if net in POWER:
            power(net, sx, sy, d)
        else:
            label(net, sx, sy, d)
    missing = set(nets) - set(pins)
    assert not missing, (ref, missing)


def flag(net, x, y):
    """PWR_FLAG on a labelled net: tells the ERC that the net is driven."""
    flag.n += 1
    x, y = snap(x), snap(y)
    instance("power:PWR_FLAG", f"#FLG{flag.n:03d}", "PWR_FLAG", x, y, 0, props_at=(x, y, x - 4, y - 5.5), hide_ref=True)
    wire(x, y, x, y + 2.54)
    if net in POWER:
        power(net, x, y + 2.54, (0, 1))
    else:
        label(net, x, y + 2.54, (0, 1))
flag.n = 0

R, C, L = "Device:R", "Device:C", "Device:L"
FP_R, FP_C = "Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric"
FP_C6, FP_D = "Capacitor_SMD:C_0603_1608Metric", "Diode_SMD:D_SOD-123"
def cap(ref, value, x, y, a, b="GND", fp=FP_C, **kw):
    part(C, ref, value, x, y, {"1": a, "2": b}, footprint=fp, **kw)
def res(ref, value, x, y, a, b, **kw):
    part(R, ref, value, x, y, {"1": a, "2": b}, footprint=FP_R, **kw)


def start(name, power=()):
    global NAME
    NAME = name
    POWER.update(power)

def finish(title, rev, comment):
    """Writes <NAME>.kicad_sch, the nets intended, and the project files."""
    libs = "\n".join(libsym(l)[0] for l in used_libs)
    doc = f"""(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") (uuid "{ROOT}") (paper "A3")
(title_block (title "{title}") (date "2026-12-20") (rev "{rev}") (company "DJ0SH - hambird.de") (comment 1 "{comment}") (comment 2 "Not built. Licence: CERN-OHL-P v2"))
(lib_symbols
{libs}
)
{chr(10).join(items)}
(sheet_instances (path "/" (page "1")))
(embedded_fonts no)
)
"""
    d = os.path.join(HERE, NAME)
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, NAME + ".kicad_sch")
    open(out, "w").write(doc)
    json.dump({f"{r}.{p}": n for (r, p), n in netmap.items()}, open(os.path.join(d, "expected_nets.json"), "w"), indent=1, sort_keys=True)
    # Project library and project files, so that KiCad knows the project symbols
    open(os.path.join(d, "hambird.kicad_sym"), "w").write(
        '(kicad_symbol_lib (version 20241209) (generator "hambird") (generator_version "9.0")\n' + "\n".join(PROJECT_SYMS.values()) + "\n)\n")
    open(os.path.join(d, "sym-lib-table"), "w").write(
        '(sym_lib_table\n  (version 7)\n  (lib (name "hambird")(type "KiCad")(uri "${KIPRJMOD}/hambird.kicad_sym")(options "")(descr "HamBird project symbols"))\n)\n')
    pro = os.path.join(d, NAME + ".kicad_pro")
    if not os.path.exists(pro):
        open(pro, "w").write('{\n  "meta": {"filename": "%s.kicad_pro", "version": 3},\n  "sheets": [],\n  "text_variables": {}\n}\n' % NAME)
    print("written:", out, len(netmap), "pins")
