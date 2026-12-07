import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "thai-dev-utils" / "scripts"))

import thai_dev_cli  # noqa: E402


class TestThaiDevKit(unittest.TestCase):
    def test_crc16_ccitt_false_standard_vector(self) -> None:
        self.assertEqual(thai_dev_cli.crc16_ccitt_false(b"123456789"), 0x29B1)

    def test_promptpay_static_dynamic_and_tamper_detection(self) -> None:
        static_qr = thai_dev_cli.generate_promptpay_payload("080-000-0000")
        res_static = thai_dev_cli.verify_promptpay_payload(static_qr)
        self.assertTrue(res_static["valid"], res_static)
        self.assertEqual(res_static["parsed"]["initiation_method"], "static")
        self.assertEqual(res_static["parsed"]["target"], "0800000000")

        dyn_qr = thai_dev_cli.generate_promptpay_payload("0800000000", amount=150.5)
        res_dyn = thai_dev_cli.verify_promptpay_payload(dyn_qr)
        self.assertTrue(res_dyn["valid"], res_dyn)
        self.assertEqual(res_dyn["parsed"]["amount"], "150.50")

        tampered = dyn_qr[:-1] + ("0" if dyn_qr[-1] != "0" else "1")
        res_bad = thai_dev_cli.verify_promptpay_payload(tampered)
        self.assertFalse(res_bad["valid"])
        self.assertTrue(any("CRC mismatch" in e for e in res_bad["errors"]))

    def test_thai_id_checksum_and_synthetic_helper(self) -> None:
        self.assertTrue(thai_dev_cli.verify_thai_id("1234567890121"))
        self.assertTrue(thai_dev_cli.verify_thai_id("1-2345-67890-12-1"))
        self.assertFalse(thai_dev_cli.verify_thai_id("1234567890124"))
        self.assertFalse(thai_dev_cli.verify_thai_id("12345"))

        synth = thai_dev_cli.generate_synthetic_thai_id("110000000000")
        self.assertEqual(len(synth), 13)
        self.assertTrue(thai_dev_cli.verify_thai_id(synth))

    def test_be_ce_date_conversion_and_leap_year_guard(self) -> None:
        self.assertEqual(thai_dev_cli.be_to_ce_date("2567-02-29"), "2024-02-29")
        self.assertEqual(thai_dev_cli.ce_to_be_date("29/02/2024"), "29/02/2567")

        with self.assertRaises(ValueError):
            thai_dev_cli.be_to_ce_date("2568-02-29")
        with self.assertRaises(ValueError):
            thai_dev_cli.be_to_ce_date("2025-01-01")
        with self.assertRaises(ValueError):
            thai_dev_cli.ce_to_be_date("2568-01-01")

    def test_line_flex_validation(self) -> None:
        valid_flex = {
            "type": "flex",
            "altText": "Receipt Notification",
            "contents": {
                "type": "bubble",
                "body": {
                    "type": "box",
                    "layout": "vertical",
                    "contents": [
                        {"type": "text", "text": "Order #1024", "weight": "bold"},
                        {
                            "type": "button",
                            "action": {
                                "type": "uri",
                                "label": "View",
                                "uri": "https://example.com/orders/1024",
                            },
                        },
                    ],
                },
            },
        }
        self.assertEqual(thai_dev_cli.validate_line_flex(valid_flex), [])

        bad_flex = {
            "type": "flex",
            "altText": "",
            "contents": {
                "type": "bubble",
                "body": {
                    "type": "box",
                    "layout": "grid",
                    "children": [{"type": "text", "text": "Wrong key"}],
                },
            },
        }
        errors = thai_dev_cli.validate_line_flex(bad_flex)
        self.assertGreaterEqual(len(errors), 3)
        self.assertTrue(any("children" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
