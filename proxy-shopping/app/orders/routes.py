from flask import render_template, redirect, url_for, flash, request, abort, current_app
from flask_login import login_required, current_user

from app.extensions import db, csrf
from app.models import Order, Payment, OrderStatus, PaymentStatus
from app.payments import get_provider
from . import bp
from .services import mark_order_paid, mark_order_shopping, mark_order_completed


def _ensure_can_view(order):
    allowed_ids = {order.buyer_id, order.shopper_id, order.seller_id}
    if not (current_user.id in allowed_ids or current_user.is_admin):
        abort(403)


@bp.route("/<int:order_id>")
@login_required
def detail(order_id):
    order = Order.query.get_or_404(order_id)
    _ensure_can_view(order)
    return render_template("orders/detail.html", order=order)


@bp.route("/<int:order_id>/checkout", methods=["POST"])
@login_required
def checkout(order_id):
    order = Order.query.get_or_404(order_id)
    if current_user.id != order.buyer_id:
        abort(403)
    if order.status != OrderStatus.PENDING_PAYMENT:
        flash("這筆訂單目前不需要付款。", "warning")
        return redirect(url_for("orders.detail", order_id=order.id))

    provider = get_provider()
    result = provider.create_checkout(order)

    payment = Payment(
        order_id=order.id,
        provider=provider.name,
        provider_reference=result.provider_reference,
        amount=order.total_amount,
        status=PaymentStatus.PENDING,
    )
    db.session.add(payment)
    db.session.commit()

    if result.post_fields:
        # 有些金流商（如藍新 NewebPay）的收銀台參數只能用 POST body 帶過去，
        # 沒辦法用一般的 302 導向網址，改渲染一個會自動送出的中繼頁面。
        return render_template("orders/checkout_redirect.html",
                                post_url=result.post_url, post_fields=result.post_fields)
    return redirect(result.redirect_url)


@bp.route("/mock-checkout/<int:order_id>", methods=["GET", "POST"])
@login_required
def mock_checkout(order_id):
    """開發用假付款頁：僅在 PAYMENT_PROVIDER=mock 時使用，不會有真實金流。"""
    order = Order.query.get_or_404(order_id)
    if current_user.id != order.buyer_id:
        abort(403)
    reference = request.args.get("reference") or request.form.get("reference")
    payment = Payment.query.filter_by(order_id=order.id, provider_reference=reference).first_or_404()

    if request.method == "POST":
        if payment.status == PaymentStatus.PENDING:
            payment.status = PaymentStatus.SUCCEEDED
            db.session.commit()
            mark_order_paid(order)
            flash("（模擬）付款成功！", "success")
        return redirect(url_for("orders.detail", order_id=order.id))

    return render_template("orders/mock_checkout.html", order=order, payment=payment)


def _handle_webhook_event(event):
    payment = Payment.query.filter_by(provider_reference=event.provider_reference).first()
    if payment is None:
        return None
    if event.succeeded and payment.status != PaymentStatus.SUCCEEDED:
        payment.status = PaymentStatus.SUCCEEDED
        payment.raw_payload = event.raw_payload
        db.session.commit()
        mark_order_paid(payment.order)
    elif not event.succeeded:
        payment.status = PaymentStatus.FAILED
        payment.raw_payload = event.raw_payload
        db.session.commit()
    return payment


@bp.route("/stripe/webhook", methods=["POST"])
@csrf.exempt
def stripe_webhook():
    provider = get_provider()
    if provider.name != "stripe":
        abort(404)
    try:
        event = provider.parse_webhook(request)
    except Exception as e:
        current_app.logger.warning("stripe webhook 驗證失敗：%s", e)
        return {"error": "invalid signature"}, 400

    _handle_webhook_event(event)
    return {"status": "ok"}, 200


@bp.route("/newebpay/notify", methods=["POST"])
@csrf.exempt
def newebpay_notify():
    """藍新 NewebPay 背景通知（server 對 server）。依他們的規範，收到後必須回傳純文字 "1|OK"，
    否則藍新會判定失敗並重試通知。"""
    provider = get_provider()
    if provider.name != "newebpay":
        abort(404)
    try:
        event = provider.parse_webhook(request)
    except Exception as e:
        current_app.logger.warning("newebpay notify 驗證失敗：%s", e)
        return "0|FAIL", 400

    _handle_webhook_event(event)
    return "1|OK", 200


@bp.route("/newebpay/return", methods=["GET", "POST"])
@csrf.exempt
def newebpay_return():
    """藍新 NewebPay 讓買家付款完成後，瀏覽器導回站內的頁面（僅供顯示用，
    訂單是否真的付款成功以 /newebpay/notify 的背景通知為準）。"""
    try:
        order_id = int(request.args.get("order_id"))
    except (TypeError, ValueError):
        return redirect(url_for("main.index"))
    return redirect(url_for("orders.detail", order_id=order_id))


@bp.route("/<int:order_id>/start-shopping", methods=["POST"])
@login_required
def start_shopping(order_id):
    order = Order.query.get_or_404(order_id)
    if current_user.id != order.shopper_id:
        abort(403)
    if order.status != OrderStatus.PAID:
        flash("訂單尚未付款完成。", "warning")
        return redirect(url_for("orders.detail", order_id=order.id))
    mark_order_shopping(order)
    flash("已標記為採購中。", "success")
    return redirect(url_for("orders.detail", order_id=order.id))


@bp.route("/<int:order_id>/confirm-received", methods=["POST"])
@login_required
def confirm_received(order_id):
    order = Order.query.get_or_404(order_id)
    if current_user.id != order.buyer_id:
        abort(403)
    if order.status not in (OrderStatus.PAID, OrderStatus.SHOPPING):
        flash("目前狀態無法確認完成。", "warning")
        return redirect(url_for("orders.detail", order_id=order.id))
    mark_order_completed(order)
    flash("已確認收到，訂單完成！款項將撥付給代買家與賣家。", "success")
    return redirect(url_for("orders.detail", order_id=order.id))
