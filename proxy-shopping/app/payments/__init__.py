from flask import current_app


def get_provider():
    """依 config 的 PAYMENT_PROVIDER 回傳對應的金流實作。
    未設定對應金鑰時，即使 PAYMENT_PROVIDER 指定 stripe/newebpay 也會自動退回 mock，
    避免程式在缺金鑰的情況下整個掛掉。
    """
    from .mock_provider import MockProvider
    from .stripe_provider import StripeProvider
    from .newebpay_provider import NewebPayProvider

    provider_name = current_app.config.get("PAYMENT_PROVIDER", "mock")
    if provider_name == "stripe" and current_app.config.get("STRIPE_SECRET_KEY"):
        return StripeProvider()
    if provider_name == "newebpay" and all(current_app.config.get(k) for k in
                                            ("NEWEBPAY_MERCHANT_ID", "NEWEBPAY_HASH_KEY", "NEWEBPAY_HASH_IV")):
        return NewebPayProvider()
    return MockProvider()
