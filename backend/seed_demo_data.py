"""Seed the configured database with test treks, staff accounts, and an admin.

Run from the backend directory with the project's virtual environment active:
    python seed_demo_data.py
"""

from datetime import date, timedelta

from sqlalchemy import or_
from werkzeug.security import generate_password_hash

from app import app
from config.database import db
from models.models import Trek, User


TREK_COUNT = 120
STAFF_COUNT = 25
ADMIN_CREDENTIALS = {
    "username": "seed_admin",
    "fullname": "Default Seed Admin",
    "email": "seed.admin@example.test",
    "contact_no": "+15550000999",
    "password": "Admin@2026!",
}
STAFF_PASSWORD_PREFIX = "Staff@2026-"
LOCATIONS = (
    "North Ridge",
    "Pine Valley",
    "Cedar Pass",
    "Eagle Summit",
    "Silver Lake",
    "Maple Highlands",
    "Granite Trail",
    "Misty Range",
)
DIFFICULTIES = ("Easy", "Medium", "Hard")


def get_or_create_user(*, credentials, role):
    matches = User.query.filter(
        or_(
            User.username == credentials["username"],
            User.email == credentials["email"],
            User.contact_no == credentials["contact_no"],
        )
    ).all()
    if len(matches) > 1:
        raise RuntimeError(f"Seed identity conflicts with multiple users: {credentials['username']}")

    user = matches[0] if matches else User(role=role)
    if user.id is not None and user.role != role:
        raise RuntimeError(f"Seed username already belongs to a non-{role} account: {credentials['username']}")

    user.username = credentials["username"]
    user.fullname = credentials["fullname"]
    user.email = credentials["email"]
    user.contact_no = credentials["contact_no"]
    user.password = generate_password_hash(credentials["password"])
    user.role = role
    user.is_active = True
    user.is_blacklist = False
    user.is_deleted = False
    db.session.add(user)
    db.session.flush()
    return user


def seed():
    database_uri = app.config.get("SQLALCHEMY_DATABASE_URI")
    if not database_uri:
        raise RuntimeError("SQLALCHEMY_DATABASE_URI is not configured; refusing to seed.")
    if database_uri in ("sqlite://", "sqlite:///:memory:"):
        raise RuntimeError("The configured database is in-memory SQLite; refusing to seed.")

    with app.app_context():
        try:
            admin = get_or_create_user(credentials=ADMIN_CREDENTIALS, role="admin")
            staff = []
            for number in range(1, STAFF_COUNT + 1):
                username = f"seed_staff_{number:03d}"
                staff.append(get_or_create_user(
                    credentials={
                        "username": username,
                        "fullname": f"Seed Staff {number:03d}",
                        "email": f"{username}@example.test",
                        "contact_no": f"+1555000{number:04d}",
                        "password": f"{STAFF_PASSWORD_PREFIX}{number:03d}!",
                    },
                    role="staff",
                ))

            first_start_date = date.today() + timedelta(days=30)
            for number in range(1, TREK_COUNT + 1):
                trek_name = f"Seeded Alpine Trek {number:03d}"
                start_date = first_start_date + timedelta(days=number - 1)
                trek = Trek.query.filter_by(trek_name=trek_name).first()
                if trek is None:
                    trek = Trek(trek_name=trek_name)

                trek.location = LOCATIONS[(number - 1) % len(LOCATIONS)]
                trek.difficulty = DIFFICULTIES[(number - 1) % len(DIFFICULTIES)]
                trek.duration_days = 2 + (number % 7)
                trek.total_slots = 12
                trek.available_slots = 12
                trek.assigned_staff_id = staff[(number - 1) % len(staff)].id
                trek.status = "approved"
                trek.activity_status = "open"
                trek.start_date = start_date
                trek.end_date = start_date + timedelta(days=trek.duration_days - 1)
                trek.description = f"Seeded sample trek route {number:03d}."
                trek.is_deleted = False
                db.session.add(trek)

            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

    print(f"Seeded {TREK_COUNT} treks, {STAFF_COUNT} staff accounts, and 1 admin in the configured database.")
    print(f"Admin login: {ADMIN_CREDENTIALS['email']} / {ADMIN_CREDENTIALS['password']}")
    print("Staff logins: seed_staff_001 through seed_staff_025")
    print(f"Staff emails: seed_staff_NNN@example.test; passwords: {STAFF_PASSWORD_PREFIX}NNN!")


if __name__ == "__main__":
    seed()
