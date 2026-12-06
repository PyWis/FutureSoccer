"""Centro notifiche, API per le notifiche del browser e file PWA."""
import os

from flask import (Blueprint, render_template, redirect, url_for, request, jsonify,
                   send_from_directory, current_app, flash)
from flask_login import login_required, current_user

from app import db
from app.models.notification import Notification

notifications_bp = Blueprint('notifications', __name__)
pwa_bp = Blueprint('pwa', __name__)


@notifications_bp.route('/')
@login_required
def index():
    items = (Notification.query.filter_by(user_id=current_user.id)
             .order_by(Notification.created_at.desc()).limit(100).all())
    return render_template('notifications/index.html', items=items)


@notifications_bp.route('/read-all', methods=['POST'])
@login_required
def read_all():
    Notification.query.filter_by(user_id=current_user.id, is_read=False) \
        .update({'is_read': True}, synchronize_session=False)
    db.session.commit()
    return redirect(url_for('notifications.index'))


@notifications_bp.route('/<int:nid>/open')
@login_required
def open_one(nid):
    n = Notification.query.filter_by(id=nid, user_id=current_user.id).first_or_404()
    n.is_read = True
    db.session.commit()
    link = n.link or url_for('notifications.index')
    # Only same-site relative links (never an open redirect)
    if not link.startswith('/') or link.startswith('//'):
        link = url_for('notifications.index')
    return redirect(link)


@notifications_bp.route('/api/unread')
@login_required
def api_unread():
    """Polled by base.html: unread count + items newer than ?after=<id>,
    shown as browser notifications when the user granted permission."""
    after = request.args.get('after', type=int) or 0
    q = Notification.query.filter_by(user_id=current_user.id, is_read=False)
    newer = q.filter(Notification.id > after).order_by(Notification.id.asc()).limit(5).all()
    max_id = db.session.query(db.func.max(Notification.id)) \
        .filter(Notification.user_id == current_user.id).scalar() or 0
    return jsonify({
        'count': q.count(),
        'max_id': max_id,
        'items': [{'id': n.id, 'text': n.text,
                   'url': url_for('notifications.open_one', nid=n.id)} for n in newer],
    })


@notifications_bp.route('/email-toggle', methods=['POST'])
@login_required
def email_toggle():
    current_user.notify_email = not bool(current_user.notify_email)
    db.session.commit()
    flash('Email di notifica ' + ('attivate.' if current_user.notify_email else 'disattivate.'), 'success')
    return redirect(request.referrer or url_for('notifications.index'))


# ── PWA ────────────────────────────────────────────────────────────────────────
# The service worker must be served from the site root to control every page.

@pwa_bp.route('/sw.js')
def service_worker():
    resp = send_from_directory(os.path.join(current_app.root_path, 'static'), 'sw.js',
                               mimetype='application/javascript', max_age=0)
    resp.headers['Service-Worker-Allowed'] = '/'
    resp.headers['Cache-Control'] = 'no-cache'
    return resp


@pwa_bp.route('/manifest.webmanifest')
def manifest():
    return send_from_directory(os.path.join(current_app.root_path, 'static'), 'manifest.webmanifest',
                               mimetype='application/manifest+json')


@pwa_bp.route('/offline')
def offline():
    return render_template('offline.html')
