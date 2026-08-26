import json
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import User, ProxyRequest, SellerListing, Offer, RequestStatus
from app.orders.services import accept_offer
from app.payments.newebpay_provider import (
    NewebPayProvider, _aes_encrypt, _aes_decrypt, _sha256_checksum,
)


def _make_order():
    buyer = User(email="buyer@test.com", name="Buyer", is_buyer=True)
    buyer.set_password("password123")
    shopper = User(email="shopper@test.com", name="Shopper", is_shopper=True)
    shopper.set_password("password123")
    seller = User(email="seller@test.com", name="Seller", is_seller=True)
    seller.set_password("password123")
    db.session.add_all([buyer, shopper, seller])
    db.session.commit()

    listing = SellerListing(seller_id=seller.id, name="Widget", price=Decimal("500.00"), stock=10)
    db.session.add(listing)
    db.session.commit()

    req = ProxyRequest(buyer_id=buyer.id, title="Need a widget", description="...",
                        status=RequestStatus.OPEN)
    db.session.add(req)
    db.session.commit()

    offer = Offer(request_id=req.id, shopper_id=shopper.id, listing_id=listing.id,
                   quantity=1, estimated_days=5)
    db.session.add(offer)
    db.session.commit()

    return accept_offer(offer)


def test_aes_round_trip():
    key = "12345678901234567890123456789012"
    iv = "1234567890123456"
    plain = "MerchantID=MS12345678&Amt=1000&MerchantOrderNo=PS1"
    encrypted = _aes_encrypt(plain, key, iv)
    # 密文應該是合法的十六進位字串
    bytes.fromhex(encrypted)
    assert _aes_decrypt(encrypted, key, iv) == plain


def test_sha256_checksum_deterministic():
    a = _sha256_checksum("key", "iv", "deadbeef")
    b = _sha256_checksum("key", "iv", "deadbeef")
    assert a == b
    assert a == a.upper()  # 依規範應輸出大寫


def test_create_checkout_produces_valid_post_fields(app):
    with app.app_context(), app.test_request_context():
        order = _make_order()
        provider = NewebPayProvider()
        result = provider.create_checkout(order)

        assert result.post_url.startswith("https://ccore.newebpay.com")
        assert result.post_fields["MerchantID"] == "MS12345678"

        # 驗證我們自己送出去的 TradeInfo/TradeSha 彼此對得起來（模擬藍新那邊會做的檢查）
        key, iv = app.config["NEWEBPAY_HASH_KEY"], app.config["NEWEBPAY_HASH_IV"]
        expected_sha = _sha256_checksum(key, iv, result.post_fields["TradeInfo"])
        assert expected_sha == result.post_fields["TradeSha"]

        # 解密後應該包含正確的訂單金額
        decrypted = _aes_decrypt(result.post_fields["TradeInfo"], key, iv)
        assert f"Amt={int(order.total_amount)}" in decrypted
        assert result.provider_reference in decrypted


def test_parse_webhook_accepts_valid_notify_and_rejects_tampered(app):
    with app.app_context(), app.test_request_context():
        key, iv = app.config["NEWEBPAY_HASH_KEY"], app.config["NEWEBPAY_HASH_IV"]
        payload = json.dumps({
            "Status": "SUCCESS",
            "Result": {"MerchantOrderNo": "PS123", "Amt": 2000},
        })
        trade_info_hex = _aes_encrypt(payload, key, iv)
        trade_sha = _sha256_checksum(key, iv, trade_info_hex)

        provider = NewebPayProvider()

        class FakeRequest:
            form = {"TradeInfo": trade_info_hex, "TradeSha": trade_sha}

        event = provider.parse_webhook(FakeRequest())
        assert event.succeeded is True
        assert event.provider_reference == "PS123"

        class TamperedRequest:
            form = {"TradeInfo": trade_info_hex, "TradeSha": "0" * 64}

        with pytest.raises(ValueError):
            provider.parse_webhook(TamperedRequest())
