"""Add optimistic concurrency guards and transactional outbox.

Revision ID: c741d8f6a20b
Revises: a8fa019ff1ea
Create Date: 2026-11-19
"""
from alembic import op
import sqlalchemy as sa


revision = 'c741d8f6a20b'
down_revision = 'a8fa019ff1ea'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    invalid_inventory = bind.execute(
        sa.text(
            'SELECT id FROM treks '
            'WHERE available_slots < 0 OR total_slots < available_slots OR total_slots <= 0 '
            'LIMIT 1'
        )
    ).first()
    if invalid_inventory:
        raise RuntimeError(
            'Cannot add inventory constraints: a trek has invalid slot counts. '
            'Correct the data and retry the migration.'
        )

    duplicate_active_booking = bind.execute(
        sa.text(
            'SELECT user_id, trek_id FROM bookings '
            "WHERE is_deleted = false AND lower(status) <> 'cancelled' "
            'GROUP BY user_id, trek_id HAVING count(*) > 1 LIMIT 1'
        )
    ).first()
    if duplicate_active_booking:
        raise RuntimeError(
            'Cannot add the active-booking constraint: duplicate active bookings exist. '
            'Resolve the duplicates and retry the migration.'
        )
    invalid_payment = bind.execute(
        sa.text(
            "SELECT id FROM payments WHERE amount <= 0 "
            "OR status NOT IN ('created', 'pending', 'paid', 'failed', 'ambiguous') "
            'LIMIT 1'
        )
    ).first()
    if invalid_payment:
        raise RuntimeError(
            'Cannot add payment constraints: an existing payment has an invalid amount or state. '
            'Correct the data and retry the migration.'
        )

    op.add_column(
        'user_roles',
        sa.Column('version_id', sa.Integer(), nullable=False, server_default='1'),
    )
    op.add_column(
        'treks',
        sa.Column('version_id', sa.Integer(), nullable=False, server_default='1'),
    )
    op.add_column(
        'bookings',
        sa.Column('version_id', sa.Integer(), nullable=False, server_default='1'),
    )

    with op.batch_alter_table('treks') as batch_op:
        batch_op.create_check_constraint(
            'ck_treks_available_slots_nonnegative',
            'available_slots >= 0',
        )
        batch_op.create_check_constraint(
            'ck_treks_total_slots_gte_available',
            'total_slots >= available_slots',
        )
        batch_op.create_check_constraint(
            'ck_treks_total_slots_positive',
            'total_slots > 0',
        )

    with op.batch_alter_table('payments') as batch_op:
        batch_op.create_check_constraint('ck_payments_amount_positive', 'amount > 0')
        batch_op.create_check_constraint(
            'ck_payments_status_valid',
            "status IN ('created', 'pending', 'paid', 'failed', 'ambiguous')",
        )

    op.create_index(
        'ix_treks_browse',
        'treks',
        ['status', 'activity_status', 'is_deleted', 'start_date'],
    )
    op.create_index(
        'ix_bookings_user_history',
        'bookings',
        ['user_id', 'is_deleted', 'booking_date'],
    )
    op.create_index(
        'ix_bookings_trek_status',
        'bookings',
        ['trek_id', 'is_deleted', 'status'],
    )
    op.create_index(
        'uq_active_booking_user_trek',
        'bookings',
        ['user_id', 'trek_id'],
        unique=True,
        postgresql_where=sa.text(
            "is_deleted = false AND lower(status) <> 'cancelled'"
        ),
        sqlite_where=sa.text(
            "is_deleted = 0 AND lower(status) <> 'cancelled'"
        ),
    )

    op.create_table(
        'outbox_events',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('event_type', sa.String(length=100), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='pending'),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('available_at', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('dispatched_at', sa.DateTime(), nullable=True),
        sa.Column('last_error', sa.String(length=500), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint(
            "status IN ('pending', 'dispatched', 'dead_letter')",
            name='ck_outbox_events_status_valid',
        ),
        sa.CheckConstraint('attempts >= 0', name='ck_outbox_events_attempts_nonnegative'),
    )
    op.create_index('ix_outbox_events_status', 'outbox_events', ['status'])
    op.create_index('ix_outbox_events_available_at', 'outbox_events', ['available_at'])


def downgrade():
    op.drop_index('ix_outbox_events_available_at', table_name='outbox_events')
    op.drop_index('ix_outbox_events_status', table_name='outbox_events')
    op.drop_table('outbox_events')
    op.drop_index('uq_active_booking_user_trek', table_name='bookings')
    op.drop_index('ix_bookings_trek_status', table_name='bookings')
    op.drop_index('ix_bookings_user_history', table_name='bookings')
    op.drop_index('ix_treks_browse', table_name='treks')

    with op.batch_alter_table('payments') as batch_op:
        batch_op.drop_constraint('ck_payments_status_valid', type_='check')
        batch_op.drop_constraint('ck_payments_amount_positive', type_='check')

    with op.batch_alter_table('treks') as batch_op:
        batch_op.drop_constraint('ck_treks_total_slots_positive', type_='check')
        batch_op.drop_constraint('ck_treks_total_slots_gte_available', type_='check')
        batch_op.drop_constraint('ck_treks_available_slots_nonnegative', type_='check')

    op.drop_column('bookings', 'version_id')
    op.drop_column('treks', 'version_id')
    op.drop_column('user_roles', 'version_id')
