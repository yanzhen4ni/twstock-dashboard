import datetime as dt
import enum

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from app.extensions import db


def utcnow():
    return dt.datetime.now(dt.timezone.utc)


class RequestStatus(str, enum.Enum):
    OPEN = "open"                # 買家已發布，等待代買家回覆
    ACCEPTED = "accepted"        # 買家已接受某個報價，訂單成立
    CANCELLED = "cancelled"      # 買家取消需求
    COMPLETED = "completed"      # 對應訂單已完成


class OfferStatus(str, enum.Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class OrderStatus(str, enum.Enum):
    PENDING_PAYMENT = "pending_payment"
    PAID = "paid"                # 買家已付款，代買家可開始採購
    SHOPPING = "shopping"        # 代買家採購中 / 已跟賣家下單
    COMPLETED = "completed"      # 買家確認收到，訂單完成，可撥款
    CANCELLED = "cancelled"
    REFUNDED = "refunded"
    DISPUTED = "disputed"


class PaymentStatus(str, enum.Enum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REFUNDED = "refunded"


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(30))

    is_buyer = db.Column(db.Boolean, default=True, nullable=False)
    is_shopper = db.Column(db.Boolean, default=False, nullable=False)
    is_seller = db.Column(db.Boolean, default=False, nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)

    email_verified = db.Column(db.Boolean, default=False, nullable=False)
    is_active_account = db.Column(db.Boolean, default=True, nullable=False)

    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    requests = db.relationship("ProxyRequest", backref="buyer", lazy="dynamic",
                                foreign_keys="ProxyRequest.buyer_id")
    offers = db.relationship("Offer", backref="shopper", lazy="dynamic",
                              foreign_keys="Offer.shopper_id")
    listings = db.relationship("SellerListing", backref="seller", lazy="dynamic",
                                foreign_keys="SellerListing.seller_id")

    def set_password(self, raw_password):
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password):
        return check_password_hash(self.password_hash, raw_password)

    @property
    def is_active(self):
        return self.is_active_account

    def roles(self):
        r = []
        if self.is_buyer:
            r.append("買家")
        if self.is_shopper:
            r.append("代買家")
        if self.is_seller:
            r.append("賣家")
        if self.is_admin:
            r.append("管理員")
        return r

    def __repr__(self):
        return f"<User {self.email}>"


class SellerListing(db.Model):
    __tablename__ = "seller_listings"

    id = db.Column(db.Integer, primary_key=True)
    seller_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Numeric(12, 2), nullable=False)
    stock = db.Column(db.Integer, default=0, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    offers = db.relationship("Offer", backref="listing", lazy="dynamic")


class ProxyRequest(db.Model):
    __tablename__ = "proxy_requests"

    id = db.Column(db.Integer, primary_key=True)
    buyer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    budget = db.Column(db.Numeric(12, 2))
    deadline = db.Column(db.Date)

    status = db.Column(db.Enum(RequestStatus), default=RequestStatus.OPEN, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    offers = db.relationship("Offer", backref="request", lazy="dynamic",
                              cascade="all, delete-orphan")

    def is_open(self):
        return self.status == RequestStatus.OPEN


class Offer(db.Model):
    __tablename__ = "offers"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("proxy_requests.id"), nullable=False)
    shopper_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    listing_id = db.Column(db.Integer, db.ForeignKey("seller_listings.id"), nullable=False)

    quantity = db.Column(db.Integer, default=1, nullable=False)
    estimated_days = db.Column(db.Integer, nullable=False)
    note = db.Column(db.Text)

    status = db.Column(db.Enum(OfferStatus), default=OfferStatus.PENDING, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    order = db.relationship("Order", backref="offer", uselist=False)

    def seller_amount(self):
        return self.listing.price * self.quantity

    def total_amount(self, seller_share):
        return round(float(self.seller_amount()) / float(seller_share), 2)


class Order(db.Model):
    __tablename__ = "orders"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("proxy_requests.id"), nullable=False)
    offer_id = db.Column(db.Integer, db.ForeignKey("offers.id"), nullable=False)

    buyer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    shopper_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    seller_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    quantity = db.Column(db.Integer, nullable=False)
    estimated_days = db.Column(db.Integer, nullable=False)

    # 三方拆分比例：建立訂單當下就凍結，之後管理員調整比例不影響已存在的訂單
    shopper_share = db.Column(db.Float, nullable=False)
    seller_share = db.Column(db.Float, nullable=False)
    platform_share = db.Column(db.Float, nullable=False)

    total_amount = db.Column(db.Numeric(12, 2), nullable=False)
    shopper_amount = db.Column(db.Numeric(12, 2), nullable=False)
    seller_amount = db.Column(db.Numeric(12, 2), nullable=False)
    platform_amount = db.Column(db.Numeric(12, 2), nullable=False)

    status = db.Column(db.Enum(OrderStatus), default=OrderStatus.PENDING_PAYMENT, nullable=False)

    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    paid_at = db.Column(db.DateTime(timezone=True))
    completed_at = db.Column(db.DateTime(timezone=True))

    # 目前還沒有串接金流商的「分帳撥款」API（需要簽約後才有平台商金流模組文件），
    # 撥款給代買家／賣家先由管理員人工轉帳後在後台標記，這兩個欄位只是記錄該次人工撥款。
    payout_confirmed = db.Column(db.Boolean, default=False, nullable=False)
    payout_confirmed_at = db.Column(db.DateTime(timezone=True))
    payout_note = db.Column(db.String(255))

    request = db.relationship("ProxyRequest", backref="order", uselist=False)
    buyer = db.relationship("User", foreign_keys=[buyer_id])
    shopper = db.relationship("User", foreign_keys=[shopper_id])
    seller = db.relationship("User", foreign_keys=[seller_id])
    payments = db.relationship("Payment", backref="order", lazy="dynamic",
                                cascade="all, delete-orphan")


class Payment(db.Model):
    __tablename__ = "payments"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False)

    provider = db.Column(db.String(20), nullable=False)
    provider_reference = db.Column(db.String(255), index=True)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    status = db.Column(db.Enum(PaymentStatus), default=PaymentStatus.PENDING, nullable=False)
    raw_payload = db.Column(db.Text)

    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)

    title = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text)
    link = db.Column(db.String(255))
    is_read = db.Column(db.Boolean, default=False, nullable=False)

    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    user = db.relationship("User")


class PlatformSetting(db.Model):
    """管理員可在後台調整的設定（例如三方分潤比例），優先於環境變數。"""
    __tablename__ = "platform_settings"

    key = db.Column(db.String(50), primary_key=True)
    value = db.Column(db.String(255), nullable=False)
