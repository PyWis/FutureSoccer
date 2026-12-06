"""match engine v2 (tactics, talents), notifications, scheduler lock, onboarding

Revision ID: b2c3d4e5f6a8
Revises: a1c2e3f4b5d6
Create Date: 2099-12-06 00:00:00.000000

Idempotent: create_app() runs db.create_all(), which may already have created
the new tables, so every step checks the live schema first.
"""
from alembic import op
import sqlalchemy as sa


revision = 'b2c3d4e5f6a8'
down_revision = 'a1c2e3f4b5d6'
branch_labels = None
depends_on = None


def _cols(table):
    return {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}


def _tables():
    return set(sa.inspect(op.get_bind()).get_table_names())


NEW_COLUMNS = [
    ('team_formations', sa.Column('tactic', sa.String(length=20), nullable=True, server_default='equilibrato')),
    ('players', sa.Column('potential', sa.Float(), nullable=True)),
    ('team_weekly_offers', sa.Column('offer_potential', sa.Float(), nullable=True)),
    ('users', sa.Column('notify_email', sa.Boolean(), nullable=False, server_default=sa.true())),
    ('users', sa.Column('onboarding_dismissed', sa.Boolean(), nullable=False, server_default=sa.false())),
]


def upgrade():
    for table, col in NEW_COLUMNS:
        if col.name not in _cols(table):
            with op.batch_alter_table(table, schema=None) as batch_op:
                batch_op.add_column(col.copy())

    tables = _tables()
    if 'notifications' not in tables:
        op.create_table(
            'notifications',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
            sa.Column('kind', sa.String(length=20), nullable=False, server_default='info'),
            sa.Column('text', sa.String(length=300), nullable=False),
            sa.Column('link', sa.String(length=200), nullable=True),
            sa.Column('dedupe_key', sa.String(length=120), nullable=False),
            sa.Column('is_read', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('emailed', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint('user_id', 'dedupe_key', name='uq_notification_user_key'),
        )
        op.create_index('ix_notifications_user_id', 'notifications', ['user_id'])
        op.create_index('ix_notifications_is_read', 'notifications', ['is_read'])
    if 'scheduler_locks' not in tables:
        op.create_table(
            'scheduler_locks',
            sa.Column('name', sa.String(length=50), primary_key=True),
            sa.Column('owner', sa.String(length=100), nullable=False),
            sa.Column('expires_at', sa.DateTime(), nullable=False),
        )


def downgrade():
    tables = _tables()
    if 'scheduler_locks' in tables:
        op.drop_table('scheduler_locks')
    if 'notifications' in tables:
        op.drop_table('notifications')
    for table, col in reversed(NEW_COLUMNS):
        if col.name in _cols(table):
            with op.batch_alter_table(table, schema=None) as batch_op:
                batch_op.drop_column(col.name)
