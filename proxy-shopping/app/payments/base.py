from dataclasses import dataclass
from typing import Optional


@dataclass
class CheckoutResult:
    redirect_url: str
    provider_reference: str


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
