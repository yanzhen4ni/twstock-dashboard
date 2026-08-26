from flask import Blueprint

bp = Blueprint("shopper", __name__, url_prefix="/shopper")

from . import routes  # noqa: E402,F401
