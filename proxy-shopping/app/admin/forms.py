from flask_wtf import FlaskForm
from wtforms import DecimalField, StringField, SubmitField
from wtforms.validators import DataRequired, NumberRange, Length, Optional


class PayoutForm(FlaskForm):
    note = StringField("備註（例如轉帳日期／末五碼）", validators=[Optional(), Length(max=255)])
    submit = SubmitField("標記為已人工撥款")


class ShareSettingsForm(FlaskForm):
    shopper_share = DecimalField("代買家分潤比例", places=4,
                                  validators=[DataRequired(), NumberRange(min=0, max=1)])
    seller_share = DecimalField("賣家分潤比例", places=4,
                                 validators=[DataRequired(), NumberRange(min=0, max=1)])
    platform_share = DecimalField("平台抽成比例", places=4,
                                   validators=[DataRequired(), NumberRange(min=0, max=1)])
    submit = SubmitField("儲存設定")
