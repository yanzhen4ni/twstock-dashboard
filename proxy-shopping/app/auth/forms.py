from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, ValidationError

from app.models import User


class RegisterForm(FlaskForm):
    name = StringField("姓名 / 暱稱", validators=[DataRequired(), Length(max=100)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=255)])
    phone = StringField("手機號碼")
    password = PasswordField("密碼", validators=[DataRequired(), Length(min=8, message="密碼至少 8 碼")])
    confirm = PasswordField("確認密碼", validators=[DataRequired(), EqualTo("password", message="兩次密碼不一致")])

    as_buyer = BooleanField("我要當買家（發布代購需求）", default=True)
    as_shopper = BooleanField("我要當代買家（幫忙採購賺服務費）")
    as_seller = BooleanField("我要當賣家（上架商品）")

    submit = SubmitField("註冊")

    def validate_email(self, field):
        if User.query.filter_by(email=field.data.lower().strip()).first():
            raise ValidationError("這個 Email 已經註冊過了")

    def validate_as_buyer(self, field):
        if not (self.as_buyer.data or self.as_shopper.data or self.as_seller.data):
            raise ValidationError("請至少選擇一個角色")


class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email()])
    password = PasswordField("密碼", validators=[DataRequired()])
    remember = BooleanField("記住我")
    submit = SubmitField("登入")


class ResendVerificationForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email()])
    submit = SubmitField("重新寄送驗證信")
