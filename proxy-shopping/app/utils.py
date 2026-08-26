from functools import wraps

from flask import current_app, abort, flash, redirect, url_for
from flask_login import current_user

from app.extensions import db
from app.models import PlatformSetting, Notification

SHARE_KEYS = ("SHOPPER_SHARE", "SELLER_SHARE", "PLATFORM_SHARE")


def get_shares():
    """回傳 (shopper_share, seller_share, platform_share)。
    後台設定的值優先於 .env / config，方便管理員即時調整。
    """
    rows = {row.key: row.value for row in PlatformSetting.query.filter(
        PlatformSetting.key.in_(SHARE_KEYS)
    )}
    shares = {}
    for key in SHARE_KEYS:
        if key in rows:
            shares[key] = float(rows[key])
        else:
            shares[key] = float(current_app.config[key])
    return shares["SHOPPER_SHARE"], shares["SELLER_SHARE"], shares["PLATFORM_SHARE"]


def set_shares(shopper_share, seller_share, platform_share):
    total = round(shopper_share + seller_share + platform_share, 6)
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"三方比例總和必須是 1.0，目前是 {total}")
    for key, value in zip(SHARE_KEYS, (shopper_share, seller_share, platform_share)):
        row = db.session.get(PlatformSetting, key)
        if row is None:
            row = PlatformSetting(key=key, value=str(value))
            db.session.add(row)
        else:
            row.value = str(value)
    db.session.commit()


def validate_shares_or_raise(shopper_share, seller_share, platform_share):
    total = round(shopper_share + seller_share + platform_share, 6)
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"SHOPPER_SHARE + SELLER_SHARE + PLATFORM_SHARE 必須等於 1.0（目前 {total}）")


def role_required(*roles):
    """roles 例如 'buyer', 'shopper', 'seller', 'admin'。使用者需具備其中至少一個角色。"""
    flag_map = {
        "buyer": "is_buyer",
        "shopper": "is_shopper",
        "seller": "is_seller",
        "admin": "is_admin",
    }

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                flash("請先登入。", "warning")
                return redirect(url_for("auth.login"))
            if not any(getattr(current_user, flag_map[r], False) for r in roles):
                abort(403)
            return view_func(*args, **kwargs)
        return wrapped
    return decorator


def notify(user_id, title, body="", link=None):
    n = Notification(user_id=user_id, title=title, body=body, link=link)
    db.session.add(n)
    return n
