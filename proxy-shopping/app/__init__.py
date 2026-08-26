import click
from flask import Flask

from config import Config
from app.extensions import db, migrate, login_manager, csrf, mail
from app.utils import validate_shares_or_raise


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    validate_shares_or_raise(app.config["SHOPPER_SHARE"], app.config["SELLER_SHARE"],
                              app.config["PLATFORM_SHARE"])

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    mail.init_app(app)

    from app.models import User

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    from app.main import bp as main_bp
    from app.auth import bp as auth_bp
    from app.buyer import bp as buyer_bp
    from app.shopper import bp as shopper_bp
    from app.seller import bp as seller_bp
    from app.orders import bp as orders_bp
    from app.admin import bp as admin_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(buyer_bp)
    app.register_blueprint(shopper_bp)
    app.register_blueprint(seller_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(admin_bp)

    register_cli(app)
    return app


def register_cli(app):
    @app.cli.command("create-admin")
    @click.argument("email")
    @click.argument("password")
    @click.option("--name", default="管理員")
    def create_admin(email, password, name):
        """建立一個管理員帳號：flask create-admin admin@example.com yourpassword"""
        from app.models import User

        email = email.lower().strip()
        user = User.query.filter_by(email=email).first()
        if user:
            user.is_admin = True
            user.email_verified = True
            click.echo(f"{email} 已存在，已設為管理員。")
        else:
            user = User(email=email, name=name, is_admin=True, is_buyer=True,
                        email_verified=True)
            user.set_password(password)
            db.session.add(user)
            click.echo(f"已建立管理員帳號 {email}")
        db.session.commit()
