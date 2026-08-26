from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, DecimalField, IntegerField, BooleanField, SubmitField
from wtforms.validators import DataRequired, Length, NumberRange


class ListingForm(FlaskForm):
    name = StringField("商品名稱", validators=[DataRequired(), Length(max=200)])
    description = TextAreaField("商品說明")
    price = DecimalField("價格（新台幣，你實際會收到的金額）", places=2,
                          validators=[DataRequired(), NumberRange(min=0.01)])
    stock = IntegerField("庫存數量", default=0, validators=[DataRequired(), NumberRange(min=0)])
    is_active = BooleanField("上架中（讓代買家可以看到並引用）", default=True)
    submit = SubmitField("儲存")
