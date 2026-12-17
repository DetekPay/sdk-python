import json
import os
import threading
import urllib.request

from detekpay import DetekPay

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
detekpay = DetekPay(os.environ["DETEKPAY_API_KEY"])


def tg(method, body):
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{BOT_TOKEN}/{method}",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=40) as response:
        return json.loads(response.read())


def watch(chat_id, invoice_id):
    try:
        detekpay.wait_for_paid(invoice_id)
        tg("sendMessage", {"chat_id": chat_id, "text": "Pembayaran terkonfirmasi. Terima kasih!"})
    except Exception as error:
        tg("sendMessage", {"chat_id": chat_id, "text": f"Invoice berakhir: {error}"})


def handle_buy(chat_id, amount):
    invoice = detekpay.create_invoice(amount)
    tg("sendMessage", {
        "chat_id": chat_id,
        "text": (
            f"Total bayar: Rp{invoice['amount']:,}".replace(",", ".")
            + f"\n\nBayar pakai QRIS berikut (berlaku s.d. {invoice['expires_at']}):\n{invoice['qris']}"
            + "\n\nPembayaran terdeteksi otomatis, tidak perlu kirim bukti transfer."
        ),
    })
    threading.Thread(target=watch, args=(chat_id, invoice["invoice_id"]), daemon=True).start()


offset = 0
while True:
    updates = tg("getUpdates", {"offset": offset, "timeout": 30})
    for update in updates.get("result") or []:
        offset = update["update_id"] + 1
        message = update.get("message") or {}
        if message.get("text") == "/beli":
            handle_buy(message["chat"]["id"], 15000)
