import hashlib
import hmac
import json

from .errors import DetekPayError


def verify_signature(raw_body, signature_header, secret):
    if not secret:
        return False
    signature = str(signature_header or "").strip()
    if signature.startswith("sha256="):
        signature = signature[7:]
    if not signature:
        return False
    body = raw_body if isinstance(raw_body, (bytes, bytearray)) else str(raw_body or "").encode("utf-8")
    expected = hmac.new(str(secret).encode("utf-8"), bytes(body), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.lower())


def parse(raw_body, signature_header=None, secret=""):
    text = raw_body.decode("utf-8") if isinstance(raw_body, (bytes, bytearray)) else str(raw_body or "")
    try:
        payload = json.loads(text)
    except (ValueError, TypeError):
        raise DetekPayError("Webhook payload is not valid JSON", status=400)
    if not isinstance(payload, dict):
        raise DetekPayError("Webhook payload is not valid JSON", status=400)
    if payload.get("is_test"):
        return {"type": "test", "payload": payload}
    if payload.get("event") != "payment.confirmed":
        return {"type": "ignored", "payload": payload}
    if secret and not verify_signature(text, signature_header, secret):
        raise DetekPayError("Invalid webhook signature", status=401)
    return {
        "type": "payment.confirmed",
        "invoice_id": payload.get("invoice_id") or "",
        "amount": payload.get("amount"),
        "paid_at": payload.get("paid_at") or "",
        "issuer": payload.get("issuer") or "",
        "shopee_tx_id": payload.get("shopee_tx_id") or "",
        "is_late": bool(payload.get("is_late")),
        "payload": payload,
    }
