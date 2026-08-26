from app.extensions import db
from app.models import Offer, Order, OfferStatus, RequestStatus, OrderStatus
from app.utils import get_shares, notify


class OfferAlreadyResolvedError(Exception):
    pass


def accept_offer(offer: Offer) -> Order:
    """買家接受某個代買家的報價：關閉需求、拒絕其他報價、依目前分潤比例建立訂單。"""
    if offer.status != OfferStatus.PENDING:
        raise OfferAlreadyResolvedError("這個報價已經處理過了")
    req = offer.request
    if req.status != RequestStatus.OPEN:
        raise OfferAlreadyResolvedError("這個需求已經不是開放中狀態")

    shopper_share, seller_share, platform_share = get_shares()

    seller_amount = offer.seller_amount()
    total_amount = round(float(seller_amount) / seller_share, 2)
    shopper_amount = round(total_amount * shopper_share, 2)
    platform_amount = round(total_amount - float(seller_amount) - shopper_amount, 2)

    order = Order(
        request_id=req.id,
        offer_id=offer.id,
        buyer_id=req.buyer_id,
        shopper_id=offer.shopper_id,
        seller_id=offer.listing.seller_id,
        quantity=offer.quantity,
        estimated_days=offer.estimated_days,
        shopper_share=shopper_share,
        seller_share=seller_share,
        platform_share=platform_share,
        total_amount=total_amount,
        shopper_amount=shopper_amount,
        seller_amount=seller_amount,
        platform_amount=platform_amount,
        status=OrderStatus.PENDING_PAYMENT,
    )
    db.session.add(order)

    offer.status = OfferStatus.ACCEPTED
    for other in req.offers:
        if other.id != offer.id and other.status == OfferStatus.PENDING:
            other.status = OfferStatus.REJECTED
            notify(other.shopper_id, "報價未被採用",
                   f"需求「{req.title}」買家選擇了其他代買家的報價。")

    req.status = RequestStatus.ACCEPTED

    notify(offer.shopper_id, "你的報價被接受了！",
           f"需求「{req.title}」，請等待買家完成付款後開始採購。")
    notify(offer.listing.seller_id, "商品被下單了",
           f"你的商品「{offer.listing.name}」被用於一筆新訂單。")

    db.session.commit()
    return order


def mark_order_paid(order: Order):
    if order.status != OrderStatus.PENDING_PAYMENT:
        return
    from app.models import utcnow
    order.status = OrderStatus.PAID
    order.paid_at = utcnow()
    notify(order.shopper_id, "買家已付款",
           f"訂單 #{order.id} 已付款，請開始向賣家採購。")
    db.session.commit()


def mark_order_shopping(order: Order):
    order.status = OrderStatus.SHOPPING
    db.session.commit()


def mark_order_completed(order: Order):
    from app.models import utcnow
    order.status = OrderStatus.COMPLETED
    order.completed_at = utcnow()
    notify(order.shopper_id, "訂單已完成", f"訂單 #{order.id} 買家已確認收到，款項將撥付給你與賣家。")
    notify(order.seller_id, "訂單已完成", f"訂單 #{order.id} 已完成，款項將撥付給你。")
    db.session.commit()
