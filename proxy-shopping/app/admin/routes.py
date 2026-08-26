from flask import render_template, redirect, url_for, flash
from flask_login import login_required

from sqlalchemy import func

from app.extensions import db
from app.models import User, ProxyRequest, Offer, Order, OrderStatus, utcnow
from app.utils import role_required, get_shares, set_shares
from . import bp
from .forms import ShareSettingsForm, PayoutForm


@bp.route("/")
@login_required
@role_required("admin")
def dashboard():
    stats = {
        "users": User.query.count(),
        "requests": ProxyRequest.query.count(),
        "offers": Offer.query.count(),
        "orders": Order.query.count(),
    }
    completed_orders = Order.query.filter_by(status=OrderStatus.COMPLETED)
    totals = completed_orders.with_entities(
        func.coalesce(func.sum(Order.total_amount), 0),
        func.coalesce(func.sum(Order.platform_amount), 0),
        func.coalesce(func.sum(Order.shopper_amount), 0),
        func.coalesce(func.sum(Order.seller_amount), 0),
    ).first()
    stats["gmv"], stats["platform_revenue"], stats["shopper_paid"], stats["seller_paid"] = totals

    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(20).all()
    shopper_share, seller_share, platform_share = get_shares()
    return render_template("admin/dashboard.html", stats=stats, recent_orders=recent_orders,
                            shopper_share=shopper_share, seller_share=seller_share,
                            platform_share=platform_share)


@bp.route("/users")
@login_required
@role_required("admin")
def users():
    all_users = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=all_users)


@bp.route("/users/<int:user_id>/toggle-active", methods=["POST"])
@login_required
@role_required("admin")
def toggle_active(user_id):
    user = User.query.get_or_404(user_id)
    user.is_active_account = not user.is_active_account
    db.session.commit()
    flash(f"{user.email} 帳號已{'啟用' if user.is_active_account else '停用'}。", "info")
    return redirect(url_for("admin.users"))


@bp.route("/orders")
@login_required
@role_required("admin")
def orders():
    all_orders = Order.query.order_by(Order.created_at.desc()).all()
    return render_template("admin/orders.html", orders=all_orders)


@bp.route("/orders/<int:order_id>/mark-payout", methods=["POST"])
@login_required
@role_required("admin")
def mark_payout(order_id):
    """目前沒有串接金流商的自動分帳撥款 API，管理員人工轉帳給代買家/賣家後在這裡標記。"""
    order = Order.query.get_or_404(order_id)
    form = PayoutForm()
    if order.status != OrderStatus.COMPLETED:
        flash("只有已完成的訂單才能標記撥款。", "warning")
    elif form.validate_on_submit():
        order.payout_confirmed = True
        order.payout_confirmed_at = utcnow()
        order.payout_note = form.note.data
        db.session.commit()
        flash(f"訂單 #{order.id} 已標記為人工撥款完成。", "success")
    else:
        flash("標記失敗，請重新送出。", "danger")
    return redirect(url_for("admin.orders"))


@bp.route("/settings", methods=["GET", "POST"])
@login_required
@role_required("admin")
def settings():
    shopper_share, seller_share, platform_share = get_shares()
    form = ShareSettingsForm(shopper_share=shopper_share, seller_share=seller_share,
                              platform_share=platform_share)
    if form.validate_on_submit():
        try:
            set_shares(float(form.shopper_share.data), float(form.seller_share.data),
                       float(form.platform_share.data))
        except ValueError as e:
            flash(str(e), "danger")
        else:
            flash("分潤比例已更新（僅影響之後新成立的訂單）。", "success")
            return redirect(url_for("admin.settings"))
    return render_template("admin/settings.html", form=form)
