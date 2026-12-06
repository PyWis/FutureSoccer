"""Notifiche di gioco: in-app (campanella + notifiche del browser) ed email.

process_due_notifications() viene chiamata a ogni tick dello scheduler e
genera, in modo idempotente (dedupe_key), gli avvisi per:
  • match day con sfida PvP accettata da giocare;
  • match day generico (amichevoli disponibili) — solo in-app;
  • aste agenti liberi in scadenza per chi ha fatto un'offerta e per il venditore;
  • nuova offerta sponsor del venerdì — solo in-app.
"""
import logging
import os

from sqlalchemy.exc import IntegrityError

from app import db
from app.parametri import MATCH_WEEKDAYS, AUCTION_ENDING_NOTICE_DAYS

log = logging.getLogger('futuresoccer.notifications')


def _base_url():
    return os.environ.get('BASE_URL', 'http://localhost:5000').rstrip('/')


def notify_user(user, kind, text, dedupe_key, link=None, email=False):
    """Create a notification once per (user, dedupe_key). Returns True if new."""
    from app.models.notification import Notification
    if user is None:
        return False
    if Notification.query.filter_by(user_id=user.id, dedupe_key=dedupe_key).first():
        return False
    n = Notification(user_id=user.id, kind=kind, text=text[:300], link=link, dedupe_key=dedupe_key[:120])
    db.session.add(n)
    try:
        db.session.commit()
    except IntegrityError:          # another process created it concurrently
        db.session.rollback()
        return False
    if email and getattr(user, 'notify_email', True) and user.is_verified and user.email:
        from app.utils.brevo import send_notification_email
        try:
            n.emailed = bool(send_notification_email(user.email, user.username, text,
                                                     _base_url() + link if link else None))
            db.session.commit()
        except Exception:
            db.session.rollback()
            log.exception('notification e-mail failed for user %s', user.id)
    return True


def unread_count(user):
    from app.models.notification import Notification
    return Notification.query.filter_by(user_id=user.id, is_read=False).count()


def _manager(team):
    return team.manager if team is not None and not getattr(team, 'is_bot', False) else None


def _match_day_notifications():
    from app.models.game import MatchChallenge
    from app.models.team import Team
    from app.utils.gameclock import get_game_weekday, get_game_day_number

    if get_game_weekday() not in MATCH_WEEKDAYS:
        return
    day = get_game_day_number()
    week_monday = day - get_game_weekday()

    challenges = MatchChallenge.query.filter(
        MatchChallenge.status == 'accepted',
        MatchChallenge.match_id.is_(None),
        MatchChallenge.game_day >= week_monday,
    ).all()
    pvp_team_ids = set()
    for ch in challenges:
        for me, opp in ((ch.challenger, ch.challenged), (ch.challenged, ch.challenger)):
            pvp_team_ids.add(me.id)
            notify_user(_manager(me), 'match',
                        f'È match day! La sfida contro {opp.name} sta per iniziare: entra per gestire la partita live.',
                        f'pvp:{ch.id}', link='/match/', email=True)

    for team in Team.query.filter(Team.manager_id.isnot(None), Team.is_bot.isnot(True)).all():
        if team.id in pvp_team_ids:
            continue
        notify_user(_manager(team), 'match',
                    'È match day: puoi giocare un\'amichevole contro la Squadra del Bar o un bot del campionato.',
                    f'matchday:{day}', link='/match/')


def _auction_notifications():
    from app.models.game import FreeAgentListing, FreeAgentBid
    from app.utils.gameclock import get_game_day_number

    day = get_game_day_number()
    ending = FreeAgentListing.query.filter(
        FreeAgentListing.status == 'active',
        FreeAgentListing.bid_window_end.isnot(None),
        FreeAgentListing.bid_window_end - day <= AUCTION_ENDING_NOTICE_DAYS,
        FreeAgentListing.bid_window_end >= day,
    ).all()
    for listing in ending:
        bidders = {b.team_id: b.team for b in FreeAgentBid.query.filter_by(listing_id=listing.id).all()}
        for team in bidders.values():
            notify_user(_manager(team), 'auction',
                        f'L\'asta per {listing.player_name} si chiude a breve: controlla se la tua offerta è ancora la migliore.',
                        f'auction:{listing.id}', link='/events/free-agents', email=True)
        if listing.seller_team is not None and listing.seller_team_id not in bidders:
            notify_user(_manager(listing.seller_team), 'auction',
                        f'L\'asta del tuo giocatore {listing.player_name} si chiude a breve.',
                        f'auction-seller:{listing.id}', link='/events/free-agents')


def _sponsor_notifications():
    from app.models.team import Team
    from app.utils.gameclock import is_sponsor_day, get_game_week_id
    if not is_sponsor_day():
        return
    week = get_game_week_id()
    for team in Team.query.filter(Team.manager_id.isnot(None), Team.is_bot.isnot(True)).all():
        notify_user(_manager(team), 'sponsor',
                    'È venerdì: c\'è una nuova proposta di sponsorizzazione per la tua squadra.',
                    f'sponsor:{week}', link='/events/sponsors')


def process_due_notifications():
    for fn in (_match_day_notifications, _auction_notifications, _sponsor_notifications):
        try:
            fn()
        except Exception:
            db.session.rollback()
            log.exception('%s failed', fn.__name__)
