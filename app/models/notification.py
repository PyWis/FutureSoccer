"""Notifiche in-app/email e lock distribuito dello scheduler."""
from datetime import datetime

from app import db


class Notification(db.Model):
    """In-app notification (also e-mailed when the user opted in).

    dedupe_key makes every producer idempotent: the scheduler may evaluate the
    same condition many times, but each (user, key) is stored only once."""
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'),
                        nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False, default='info')  # match|auction|sponsor|info
    text = db.Column(db.String(300), nullable=False)
    link = db.Column(db.String(200), nullable=True)
    dedupe_key = db.Column(db.String(120), nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    emailed = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint('user_id', 'dedupe_key', name='uq_notification_user_key'),
    )


class SchedulerLock(db.Model):
    """Lease-based lock so only one process runs a scheduler tick, even with
    several web workers or a dedicated worker process (see app/scheduler.py)."""
    __tablename__ = 'scheduler_locks'
    name = db.Column(db.String(50), primary_key=True)
    owner = db.Column(db.String(100), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
