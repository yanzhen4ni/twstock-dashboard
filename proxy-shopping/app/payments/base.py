from dataclasses import dataclass
from typing import Optional, Dict


@dataclass
class CheckoutResult:
    """付款導轉方式擇一：
    - redirect_url：直接 302 導向（如 Stripe Checkout）
    - post_url + post_fields：導向一個會自動 POST 到金流商收銀台的中繼頁面
      （如藍新 NewebPay MPG，參數只能用 POST body 帶過去，不能放在 URL 上）
    """
    provider_reference: str
    redirect_url: Optional[str] = None
    post_url: Optional[str] = None
    post_fields: Optional[Dict[str, str]] = None


@dataclass
class WebhookEvent:
    provider_reference: str
    succeeded: bool
    raw_payload: Optional[str] = None


class PaymentProvider:
    name = "base"

    def create_checkout(self, order) -> CheckoutResult:
        """建立一筆付款請求，回傳讓買家導向付款的網址與這筆付款在金流商那邊的參考編號。"""
        raise NotImplementedError

    def parse_webhook(self, request) -> WebhookEvent:
        """解析金流商 webhook 請求，回傳付款結果。驗證失敗應丟出例外。"""
        raise NotImplementedError
