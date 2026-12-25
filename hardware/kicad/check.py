#!/usr/bin/env python3
"""Checks the schematic: ERC, and every pin on the net the generator intended.

Usage:  python3 check.py hambird-receiver     (after gen_receiver.py; likewise hambird-transmitter)"""
import json, os, re, subprocess, sys, tempfile
NAME = sys.argv[1] if len(sys.argv) > 1 else "hambird-receiver"
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), NAME)
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
SCH = os.path.join(HERE, NAME + ".kicad_sch")
subprocess.run([CLI, "sch", "erc", "--severity-all", "-o", os.path.join(HERE, "erc.rpt"), SCH], capture_output=True)
violations = len(re.findall(r"^\[", open(os.path.join(HERE, "erc.rpt")).read(), re.M))
with tempfile.TemporaryDirectory() as tmp:
    net = os.path.join(tmp, "n.net")
    subprocess.run([CLI, "sch", "export", "netlist", "-o", net, SCH], capture_output=True, check=True)
    txt = open(net).read()
found = {}
for name, body in re.findall(r'\(net\s*\(code "?\d+"?\)\s*\(name "([^"]*)"\)(.*?)(?=\(net\s*\(code|\Z)', txt, re.S):
    for ref, pin in re.findall(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', body):
        if not name.startswith("unconnected-"):
            found[f"{ref}.{pin}"] = name.lstrip("/")
expected = json.load(open(os.path.join(HERE, "expected_nets.json")))
wrong = {k: (v, found.get(k)) for k, v in expected.items() if found.get(k) != v}
extra = sorted(k for k in found if k not in expected and not k.startswith("#"))
print(f"{NAME}: ERC violations: {violations}; pins checked: {len(expected)}; wrong: {len(wrong)}; connected but not expected: {len(extra)}")
for k, v in wrong.items(): print("  ", k, "expected", v[0], "found", v[1])
for k in extra: print("  ", k, found[k])
sys.exit(1 if violations or wrong or extra else 0)
