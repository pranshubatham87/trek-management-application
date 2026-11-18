from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from sqlalchemy import inspect, text


db = SQLAlchemy()

login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Please log in to access this page.'

@login_manager.user_loader
def load_user(user_id):
    from models import User
    return User.query.get(int(user_id))

def init_db(app):
    """Initialize database with Flask app"""
    db.init_app(app)
    login_manager.init_app(app)
    from models.models import Booking, ExportJob, StaffProfile, Trek, User

    with app.app_context():
        db.create_all()
        if 'payment_status' not in {
            column['name'] for column in inspect(db.engine).get_columns('bookings')
        }:
            with db.engine.begin() as connection:
                connection.execute(text(
                    "ALTER TABLE bookings ADD COLUMN payment_status VARCHAR(30) "
                    "NOT NULL DEFAULT 'unpaid'"
                ))

