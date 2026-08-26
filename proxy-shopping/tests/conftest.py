import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from app import create_app
from app.extensions import db as _db
from config import Config


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    SERVER_NAME = "localhost"
    MAIL_SERVER = None

    # 測試用假金鑰，只用來驗證加解密邏輯本身是否自洽，不對應任何真實藍新帳號。
    NEWEBPAY_MERCHANT_ID = "MS12345678"
    NEWEBPAY_HASH_KEY = "12345678901234567890123456789012"  # 32 碼
    NEWEBPAY_HASH_IV = "1234567890123456"  # 16 碼
    NEWEBPAY_ENV = "sandbox"


@pytest.fixture()
def app():
    app = create_app(TestConfig)
    with app.app_context():
        _db.create_all()
        yield app
        _db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db(app):
    return _db
