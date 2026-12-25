import unittest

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


if __name__ == "__main__":
    unittest.main()
