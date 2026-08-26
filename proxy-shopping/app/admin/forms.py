from flask_wtf import FlaskForm
from wtforms import DecimalField, SubmitField
from wtforms.validators import DataRequired, NumberRange


class ShareSettingsForm(FlaskForm):
    shopper_share = DecimalField("代買家分潤比例", places=4,
                                  validators=[DataRequired(), NumberRange(min=0, max=1)])
    seller_share = DecimalField("賣家分潤比例", places=4,
                                 validators=[DataRequired(), NumberRange(min=0, max=1)])
    platform_share = DecimalField("平台抽成比例", places=4,
                                   validators=[DataRequired(), NumberRange(min=0, max=1)])
    submit = SubmitField("儲存設定")
