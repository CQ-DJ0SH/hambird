import unittest
from pathlib import Path

from hambird_server import register


class Register(unittest.TestCase):
    def test_entries_keep_call_sign_class_and_name_but_no_address(self):
        text = ("DA0A, A, Funkclub Beispiel e.V., Musterweg 1, 12345 Berlin DA0AA, A, Erika Mustermann; Haupt-\n"
                "str. 5, 10115 Berlin DB1XY, E, Max Muster Seite 3")
        self.assertEqual(register.entries(text), {"DA0A": ("A", "Funkclub Beispiel e.V."),
                                                  "DA0AA": ("A", "Erika Mustermann"), "DB1XY": ("E", "Max Muster")})

    def test_a_double_name_broken_at_a_column_is_joined(self):
        self.assertEqual(register.name_of("Hans- Peter Muster; Weg 1, 12345 Ort"), "Hans-Peter Muster")

    def test_only_https_is_fetched(self):
        with self.assertRaises(ValueError):
            register.fetch("http://example.org/list.pdf", "/dev/null")

    def test_the_fcc_dump_gives_the_active_licences_with_class_and_name(self):
        import os, tempfile, zipfile
        with tempfile.TemporaryDirectory() as d:
            src, cache = os.path.join(d, "l_amat.zip"), os.path.join(d, "fcc.txt")
            hd = ["HD|1|||%s|%s" % (c, st) for c, st in [("W1AW", "A"), ("K1OLD", "E")] + [("N%dAAA" % i, "A") for i in range(1000)]]
            with zipfile.ZipFile(src, "w") as z:
                z.writestr("HD.dat", "\r\n".join(hd))
                z.writestr("AM.dat", "AM|1|||W1AW|E\r\nAM|1|||K1OLD|T")
                z.writestr("EN.dat", "EN|1|||W1AW|L||ARRL HQ OPERATORS CLUB||||\r\nEN|1|||N0AAA|L|||JOHN|Q|MCDONALD|JR|||1 MAIN ST")
            self.assertEqual(register.main(src, cache), 1001)
            text = Path(cache).read_text(encoding="utf-8")
            lines = dict(l.split("\t", 1) for l in text.splitlines())
            self.assertEqual(lines["W1AW"], "E\tArrl Hq Operators Club")
            self.assertEqual(lines["N0AAA"], "\tJohn McDonald")
            self.assertNotIn("K1OLD", lines)
            self.assertNotIn("MAIN", text.upper())

    def test_the_region_decides_what_is_fetched(self):
        self.assertEqual(register.region_of("US"), "us")
        self.assertEqual(register.region_of("xx"), "de")
        self.assertTrue(register.SOURCES["us"][0].endswith("l_amat.zip"))

if __name__ == "__main__":
    unittest.main()
