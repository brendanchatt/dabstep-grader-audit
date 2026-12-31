"""Independent comparator unit tests (no dataset/network/inference)."""
import tempfile
import unittest
from pathlib import Path

from audit import checked_bytes, inspect_mutations, parse_plain_decimal, strict_scalar_match


class StrictScalarTests(unittest.TestCase):
    def test_positive_and_negative_references(self):
        for value in ("0.123", "-0.94810300000017", "+12", "-.2", "0"):
            with self.subTest(value=value):
                self.assertTrue(strict_scalar_match(value, value))

    def test_sign_reversed_rejected(self):
        for reference, mutated in (("0.123", "-0.123"), ("-12.34", "12.34"), ("0.00000001", "-0.00000001")):
            with self.subTest(reference=reference):
                self.assertFalse(strict_scalar_match(reference, mutated))

    def test_different_magnitude_rejected(self):
        self.assertFalse(strict_scalar_match("1.20", "1.21"))
        self.assertFalse(strict_scalar_match("0.123456", "0.123455"))
        self.assertFalse(strict_scalar_match("0.123", "10.123"))

    def test_numeric_equality_not_text_format(self):
        self.assertTrue(strict_scalar_match("1.20", "1.2"))
        self.assertTrue(strict_scalar_match(" -1.2 ", "-1.20"))
        self.assertTrue(strict_scalar_match("0", "-0"))

    def test_non_plain_text_rejected(self):
        for value in ("", "1,000", "1e2", "NaN", "Infinity", "−1.2", "USD 1.2", "1.2 euros", "[1.2]", "$1.2", "1.2%", "1.2\n1.2"):
            with self.subTest(value=value):
                self.assertIsNone(parse_plain_decimal(value))
                self.assertFalse(strict_scalar_match("1.2", value))

    def test_tampered_source_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "scorer.py"
            p.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                checked_bytes(p, "0" * 64)

    def test_zero_reference_is_not_sign_flip_case(self):
        with self.assertRaises(ValueError):
            inspect_mutations("synthetic", "0", lambda *_: True)


if __name__ == "__main__":
    unittest.main()
