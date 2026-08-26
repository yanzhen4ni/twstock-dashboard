from flask import render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user

from app.extensions import db
from app.models import User
from app.email_utils import send_verification_email, confirm_verification_token
from . import bp
from .forms import RegisterForm, LoginForm, ResendVerificationForm


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = RegisterForm()
    if form.validate_on_submit():
        user = User(
            name=form.name.data.strip(),
            email=form.email.data.lower().strip(),
            phone=form.phone.data.strip() if form.phone.data else None,
            is_buyer=form.as_buyer.data,
            is_shopper=form.as_shopper.data,
            is_seller=form.as_seller.data,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()

        link = send_verification_email(user)
        flash("註冊成功！我們已寄出驗證信，請完成驗證後即可登入。", "success")
        if not user.email_verified and request.host.startswith(("127.0.0.1", "localhost")):
            flash(f"(開發模式，未設定寄信服務，驗證連結：{link})", "info")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form=form)


@bp.route("/verify/<token>")
def verify_email(token):
    email = confirm_verification_token(token)
    if email is None:
        flash("驗證連結無效或已過期，請重新寄送。", "danger")
        return redirect(url_for("auth.resend_verification"))

    user = User.query.filter_by(email=email).first()
    if user is None:
        flash("找不到對應的帳號。", "danger")
        return redirect(url_for("auth.register"))

    if not user.email_verified:
        user.email_verified = True
        db.session.commit()
    flash("Email 驗證成功，請登入。", "success")
    return redirect(url_for("auth.login"))


@bp.route("/resend-verification", methods=["GET", "POST"])
def resend_verification():
    form = ResendVerificationForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower().strip()).first()
        if user and not user.email_verified:
            link = send_verification_email(user)
            flash("已重新寄送驗證信。", "success")
            if request.host.startswith(("127.0.0.1", "localhost")):
                flash(f"(開發模式，驗證連結：{link})", "info")
        else:
            flash("若該 Email 存在且尚未驗證，我們已寄出驗證信。", "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/resend_verification.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower().strip()).first()
        if user is None or not user.check_password(form.password.data):
            flash("Email 或密碼錯誤。", "danger")
        elif not user.is_active_account:
            flash("此帳號已被停用，請聯絡客服。", "danger")
        elif not user.email_verified:
            flash("請先完成 Email 驗證才能登入。", "warning")
        else:
            login_user(user, remember=form.remember.data)
            flash(f"歡迎回來，{user.name}！", "success")
            next_url = request.args.get("next")
            return redirect(next_url or url_for("main.index"))
    return render_template("auth/login.html", form=form)


@bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("已登出。", "info")
    return redirect(url_for("main.index"))
