import html
import os
from datetime import datetime, timedelta

from sqlalchemy import func

from config.database import db
from models.models import Booking, Trek, User
from celery_.celery_config import celery


@celery.task(name="admin_monthly_report")
def generate_monthly_report(admin_id, previous_month=False):
    """Generate an HTML activity report for the current or previous month."""
    admin = User.query.filter_by(
        id=admin_id,
        role='admin',
        is_active=True,
        is_blacklist=False,
        is_deleted=False,
    ).first()

    if not admin:
        return {
            "message": "Admin not found",
            "status_code": 403,
        }

    today = datetime.utcnow().date()
    month_start = today.replace(day=1)
    if previous_month:
        month_start = (month_start - timedelta(days=1)).replace(day=1)
    next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)

    treks_conducted = (
        db.session.query(func.count(Trek.id))
        .filter(
            Trek.activity_status == 'completed',
            Trek.is_deleted.is_(False),
            Trek.end_date >= month_start,
            Trek.end_date < next_month,
        )
        .scalar() or 0
    )

    users_participated = (
        db.session.query(func.count(func.distinct(Booking.user_id)))
        .join(Trek, Booking.trek_id == Trek.id)
        .filter(
            func.lower(Booking.status).in_(('confirmed', 'completed')),
            Booking.is_deleted.is_(False),
            Trek.activity_status == 'completed',
            Trek.is_deleted.is_(False),
            Trek.end_date >= month_start,
            Trek.end_date < next_month,
        )
        .scalar() or 0
    )

    popular_treks = (
        db.session.query(
            Trek.trek_name,
            func.count(Booking.id).label('booking_count'),
        )
        .join(Booking, Trek.id == Booking.trek_id)
        .filter(
            func.lower(Booking.status).in_(('confirmed', 'completed')),
            Booking.is_deleted.is_(False),
            Trek.is_deleted.is_(False),
            Trek.start_date >= month_start,
            Trek.start_date < next_month,
        )
        .group_by(Trek.id, Trek.trek_name)
        .order_by(func.count(Booking.id).desc())
        .limit(5)
        .all()
    )

    export_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'instance', 'reports')
    os.makedirs(export_dir, exist_ok=True)

    timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
    file_path = os.path.join(export_dir, f'monthly_report_{admin_id}_{timestamp}.html')
    popular_rows = ''.join(
        f'<tr><td>{html.escape(trek_name)}</td><td>{booking_count}</td></tr>'
        for trek_name, booking_count in popular_treks
    ) or '<tr><td colspan="2">No bookings</td></tr>'
    report = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Trekking report - {month_start.strftime('%B %Y')}</title>
<style>body{{font:16px sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#24313c}}
table{{border-collapse:collapse;width:100%;margin:1rem 0}}th,td{{border:1px solid #ccd5dc;padding:.65rem;text-align:left}}
th{{background:#f1f5f8}}.metrics{{display:flex;gap:1rem;flex-wrap:wrap}}.metric{{padding:1rem;border:1px solid #ccd5dc;border-radius:.5rem;min-width:12rem}}</style>
</head><body><h1>Monthly trekking activity report</h1>
<p>Report month: {month_start.strftime('%B %Y')}</p>
<div class="metrics"><section class="metric"><h2>Treks conducted</h2><p>{treks_conducted}</p></section>
<section class="metric"><h2>Participants</h2><p>{users_participated}</p></section></div>
<h2>Popular treks</h2><table><thead><tr><th>Trek</th><th>Participants</th></tr></thead>
<tbody>{popular_rows}</tbody></table></body></html>"""
    with open(file_path, 'w', encoding='utf-8') as report_file:
        report_file.write(report)

    return {
        "message": "Monthly report generated successfully",
        "status_code": 200,
        "file_path": file_path,
        "month": month_start.strftime('%B %Y'),
    }


    