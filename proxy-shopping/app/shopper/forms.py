from flask_wtf import FlaskForm
from wtforms import SelectField, IntegerField, TextAreaField, SubmitField
from wtforms.validators import DataRequired, NumberRange


class OfferForm(FlaskForm):
    listing_id = SelectField("引用的賣家商品", coerce=int, validators=[DataRequired()])
    quantity = IntegerField("數量", default=1, validators=[DataRequired(), NumberRange(min=1, max=999)])
    estimated_days = IntegerField("預計需要天數", validators=[DataRequired(), NumberRange(min=1, max=180)])
    note = TextAreaField("備註（選填）")
    submit = SubmitField("送出報價")
