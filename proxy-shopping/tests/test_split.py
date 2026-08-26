from decimal import Decimal

from app.extensions import db
from app.models import User, ProxyRequest, SellerListing, Offer, RequestStatus
from app.orders.services import accept_offer


def make_user(**kwargs):
    u = User(email=kwargs.pop("email"), name=kwargs.pop("name"), **kwargs)
    u.set_password("password123")
    u.email_verified = True
    db.session.add(u)
    return u


def test_split_matches_seller_price(app):
    with app.app_context():
        buyer = make_user(email="buyer@test.com", name="Buyer", is_buyer=True)
        shopper = make_user(email="shopper@test.com", name="Shopper", is_shopper=True)
        seller = make_user(email="seller@test.com", name="Seller", is_seller=True)
        db.session.commit()

        listing = SellerListing(seller_id=seller.id, name="Widget", price=Decimal("500.00"), stock=10)
        db.session.add(listing)
        db.session.commit()

        req = ProxyRequest(buyer_id=buyer.id, title="Need a widget", description="...",
                            status=RequestStatus.OPEN)
        db.session.add(req)
        db.session.commit()

        offer = Offer(request_id=req.id, shopper_id=shopper.id, listing_id=listing.id,
                       quantity=2, estimated_days=5)
        db.session.add(offer)
        db.session.commit()

        order = accept_offer(offer)

        # seller_amount 必須完全等於賣家設定的價格 x 數量（1000）
        assert float(order.seller_amount) == 1000.0
        # seller share 是 0.5 -> total = 1000 / 0.5 = 2000
        assert float(order.total_amount) == 2000.0
        # shopper share 0.4 -> 800
        assert float(order.shopper_amount) == 800.0
        # platform share 剩下的 10% -> 200
        assert float(order.platform_amount) == 200.0
        # 三者加總必須等於總額，不能有錢憑空消失
        total_check = float(order.shopper_amount) + float(order.seller_amount) + float(order.platform_amount)
        assert abs(total_check - float(order.total_amount)) < 0.01
