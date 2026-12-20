import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .errors import DetekPayError

DEFAULT_BASE_URL = "https://detekpay.com"


class DetekPay:
    def __init__(self, api_key, base_url=DEFAULT_BASE_URL, timeout=30, transport=None):
        if not api_key:
            raise DetekPayError("API key is required")
        self.api_key = str(api_key)
        self.base_url = str(base_url).rstrip("/")
        self.timeout = timeout
        self.transport = transport

    def _request(self, method, path, body=None, with_key=True):
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "detekpay-python/0.1.2 (+https://detekpay.com)",
        }
        if with_key:
            headers["X-API-Key"] = self.api_key
        payload = None if body is None else json.dumps(body).encode("utf-8")
        url = self.base_url + path
        if self.transport is not None:
            status, raw = self.transport(method, url, headers, payload)
        else:
            request = urllib.request.Request(url, data=payload, headers=headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    status = response.status
                    raw = response.read()
            except urllib.error.HTTPError as error:
                status = error.code
                raw = error.read()
            except urllib.error.URLError as error:
                raise DetekPayError(str(error.reason or error), status=0)
        try:
            data = json.loads(raw) if raw else None
        except (ValueError, TypeError):
            data = None
        if status < 200 or status >= 300:
            message = data.get("error") if isinstance(data, dict) and data.get("error") else f"HTTP {status}"
            raise DetekPayError(str(message), status=status, data=data)
        return data if isinstance(data, dict) else {}

    def create_invoice(self, amount, webhook_url=None):
        value = int(amount)
        if value < 100 or value > 9999901:
            raise DetekPayError("amount must be an integer between 100 and 9999901", status=400)
        body = {"amount": value}
        if webhook_url:
            body["webhook_url"] = webhook_url
        data = self._request("POST", "/api/payments", body)
        return {
            "invoice_id": data.get("invoice_id") or "",
            "amount": data.get("amount"),
            "base_amount": data.get("base_amount"),
            "unique_code": data.get("unique_code"),
            "qris": data.get("qris") or "",
            "expires_at": data.get("expires_at") or "",
            "webhook_secret": data.get("webhook_secret") or "",
            "raw": data,
        }

    def get_payment(self, invoice_id):
        return self._request("GET", "/api/payments/" + urllib.parse.quote(str(invoice_id), safe=""))

    def get_status(self, invoice_id):
        return self._request(
            "GET",
            "/api/payments/" + urllib.parse.quote(str(invoice_id), safe="") + "/status",
            with_key=False,
        )

    def key_info(self):
        return self._request("GET", "/api/key/info")

    def key_info_text(self):
        req = urllib.request.Request(self.base_url + "/api/key/info?format=text", method="GET")
        req.add_header("X-API-Key", self.api_key)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            raw = error.read().decode("utf-8", "replace")
            raise DetekPayError(raw.strip() or f"HTTP {error.code}", status=error.code, data=raw)
        except urllib.error.URLError as error:
            raise DetekPayError(str(error.reason or error), status=0)

    def merchant_status(self):
        return self._request("GET", "/api/merchant/status")

    def test_webhook(self, webhook_url, scenario="valid"):
        return self._request("POST", "/api/webhook/test", {"webhook_url": webhook_url, "scenario": scenario})

    def wait_for_paid(self, invoice_id, interval=5, timeout=900):
        deadline = time.time() + timeout
        while True:
            payment = self.get_payment(invoice_id)
            status = str(payment.get("status") or "").lower()
            if status == "paid":
                return payment
            if status in ("expired", "cancelled"):
                raise DetekPayError(f"Invoice {status}", status=409, data=payment)
            if time.time() >= deadline:
                raise DetekPayError("Timed out waiting for payment", status=408, data=payment)
            time.sleep(interval)
