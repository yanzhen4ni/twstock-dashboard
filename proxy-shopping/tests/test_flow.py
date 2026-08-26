import re

from app.extensions import db
from app.models import User, Order, OrderStatus


def register(client, email, name, roles):
    data = {
        "name": name,
        "email": email,
        "phone": "",
        "password": "password123",
        "confirm": "password123",
    }
    for r in roles:
        data[f"as_{r}"] = "y"
    return client.post("/auth/register", data=data, follow_redirects=True)


def verify_and_login(client, app, email):
    with app.app_context():
        user = User.query.filter_by(email=email).first()
        user.email_verified = True
        db.session.commit()
    return client.post("/auth/login", data={"email": email, "password": "password123"},
                        follow_redirects=True)


def test_full_order_flow(client, app):
    register(client, "buyer@test.com", "Buyer", ["buyer"])
    register(client, "shopper@test.com", "Shopper", ["shopper"])
    register(client, "seller@test.com", "Seller", ["seller"])

    # 賣家上架商品
    verify_and_login(client, app, "seller@test.com")
    resp = client.post("/seller/listings/new", data={
        "name": "Widget", "description": "a widget", "price": "500.00", "stock": "10",
        "is_active": "y",
    }, follow_redirects=True)
    assert resp.status_code == 200
    client.get("/auth/logout")

    with app.app_context():
        from app.models import SellerListing
        listing = SellerListing.query.filter_by(name="Widget").first()
        assert listing is not None
        listing_id = listing.id

    # 買家發布需求
    verify_and_login(client, app, "buyer@test.com")
    resp = client.post("/buyer/requests/new", data={
        "title": "Need a widget", "description": "please buy me a widget", "budget": "", "deadline": "",
    }, follow_redirects=True)
    assert resp.status_code == 200
    with app.app_context():
        from app.models import ProxyRequest
        req = ProxyRequest.query.filter_by(title="Need a widget").first()
        req_id = req.id
    client.get("/auth/logout")

    # 代買家回覆報價
    verify_and_login(client, app, "shopper@test.com")
    resp = client.post(f"/shopper/requests/{req_id}", data={
        "listing_id": str(listing_id), "quantity": "2", "estimated_days": "5", "note": "",
    }, follow_redirects=True)
    assert resp.status_code == 200
    with app.app_context():
        from app.models import Offer
        offer = Offer.query.filter_by(request_id=req_id).first()
        offer_id = offer.id
    client.get("/auth/logout")

    # 買家接受報價
    verify_and_login(client, app, "buyer@test.com")
    resp = client.post(f"/buyer/offers/{offer_id}/accept", follow_redirects=True)
    assert resp.status_code == 200

    with app.app_context():
        order = Order.query.filter_by(offer_id=offer_id).first()
        assert order is not None
        order_id = order.id
        assert order.status == OrderStatus.PENDING_PAYMENT
        assert float(order.total_amount) == 2000.0

    # 買家結帳 -> mock provider -> 導向模擬付款頁
    resp = client.post(f"/orders/{order_id}/checkout", follow_redirects=False)
    assert resp.status_code == 302
    location = resp.headers["Location"]
    match = re.search(r"reference=([\w]+)", location)
    assert match, location
    reference = match.group(1)

    resp = client.post(f"/orders/mock-checkout/{order_id}", data={"reference": reference},
                        follow_redirects=True)
    assert resp.status_code == 200

    with app.app_context():
        order = db.session.get(Order, order_id)
        assert order.status == OrderStatus.PAID

    # 買家確認收到，完成訂單
    resp = client.post(f"/orders/{order_id}/confirm-received", follow_redirects=True)
    assert resp.status_code == 200
    with app.app_context():
        order = db.session.get(Order, order_id)
        assert order.status == OrderStatus.COMPLETED
        assert order.completed_at is not None
