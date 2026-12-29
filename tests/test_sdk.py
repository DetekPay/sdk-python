import hashlib
import hmac
import json
import unittest

from detekpay import DetekPay, DetekPayError, parse_webhook, verify_signature, verify_signature_v2


class CreateInvoiceTest(unittest.TestCase):
    def test_sends_key_and_maps_response(self):
        seen = {}

        def transport(method, url, headers, payload):
            seen.update(method=method, url=url, headers=headers, payload=json.loads(payload))
            return 200, json.dumps({
                "invoice_id": "inv_123",
                "amount": 15022,
                "base_amount": 15000,
                "unique_code": 22,
                "qris": "000201010212",
                "expires_at": "2026-12-17T17:00:00+07:00",
                "webhook_secret": "secret-abc",
            }).encode("utf-8")

        client = DetekPay("dp_test", transport=transport)
        invoice = client.create_invoice(15000, "https://example.com/hook")
        self.assertEqual(seen["url"], "https://detekpay.com/api/payments")
        self.assertEqual(seen["headers"]["X-API-Key"], "dp_test")
        self.assertEqual(seen["payload"], {"amount": 15000, "webhook_url": "https://example.com/hook"})
        self.assertEqual(invoice["invoice_id"], "inv_123")
        self.assertEqual(invoice["amount"], 15022)
        self.assertEqual(invoice["webhook_secret"], "secret-abc")

    def test_rejects_out_of_range_amount(self):
        client = DetekPay("dp_test", transport=lambda *a: (200, b"{}"))
        with self.assertRaises(DetekPayError):
            client.create_invoice(99)
        with self.assertRaises(DetekPayError):
            client.create_invoice(10000000)

    def test_api_error_surfaces_message(self):
        client = DetekPay("dp_bad", transport=lambda *a: (401, b'{"error": "invalid api key"}'))
        with self.assertRaises(DetekPayError) as caught:
            client.key_info()
        self.assertEqual(caught.exception.status, 401)
        self.assertEqual(str(caught.exception), "invalid api key")


class WebhookTest(unittest.TestCase):
    def setUp(self):
        self.body = json.dumps({
            "event": "payment.confirmed",
            "invoice_id": "inv_1",
            "amount": 15022,
            "issuer": "DANA",
        })
        self.signature = hmac.new(b"secret-abc", self.body.encode("utf-8"), hashlib.sha256).hexdigest()

    def test_verify_signature(self):
        self.assertTrue(verify_signature(self.body, self.signature, "secret-abc"))
        self.assertTrue(verify_signature(self.body, "sha256=" + self.signature, "secret-abc"))
        self.assertFalse(verify_signature(self.body.replace("15022", "100"), self.signature, "secret-abc"))
        self.assertFalse(verify_signature(self.body, self.signature, "wrong"))

    def test_parse_event(self):
        event = parse_webhook(self.body, self.signature, "secret-abc")
        self.assertEqual(event["type"], "payment.confirmed")
        self.assertEqual(event["invoice_id"], "inv_1")
        self.assertEqual(event["issuer"], "DANA")

    def test_parse_bad_signature(self):
        with self.assertRaises(DetekPayError) as caught:
            parse_webhook(self.body, "deadbeef", "secret-abc")
        self.assertEqual(caught.exception.status, 401)

    def test_webhook_v2(self):
        now = 1767000000
        body = json.dumps({"event": "payment.confirmed", "event_id": "evt_1", "timestamp": now, "invoice_id": "inv_1", "amount": 15022, "issuer": "DANA"})
        sig_v1 = hmac.new(b"secret-abc", body.encode("utf-8"), hashlib.sha256).hexdigest()
        sig_v2 = hmac.new(b"secret-abc", f"{now}.{body}".encode("utf-8"), hashlib.sha256).hexdigest()
        self.assertTrue(verify_signature_v2(body, str(now), sig_v2, "secret-abc", now=now))
        self.assertTrue(verify_signature_v2(body, str(now), "sha256=" + sig_v2, "secret-abc", now=now))
        self.assertFalse(verify_signature_v2(body, str(now - 301), sig_v2, "secret-abc", now=now))
        self.assertFalse(verify_signature_v2(body, str(now), "deadbeef", "secret-abc", now=now))
        event = parse_webhook(body, sig_v1, "secret-abc", timestamp_header=str(now), signature_v2_header=sig_v2, now=now)
        self.assertEqual(event["event_id"], "evt_1")
        self.assertEqual(event["timestamp"], now)
        with self.assertRaises(DetekPayError):
            parse_webhook(body, sig_v1, "secret-abc", timestamp_header=str(now), signature_v2_header="deadbeef", now=now)
        self.assertEqual(parse_webhook(body, sig_v1, "secret-abc")["type"], "payment.confirmed")
        expired_body = json.dumps({"event": "payment.expired", "event_id": "evt_2", "timestamp": now, "invoice_id": "inv_2", "amount": 10000})
        expired_sig = hmac.new(b"secret-abc", f"{now}.{expired_body}".encode("utf-8"), hashlib.sha256).hexdigest()
        expired = parse_webhook(expired_body, None, "secret-abc", timestamp_header=str(now), signature_v2_header=expired_sig, now=now)
        self.assertEqual(expired["type"], "payment.expired")
        self.assertEqual(expired["event_id"], "evt_2")

    def test_parse_test_event(self):
        event = parse_webhook(json.dumps({"is_test": True}), None, "secret-abc")
        self.assertEqual(event["type"], "test")


if __name__ == "__main__":
    unittest.main()
