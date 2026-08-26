import os
from pathlib import Path

BASE_DIR = Path(__file__).parent


def _bool(value, default=False):
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'proxy_shopping.db'}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # 三方拆分比例：代買家 / 賣家 / 平台。總和必須是 1，啟動時會驗證。
    SHOPPER_SHARE = float(os.getenv("SHOPPER_SHARE", "0.40"))
    SELLER_SHARE = float(os.getenv("SELLER_SHARE", "0.50"))
    PLATFORM_SHARE = float(os.getenv("PLATFORM_SHARE", "0.10"))

    MAIL_SERVER = os.getenv("MAIL_SERVER")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USE_TLS = _bool(os.getenv("MAIL_USE_TLS"), True)
    MAIL_USERNAME = os.getenv("MAIL_USERNAME")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER", "no-reply@example.com")

    PAYMENT_PROVIDER = os.getenv("PAYMENT_PROVIDER", "mock")
    STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY")
    STRIPE_PUBLISHABLE_KEY = os.getenv("STRIPE_PUBLISHABLE_KEY")
    STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET")

    # 藍新科技 NewebPay：台灣本地第三方支付／價金保管，適合多方分潤的媒合平台。
    # 需先與藍新簽約成為特約商店才會拿到這三個值；沙盒環境可先用他們提供的測試商店資料。
    NEWEBPAY_MERCHANT_ID = os.getenv("NEWEBPAY_MERCHANT_ID")
    NEWEBPAY_HASH_KEY = os.getenv("NEWEBPAY_HASH_KEY")
    NEWEBPAY_HASH_IV = os.getenv("NEWEBPAY_HASH_IV")
    NEWEBPAY_ENV = os.getenv("NEWEBPAY_ENV", "sandbox")  # sandbox | production

    SITE_URL = os.getenv("SITE_URL", "http://127.0.0.1:5000")

    WTF_CSRF_TIME_LIMIT = None
