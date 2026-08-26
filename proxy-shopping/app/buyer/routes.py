from flask import render_template, redirect, url_for, flash, abort
from flask_login import login_required, current_user

from app.extensions import db
from app.models import ProxyRequest, Offer, RequestStatus, OfferStatus
from app.utils import role_required, get_shares
from app.orders.services import accept_offer, OfferAlreadyResolvedError
from . import bp
from .forms import RequestForm


@bp.route("/requests")
@login_required
@role_required("buyer")
def my_requests():
    requests = (ProxyRequest.query.filter_by(buyer_id=current_user.id)
                .order_by(ProxyRequest.created_at.desc()).all())
    return render_template("buyer/my_requests.html", requests=requests)


@bp.route("/requests/new", methods=["GET", "POST"])
@login_required
@role_required("buyer")
def new_request():
    form = RequestForm()
    if form.validate_on_submit():
        req = ProxyRequest(
            buyer_id=current_user.id,
            title=form.title.data.strip(),
            description=form.description.data.strip(),
            budget=form.budget.data,
            deadline=form.deadline.data,
        )
        db.session.add(req)
        db.session.commit()
        flash("需求已發布，等待代買家回覆吧！", "success")
        return redirect(url_for("buyer.request_detail", request_id=req.id))
    return render_template("buyer/new_request.html", form=form)


@bp.route("/requests/<int:request_id>")
@login_required
def request_detail(request_id):
    req = ProxyRequest.query.get_or_404(request_id)
    if req.buyer_id != current_user.id and not current_user.is_admin:
        abort(403)
    offers = req.offers.order_by(Offer.created_at.asc()).all()
    shopper_share, seller_share, platform_share = get_shares()
    offer_totals = {o.id: o.total_amount(seller_share) for o in offers}
    return render_template("buyer/request_detail.html", req=req, offers=offers,
                            offer_totals=offer_totals)


@bp.route("/requests/<int:request_id>/cancel", methods=["POST"])
@login_required
def cancel_request(request_id):
    req = ProxyRequest.query.get_or_404(request_id)
    if req.buyer_id != current_user.id:
        abort(403)
    if req.status != RequestStatus.OPEN:
        flash("只有開放中的需求可以取消。", "warning")
        return redirect(url_for("buyer.request_detail", request_id=req.id))
    req.status = RequestStatus.CANCELLED
    for o in req.offers.filter_by(status=OfferStatus.PENDING):
        o.status = OfferStatus.WITHDRAWN
    db.session.commit()
    flash("需求已取消。", "info")
    return redirect(url_for("buyer.my_requests"))


@bp.route("/offers/<int:offer_id>/accept", methods=["POST"])
@login_required
def accept(offer_id):
    offer = Offer.query.get_or_404(offer_id)
    if offer.request.buyer_id != current_user.id:
        abort(403)
    try:
        order = accept_offer(offer)
    except OfferAlreadyResolvedError as e:
        flash(str(e), "warning")
        return redirect(url_for("buyer.request_detail", request_id=offer.request_id))
    flash("已接受報價，請完成付款以成立訂單。", "success")
    return redirect(url_for("orders.detail", order_id=order.id))
