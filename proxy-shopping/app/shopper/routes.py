from flask import render_template, redirect, url_for, flash, abort
from flask_login import login_required, current_user

from app.extensions import db
from app.models import ProxyRequest, Offer, SellerListing, Order, RequestStatus, OfferStatus
from app.utils import role_required, get_shares
from . import bp
from .forms import OfferForm


@bp.route("/requests")
@login_required
@role_required("shopper")
def browse_requests():
    requests = (ProxyRequest.query.filter_by(status=RequestStatus.OPEN)
                .order_by(ProxyRequest.created_at.desc()).all())
    return render_template("shopper/browse_requests.html", requests=requests)


@bp.route("/requests/<int:request_id>", methods=["GET", "POST"])
@login_required
@role_required("shopper")
def request_detail(request_id):
    req = ProxyRequest.query.get_or_404(request_id)
    listings = SellerListing.query.filter_by(is_active=True).order_by(SellerListing.name).all()

    form = OfferForm()
    form.listing_id.choices = [(l.id, f"{l.name}｜NT${l.price}｜{l.seller.name}") for l in listings]

    shopper_share, seller_share, platform_share = get_shares()
    preview_total = None

    if not listings:
        flash("目前還沒有任何賣家商品可以引用，請先請賣家上架商品。", "warning")
    elif req.status != RequestStatus.OPEN:
        flash("這個需求已經不是開放中狀態，無法報價。", "warning")
    elif form.validate_on_submit():
        existing = Offer.query.filter_by(request_id=req.id, shopper_id=current_user.id,
                                          status=OfferStatus.PENDING).first()
        if existing:
            flash("你已經對這個需求送出過報價了，請先撤回再重新報價。", "warning")
        else:
            offer = Offer(
                request_id=req.id,
                shopper_id=current_user.id,
                listing_id=form.listing_id.data,
                quantity=form.quantity.data,
                estimated_days=form.estimated_days.data,
                note=form.note.data,
            )
            db.session.add(offer)
            db.session.commit()
            flash("報價已送出！", "success")
            return redirect(url_for("shopper.my_offers"))

    my_offers = req.offers.filter_by(shopper_id=current_user.id).all()
    return render_template("shopper/request_detail.html", req=req, form=form,
                            my_offers=my_offers, seller_share=seller_share)


@bp.route("/offers")
@login_required
@role_required("shopper")
def my_offers():
    offers = (Offer.query.filter_by(shopper_id=current_user.id)
              .order_by(Offer.created_at.desc()).all())
    shopper_share, seller_share, _ = get_shares()
    totals = {o.id: o.total_amount(seller_share) for o in offers}
    return render_template("shopper/my_offers.html", offers=offers, totals=totals,
                            shopper_share=shopper_share)


@bp.route("/offers/<int:offer_id>/withdraw", methods=["POST"])
@login_required
@role_required("shopper")
def withdraw_offer(offer_id):
    offer = Offer.query.get_or_404(offer_id)
    if offer.shopper_id != current_user.id:
        abort(403)
    if offer.status != OfferStatus.PENDING:
        flash("只有待處理的報價可以撤回。", "warning")
    else:
        offer.status = OfferStatus.WITHDRAWN
        db.session.commit()
        flash("報價已撤回。", "info")
    return redirect(url_for("shopper.my_offers"))


@bp.route("/orders")
@login_required
@role_required("shopper")
def my_orders():
    orders = (Order.query.filter_by(shopper_id=current_user.id)
              .order_by(Order.created_at.desc()).all())
    return render_template("shopper/my_orders.html", orders=orders)
