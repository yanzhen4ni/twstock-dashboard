from flask import current_app, url_for
from flask_mail import Message
from itsdangerous import URLSafeTimedSerializer

from app.extensions import mail

VERIFY_SALT = "email-verify"
VERIFY_MAX_AGE = 60 * 60 * 24  # 24 小時


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


def generate_verification_token(email):
    return _serializer().dumps(email, salt=VERIFY_SALT)


def confirm_verification_token(token, max_age=VERIFY_MAX_AGE):
    try:
        return _serializer().loads(token, salt=VERIFY_SALT, max_age=max_age)
    except Exception:
        return None


def send_verification_email(user):
    token = generate_verification_token(user.email)
    link = url_for("auth.verify_email", token=token, _external=True)

    if not (current_app.config.get("MAIL_SERVER") and current_app.config.get("MAIL_USERNAME")):
        # 未設定完整 SMTP 帳密：不中斷註冊流程，改為印在 server log 方便開發測試。
        current_app.logger.info("[驗證信-未設定 SMTP，僅記錄] %s -> %s", user.email, link)
        return link

    msg = Message(
        subject="請驗證你的代購網站帳號",
        recipients=[user.email],
        body=f"哈囉 {user.name}，\n\n請點擊以下連結完成 Email 驗證（24 小時內有效）：\n{link}\n",
    )
    try:
        mail.send(msg)
    except Exception as e:  # pragma: no cover - 寄信失敗不應讓註冊整個失敗
        current_app.logger.warning("驗證信寄送失敗：%s，連結：%s", e, link)
    return link
