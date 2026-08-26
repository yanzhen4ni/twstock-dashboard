from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, DecimalField, DateField, SubmitField
from wtforms.validators import DataRequired, Length, Optional, NumberRange


class RequestForm(FlaskForm):
    title = StringField("需求標題", validators=[DataRequired(), Length(max=200)])
    description = TextAreaField("詳細說明（品項、規格、數量等）", validators=[DataRequired()])
    budget = DecimalField("預算參考（選填，新台幣）", validators=[Optional(), NumberRange(min=0)], places=2)
    deadline = DateField("希望收到日期（選填）", validators=[Optional()])
    submit = SubmitField("發布需求")
