import json

from flask import current_app

from .base import PaymentProvider, CheckoutResult, WebhookEvent


class StripeProvider(PaymentProvider):
    """正式金流：Stripe Checkout。
    需要在 .env 設定 STRIPE_SECRET_KEY / STRIPE_WEBHOOK_SECRET 才會啟用，
    否則 app.payments.get_provider() 會自動退回 MockProvider。
    """
    name = "stripe"

    def _client(self):
        import stripe
        stripe.api_key = current_app.config["STRIPE_SECRET_KEY"]
        return stripe

    def create_checkout(self, order):
        stripe = self._client()
        site_url = current_app.config["SITE_URL"].rstrip("/")

        session = stripe.checkout.Session.create(
            mode="payment",
            payment_method_types=["card"],
            line_items=[{
                "price_data": {
                    "currency": "twd",
                    "product_data": {
                        "name": f"代購訂單 #{order.id}：{order.request.title}",
                    },
                    "unit_amount": int(round(float(order.total_amount) * 100)),
                },
                "quantity": 1,
            }],
            client_reference_id=str(order.id),
            metadata={"order_id": str(order.id)},
            success_url=f"{site_url}/orders/{order.id}?paid=1",
            cancel_url=f"{site_url}/orders/{order.id}?cancelled=1",
        )
        return CheckoutResult(redirect_url=session.url, provider_reference=session.id)

    def parse_webhook(self, request):
        stripe = self._client()
        payload = request.data
        sig_header = request.headers.get("Stripe-Signature", "")
        webhook_secret = current_app.config["STRIPE_WEBHOOK_SECRET"]

        event = stripe.Webhook.construct_event(payload, sig_header, webhook_secret)
        data_object = event["data"]["object"]

        succeeded = event["type"] == "checkout.session.completed"
        reference = data_object.get("id", "")
        return WebhookEvent(
            provider_reference=reference,
            succeeded=succeeded,
            raw_payload=json.dumps(event, default=str),
        )
