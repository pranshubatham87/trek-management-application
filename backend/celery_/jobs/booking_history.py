import csv
import logging
import os
from datetime import datetime

from sqlalchemy.orm import joinedload

from config.database import db
from models.models import Booking, ExportJob, User
from celery_.celery_config import celery

logger = logging.getLogger(__name__)


def _generate_user_booking_history(user_id, job_id):
    job = ExportJob.query.filter_by(id=job_id, user_id=user_id).first()
    if not job:
        return {"message": "Export job not found", "status_code": 404}

    job.status = 'running'
    db.session.commit()
    user = User.query.filter_by(
        id=user_id,
        role='trekker',
        is_active=True,
        is_blacklist=False,
        is_deleted=False,
    ).first()

    if not user:
        job.status = 'failed'
        job.error = 'Active trekker user not found'
        db.session.commit()
        return {"message": job.error, "status_code": 404}

    bookings = (
        Booking.query.options(joinedload(Booking.trek))
        .filter_by(user_id=user_id, is_deleted=False)
        .order_by(Booking.booking_date.desc(), Booking.id.desc())
        .all()
    )

    export_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'instance', 'exports')
    os.makedirs(export_dir, exist_ok=True)

    timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
    file_path = os.path.join(export_dir, f'booking_history_{user_id}_{timestamp}.csv')

    with open(file_path, 'w', newline='', encoding='utf-8') as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(['User_ID', 'Trek_Name', 'Location', 'Booking_Status', 'Booking_Date'])
        for booking in bookings:
            trek = booking.trek
            if not trek:
                continue
            writer.writerow([
                user.id,
                trek.trek_name,
                trek.location,
                booking.status,
                booking.booking_date.isoformat() if booking.booking_date else '',
            ])

    job.status = 'completed'
    job.file_path = file_path
    db.session.commit()
    return {
        "message": "Booking history exported successfully",
        "status_code": 200,
        "job_id": job.id,
    }


@celery.task(
    name="generate_user_booking_history",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={'max_retries': 3},
)
def generate_user_booking_history(user_id, job_id):
    try:
        return _generate_user_booking_history(user_id, job_id)
    except Exception:
        db.session.rollback()
        job = ExportJob.query.filter_by(id=job_id, user_id=user_id).first()
        if job:
            job.status = 'failed'
            job.error = 'Booking history export failed'
            db.session.commit()
        logger.exception('Booking history export failed for job %s', job_id)
        raise
