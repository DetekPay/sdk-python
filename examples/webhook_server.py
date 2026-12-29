import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

from detekpay import DetekPay, DetekPayError, parse_webhook

detekpay = DetekPay(os.environ["DETEKPAY_API_KEY"])
orders = {}
seen_event_ids = set()


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body):
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path == "/checkout":
            data = json.loads(raw or b"{}")
            invoice = detekpay.create_invoice(int(data["amount"]), "https://website-kamu.example/webhook/detekpay")
            orders[invoice["invoice_id"]] = {
                "order_id": data.get("order_id"),
                "amount": invoice["amount"],
                "webhook_secret": invoice["webhook_secret"],
                "paid": False,
            }
            return self.reply(200, {
                "invoice_id": invoice["invoice_id"],
                "amount": invoice["amount"],
                "qris": invoice["qris"],
                "expires_at": invoice["expires_at"],
            })
        if self.path == "/webhook/detekpay":
            payload = json.loads(raw or b"{}")
            order = orders.get(payload.get("invoice_id") or "")
            if order is None:
                return self.reply(404, {"ok": False, "error": "order not found"})
            try:
                event = parse_webhook(
                    raw,
                    self.headers.get("X-DetekPay-Signature"),
                    order["webhook_secret"],
                    timestamp_header=self.headers.get("X-DetekPay-Timestamp"),
                    signature_v2_header=self.headers.get("X-DetekPay-Signature-V2"),
                )
            except DetekPayError as error:
                return self.reply(error.status or 400, {"ok": False, "error": str(error)})
            if event.get("event_id") and event["event_id"] in seen_event_ids:
                return self.reply(200, {"ok": True})
            if event.get("event_id"):
                seen_event_ids.add(event["event_id"])
            if event["type"] == "payment.confirmed":
                if event["amount"] != order["amount"]:
                    return self.reply(409, {"ok": False, "error": "amount mismatch"})
                if not order["paid"]:
                    order["paid"] = True
                    print("Pembayaran terkonfirmasi untuk order", order["order_id"], "via", event["issuer"] or "-")
            return self.reply(200, {"ok": True})
        return self.reply(404, {"ok": False, "error": "not found"})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 3000), Handler).serve_forever()
