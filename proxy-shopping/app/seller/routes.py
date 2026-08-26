from flask import render_template, redirect, url_for, flash, abort
from flask_login import login_required, current_user

from app.extensions import db
from app.models import SellerListing, Order
from app.utils import role_required
from . import bp
from .forms import ListingForm


@bp.route("/listings")
@login_required
@role_required("seller")
def my_listings():
    listings = (SellerListing.query.filter_by(seller_id=current_user.id)
                .order_by(SellerListing.created_at.desc()).all())
    return render_template("seller/my_listings.html", listings=listings)


@bp.route("/listings/new", methods=["GET", "POST"])
@login_required
@role_required("seller")
def new_listing():
    form = ListingForm()
    if form.validate_on_submit():
        listing = SellerListing(
            seller_id=current_user.id,
            name=form.name.data.strip(),
            description=form.description.data,
            price=form.price.data,
            stock=form.stock.data,
            is_active=form.is_active.data,
        )
        db.session.add(listing)
        db.session.commit()
        flash("商品已上架。", "success")
        return redirect(url_for("seller.my_listings"))
    return render_template("seller/listing_form.html", form=form, title="新增商品")


@bp.route("/listings/<int:listing_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("seller")
def edit_listing(listing_id):
    listing = SellerListing.query.get_or_404(listing_id)
    if listing.seller_id != current_user.id:
        abort(403)
    form = ListingForm(obj=listing)
    if form.validate_on_submit():
        form.populate_obj(listing)
        db.session.commit()
        flash("商品已更新。", "success")
        return redirect(url_for("seller.my_listings"))
    return render_template("seller/listing_form.html", form=form, title="編輯商品")


@bp.route("/listings/<int:listing_id>/delete", methods=["POST"])
@login_required
@role_required("seller")
def delete_listing(listing_id):
    listing = SellerListing.query.get_or_404(listing_id)
    if listing.seller_id != current_user.id:
        abort(403)
    if listing.offers.count() > 0:
        listing.is_active = False
        db.session.commit()
        flash("這個商品已經有報價/訂單引用過，無法刪除，已改為下架。", "warning")
    else:
        db.session.delete(listing)
        db.session.commit()
        flash("商品已刪除。", "info")
    return redirect(url_for("seller.my_listings"))


@bp.route("/orders")
@login_required
@role_required("seller")
def my_orders():
    orders = (Order.query.filter_by(seller_id=current_user.id)
              .order_by(Order.created_at.desc()).all())
    return render_template("seller/my_orders.html", orders=orders)
