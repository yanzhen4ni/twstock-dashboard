import uuid

from flask import url_for

from .base import PaymentProvider, CheckoutResult, WebhookEvent


class MockProvider(PaymentProvider):
    """開發／測試用的假金流：不會有任何真實金錢往來。
    建立「付款」之後導向站內的模擬付款頁，按下按鈕即視為付款成功。
    正式上線前務必改用真的金流（如 Stripe）。
    """
    name = "mock"

    def create_checkout(self, order):
        reference = f"mock_{order.id}_{uuid.uuid4().hex[:10]}"
        redirect_url = url_for("orders.mock_checkout", order_id=order.id, reference=reference)
        return CheckoutResult(redirect_url=redirect_url, provider_reference=reference)

    def parse_webhook(self, request):
        # Mock 金流沒有真的 webhook，付款成功由 orders.mock_checkout 直接呼叫
        # order 服務層處理，不會經過這個路徑。
        raise NotImplementedError("mock provider 沒有 webhook，請走 /orders/mock-checkout")

    def mark_paid(self, reference):
        return WebhookEvent(provider_reference=reference, succeeded=True)
