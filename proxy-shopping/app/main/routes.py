from flask import render_template
from flask_login import login_required, current_user

from app.extensions import db
from app.models import ProxyRequest, RequestStatus, Notification
from app.utils import get_shares
from . import bp


@bp.route("/")
def index():
    shopper_share, seller_share, platform_share = get_shares()
    open_count = ProxyRequest.query.filter_by(status=RequestStatus.OPEN).count()
    return render_template("main/index.html", shopper_share=shopper_share,
                            seller_share=seller_share, platform_share=platform_share,
                            open_count=open_count)


@bp.route("/notifications")
@login_required
def notifications():
    items = (Notification.query.filter_by(user_id=current_user.id)
             .order_by(Notification.created_at.desc()).limit(50).all())
    unread_ids = [n.id for n in items if not n.is_read]
    if unread_ids:
        Notification.query.filter(Notification.id.in_(unread_ids)).update(
            {"is_read": True}, synchronize_session=False)
        db.session.commit()
    return render_template("main/notifications.html", items=items)
