# detekpay

SDK Python resmi [DetekPay](https://detekpay.com) — terima pembayaran QRIS otomatis di website dan bot custom kamu, tanpa cek mutasi manual.

DetekPay adalah tool pembayaran QRIS non-custodial: pembeli membayar ke QRIS merchant kamu sendiri (GoPay Merchant atau Shopee Partner), pembayaran terkonfirmasi lewat webhook terverifikasi HMAC-SHA256, dan dana langsung masuk ke merchant kamu.

## Instalasi

```bash
pip install detekpay
```

Butuh Python >= 3.9, tanpa dependency eksternal. API key (`dp_...`) dibuat di dashboard DetekPay; API key live memerlukan lisensi aktif dan merchant terhubung.

## Buat invoice

```python
import os
from detekpay import DetekPay

detekpay = DetekPay(os.environ["DETEKPAY_API_KEY"])

invoice = detekpay.create_invoice(15000, "https://website-kamu.example/webhook/detekpay")

print(invoice["invoice_id"])  # id invoice DetekPay
print(invoice["amount"])      # total yang dibayar pembeli (termasuk kode unik)
print(invoice["qris"])        # string QRIS dinamis, render jadi QR code
print(invoice["expires_at"])  # waktu kedaluwarsa invoice
```

Nominal dasar yang didukung: Rp100 – Rp9.999.901. Total yang dibayar pembeli tidak pernah melebihi Rp10.000.000. Simpan `webhook_secret` bersama order kamu — secret itu dipakai memverifikasi webhook invoice tersebut.

## Terima webhook

DetekPay mengirim `POST` JSON ke webhook URL kamu saat pembayaran terkonfirmasi atau invoice kedaluwarsa (`payment.expired`, bila diaktifkan), dengan header `X-DetekPay-Signature` (HMAC-SHA256 dari body mentah) dan header anti-replay `X-DetekPay-Event-Id`, `X-DetekPay-Timestamp`, `X-DetekPay-Signature-V2` (HMAC-SHA256 dari `timestamp + "." + body`), memakai `webhook_secret` invoice. Payload membawa `event_id` dan `timestamp`; simpan `event_id` yang sudah diproses untuk dedup pengiriman ulang.

```python
from detekpay import parse_webhook

event = parse_webhook(
    raw_body,
    signature_header,
    order["webhook_secret"],
    timestamp_header=timestamp_header,
    signature_v2_header=signature_v2_header,
)

if event["type"] == "payment.confirmed":
    # cocokkan event["amount"] dengan total invoice yang kamu simpan,
    # lalu tandai order terbayar (idempoten: webhook bisa terkirim ulang)
    ...
```

Contoh server webhook (stdlib saja) ada di `examples/webhook_server.py`; contoh bot Telegram polling di `examples/telegram_bot.py`. Endpoint webhook wajib HTTPS publik. Di FastAPI/Flask, baca body mentah (`await request.body()` / `request.get_data()`) untuk verifikasi signature.

## Cek status & polling

```python
payment = detekpay.get_payment(invoice["invoice_id"])  # status: Pending/Paid/Expired/Cancelled
paid = detekpay.wait_for_paid(invoice["invoice_id"])    # polling sampai Paid (untuk bot tanpa webhook)
```

## Lainnya

```python
detekpay.key_info()         # info API key & tier
detekpay.key_info_text()    # info API key format teks berbingkai (siap tampil di terminal)
detekpay.merchant_status()  # status koneksi merchant
detekpay.test_webhook(url)  # kirim webhook uji ke endpoint kamu
```

## Lisensi

MIT

## Info API key & sisa lisensi

`key_info()` mengembalikan `provider`, `tier`, `client_id`, plus `tier_expires_at`, `days_left`, dan `tier_expires_text` (mis. `"Expires in 90 days"`). Endpoint ini tetap bisa dibaca walau lisensi sudah berakhir — tier menjadi `basic` dan `days_left` negatif dengan teks `"Expired N days ago"`.

Untuk tampilan terminal yang rapi, pakai format teks berbingkai:

```bash
curl -s "https://detekpay.com/api/key/info?format=text" -H "X-API-Key: dp_xxxx"
```

```
┌─ DetekPay API Key ────────────────┐
│ Client   : toko_123               │
│ Provider : Shopee                 │
│ Tier     : PRO                    │
│ Expires  : 01 Dec 2027, 15:03 WIB │
│          : Expires in 345 days    │
└───────────────────────────────────┘
```
