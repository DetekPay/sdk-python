import hashlib
import hmac
import json
import time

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


def verify_signature_v2(raw_body, timestamp_header, signature_v2_header, secret, tolerance_seconds=300, now=None):
    if not secret:
        return False
    timestamp_text = str(timestamp_header or "").strip()
    if not timestamp_text.isdigit():
        return False
    timestamp = int(timestamp_text)
    current = int(time.time()) if now is None else int(now)
    if abs(current - timestamp) > tolerance_seconds:
        return False
    signature = str(signature_v2_header or "").strip()
    if signature.startswith("sha256="):
        signature = signature[7:]
    if not signature:
        return False
    body = raw_body if isinstance(raw_body, (bytes, bytearray)) else str(raw_body or "").encode("utf-8")
    expected = hmac.new(
        str(secret).encode("utf-8"),
        timestamp_text.encode("utf-8") + b"." + bytes(body),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature.lower())


def parse(raw_body, signature_header=None, secret="", timestamp_header=None, signature_v2_header=None, tolerance_seconds=300, now=None):
    text = raw_body.decode("utf-8") if isinstance(raw_body, (bytes, bytearray)) else str(raw_body or "")
    try:
        payload = json.loads(text)
    except (ValueError, TypeError):
        raise DetekPayError("Webhook payload is not valid JSON", status=400)
    if not isinstance(payload, dict):
        raise DetekPayError("Webhook payload is not valid JSON", status=400)
    raw_timestamp = payload.get("timestamp")
    meta = {
        "event_id": payload.get("event_id") or "",
        "timestamp": int(raw_timestamp) if isinstance(raw_timestamp, (int, float)) else None,
    }
    if payload.get("is_test"):
        return {"type": "test", **meta, "payload": payload}
    if payload.get("event") not in ("payment.confirmed", "payment.expired"):
        return {"type": "ignored", **meta, "payload": payload}
    has_v2 = bool(str(timestamp_header or "").strip() or str(signature_v2_header or "").strip())
    if secret and has_v2:
        if not verify_signature_v2(text, timestamp_header, signature_v2_header, secret, tolerance_seconds, now):
            raise DetekPayError("Invalid webhook signature", status=401)
    elif secret and not verify_signature(text, signature_header, secret):
        raise DetekPayError("Invalid webhook signature", status=401)
    if payload.get("event") == "payment.expired":
        return {
            "type": "payment.expired",
            **meta,
            "invoice_id": payload.get("invoice_id") or "",
            "amount": payload.get("amount"),
            "payload": payload,
        }
    return {
        "type": "payment.confirmed",
        **meta,
        "invoice_id": payload.get("invoice_id") or "",
        "amount": payload.get("amount"),
        "paid_at": payload.get("paid_at") or "",
        "issuer": payload.get("issuer") or "",
        "shopee_tx_id": payload.get("shopee_tx_id") or "",
        "is_late": bool(payload.get("is_late")),
        "payload": payload,
    }
