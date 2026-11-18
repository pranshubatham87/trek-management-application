from config.database import db
from flask_login import UserMixin
from sqlalchemy import DateTime, Integer, String, Date, Boolean, ForeignKey
from datetime import datetime

class User(db.Model):
    __tablename__ = "user_roles"

    id = db.Column(Integer, autoincrement=True, primary_key=True)
    username = db.Column(String(80), nullable=False, unique=True)
    fullname = db.Column(String(120), nullable=False)
    email = db.Column(String(120), nullable=False, unique=True)
    password = db.Column(String(255), nullable=False)
    contact_no = db.Column(String(15), nullable=False, unique=True)
    role = db.Column(String(50), default='trekker', nullable=False)  # trekker, staff, admin
    is_active = db.Column(Boolean, default=False, nullable=False)  # Account activation status
    is_blacklist = db.Column(Boolean, default=False, nullable=False)  # Blacklist status
    is_deleted = db.Column(Boolean, default=False, nullable=False)
    created_at = db.Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    bookings = db.relationship(
        'Booking',
        back_populates='user',
        foreign_keys='Booking.user_id',
        lazy='selectin',
    )
    assigned_treks = db.relationship(
        'Trek',
        back_populates='assigned_staff',
        foreign_keys='Trek.assigned_staff_id',
        lazy='selectin',
    )
    staff_profile = db.relationship(
        'StaffProfile',
        back_populates='user',
        uselist=False,
        cascade='all, delete-orphan',
    )

    def __repr__(self):
        return f"<UserRole {self.username}>"


class StaffProfile(db.Model):
    __tablename__ = "staff_profiles"

    id = db.Column(Integer, autoincrement=True, primary_key=True)
    user_id = db.Column(Integer, ForeignKey('user_roles.id'), nullable=False, unique=True)
    bio = db.Column(String(1000), nullable=False, default='')
    qualifications = db.Column(String(1000), nullable=False, default='')
    emergency_contact = db.Column(String(15), nullable=True)
    created_at = db.Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = db.relationship('User', back_populates='staff_profile')


class ExportJob(db.Model):
    __tablename__ = "export_jobs"

    id = db.Column(String(36), primary_key=True)
    user_id = db.Column(Integer, ForeignKey('user_roles.id'), nullable=False, index=True)
    status = db.Column(String(20), nullable=False, default='queued')
    file_path = db.Column(String(1000), nullable=True)
    error = db.Column(String(500), nullable=True)
    created_at = db.Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class Trek(db.Model):
    __tablename__ = "treks"

    id = db.Column(Integer, autoincrement=True, primary_key=True)
    trek_name = db.Column(String(150), nullable=False, unique=True)
    location = db.Column(String(500), nullable=False)
    difficulty = db.Column(String(50), nullable=False)  # Easy, Medium, Hard
    duration_days = db.Column(Integer, nullable=False)  # Number of days for the trek
    available_slots = db.Column(Integer, nullable=False)
    total_slots = db.Column(Integer, nullable=False)
    assigned_staff_id = db.Column(Integer, ForeignKey('user_roles.id'), nullable=True)
    status = db.Column(String(50), nullable=False, default='pending')  # pending, approved, cancelled
    activity_status = db.Column(String(50), nullable=False, default='closed')  # open, closed, started, completed
    start_date = db.Column(Date, nullable=False)
    end_date = db.Column(Date, nullable=False)
    description = db.Column(String(1000), nullable=False)
    is_deleted = db.Column(Boolean, default=False, nullable=False)
    created_at = db.Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    assigned_staff = db.relationship(
        'User',
        back_populates='assigned_treks',
        foreign_keys=[assigned_staff_id],
    )
    bookings = db.relationship(
        'Booking',
        back_populates='trek',
        foreign_keys='Booking.trek_id',
        lazy='selectin',
    )

    def __repr__(self):
        return f"<Trek {self.trek_name}>"

class Booking(db.Model):
    __tablename__ = "bookings"

    id = db.Column(Integer, autoincrement=True, primary_key=True)
    slot_number = db.Column(Integer, nullable=False, unique=True) # e.g. <trek_name><slot_number><date> (e.g. Everest120230815)
    user_id = db.Column(Integer, ForeignKey('user_roles.id'), nullable=False)
    trek_id = db.Column(Integer, ForeignKey('treks.id'), nullable=False)
    booking_date = db.Column(DateTime, default=datetime.utcnow, nullable=False)
    status = db.Column(String(50), nullable=False, default='pending')  # pending, confirmed, cancelled, completed
    payment_status = db.Column(String(30), nullable=False, default='unpaid')
    is_deleted = db.Column(Boolean, default=False, nullable=False)
    created_at = db.Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = db.relationship(
        'User',
        back_populates='bookings',
        foreign_keys=[user_id],
    )
    trek = db.relationship(
        'Trek',
        back_populates='bookings',
        foreign_keys=[trek_id],
    )

    def __repr__(self):
        return f"<Booking Slot: {self.slot_number}, UserID: {self.user_id}, TrekID: {self.trek_id}>"

