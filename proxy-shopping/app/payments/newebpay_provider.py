"""藍新科技 NewebPay（藍新金流）幕前收銀台（MPG）串接。

選這家的原因：藍新提供「平台商金流模組」＋「價金保管」服務，買家付款後由合作銀行
（華南銀行）履約保證圈存，符合條件才撥款——這正好符合媒合平台需要的「第三方監管」
與收款方身分／銀行帳戶驗證（由持牌的藍新處理，不需要平台自己驗證銀行帳戶）。

這裡只實作了「買家付款」這段（標準 MPG 收銀台流程，AES-256-CBC 加密＋SHA256 檢查碼，
這套加解密規則是藍新多年來公開、穩定的通用規格，也是坊間各語言 SDK 的共同做法）。

**還沒做、也沒辦法做的部分**：把訂單金額依比例「分帳撥款」給代買家與賣家，
這需要跟藍新簽約成為特約商店後，另外申請「平台商金流模組」才會拿到對應的分帳 API 規格
（一般公開文件不包含這段）。在拿到那份文件之前，撥款這段先用 `app/admin` 的「標記已撥款」
功能，管理員在藍新後台或用銀行轉帳人工撥款後手動標記，避免功能整個卡住。

正式使用前務必：
1. 到 https://www.newebpay.com/ 申請特約商店，取得正式的 MerchantID / HashKey / HashIV。
2. 拿沙盒帳號在 NEWEBPAY_ENV=sandbox 下實際測試過一輪付款＋通知，
   核對這裡的欄位名稱、金額格式、Gateway 網址是否與藍新當下最新文件一致
   （這類金流商的欄位規格偶爾會微調版本，這裡是照他們長年穩定的通用規格寫的，
   但無法在沒有真實沙盒憑證的情況下實際打過一次金流商的伺服器來驗證）。
"""
import hashlib
import json
import time
from urllib.parse import urlencode

from flask import current_app

from .base import PaymentProvider, CheckoutResult, WebhookEvent

SANDBOX_GATEWAY_URL = "https://ccore.newebpay.com/MPG/mpg_gateway"
PRODUCTION_GATEWAY_URL = "https://core.newebpay.com/MPG/mpg_gateway"


def _aes_encrypt(plain_text: str, key: str, iv: str) -> str:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad

    cipher = AES.new(key.encode("utf-8"), AES.MODE_CBC, iv.encode("utf-8"))
    padded = pad(plain_text.encode("utf-8"), AES.block_size)
    return cipher.encrypt(padded).hex()


def _aes_decrypt(hex_text: str, key: str, iv: str) -> str:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import unpad

    cipher = AES.new(key.encode("utf-8"), AES.MODE_CBC, iv.encode("utf-8"))
    decrypted = cipher.decrypt(bytes.fromhex(hex_text))
    return unpad(decrypted, AES.block_size).decode("utf-8")


def _sha256_checksum(hash_key: str, hash_iv: str, trade_info_hex: str) -> str:
    raw = f"HashKey={hash_key}&{trade_info_hex}&HashIV={hash_iv}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest().upper()


class NewebPayProvider(PaymentProvider):
    name = "newebpay"

    def _keys(self):
        cfg = current_app.config
        return cfg["NEWEBPAY_MERCHANT_ID"], cfg["NEWEBPAY_HASH_KEY"], cfg["NEWEBPAY_HASH_IV"]

    def _gateway_url(self):
        if current_app.config.get("NEWEBPAY_ENV") == "production":
            return PRODUCTION_GATEWAY_URL
        return SANDBOX_GATEWAY_URL

    def create_checkout(self, order):
        merchant_id, hash_key, hash_iv = self._keys()
        site_url = current_app.config["SITE_URL"].rstrip("/")

        # 藍新限制 MerchantOrderNo 只能英數字且長度有上限，這裡用 order id + 秒級時間戳確保不重複。
        merchant_order_no = f"PS{order.id}{int(time.time())}"

        params = {
            "MerchantID": merchant_id,
            "RespondType": "JSON",
            "TimeStamp": str(int(time.time())),
            "Version": "2.0",
            "MerchantOrderNo": merchant_order_no,
            "Amt": int(round(float(order.total_amount))),  # 新台幣，藍新 MPG 金額為整數
            "ItemDesc": f"代購訂單 #{order.id}"[:50],
            "Email": order.buyer.email,
            "LoginType": "0",
            "NotifyURL": f"{site_url}/orders/newebpay/notify",
            "ReturnURL": f"{site_url}/orders/newebpay/return?order_id={order.id}",
            "ClientBackURL": f"{site_url}/orders/{order.id}",
        }
        trade_info_hex = _aes_encrypt(urlencode(params), hash_key, hash_iv)
        trade_sha = _sha256_checksum(hash_key, hash_iv, trade_info_hex)

        post_fields = {
            "MerchantID": merchant_id,
            "TradeInfo": trade_info_hex,
            "TradeSha": trade_sha,
            "Version": "2.0",
        }
        return CheckoutResult(provider_reference=merchant_order_no,
                               post_url=self._gateway_url(), post_fields=post_fields)

    def parse_webhook(self, request):
        merchant_id, hash_key, hash_iv = self._keys()
        trade_info_hex = request.form.get("TradeInfo", "")
        trade_sha = request.form.get("TradeSha", "")

        expected_sha = _sha256_checksum(hash_key, hash_iv, trade_info_hex)
        if not trade_info_hex or expected_sha != trade_sha.upper():
            raise ValueError("TradeSha 驗證失敗：可能不是藍新送出的通知，或參數被竄改")

        decrypted = _aes_decrypt(trade_info_hex, hash_key, hash_iv)
        data = json.loads(decrypted)
        result = data.get("Result", {})

        return WebhookEvent(
            provider_reference=result.get("MerchantOrderNo", ""),
            succeeded=data.get("Status") == "SUCCESS",
            raw_payload=decrypted,
        )
