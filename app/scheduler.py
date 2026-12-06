"""Background scheduler: drives all time-based game events.

Each tick (every SCHEDULER_INTERVAL seconds, default 15):
  0. acquires a DB lease (SchedulerLock) so only ONE process runs the tick,
     even with several gunicorn workers or a dedicated worker (worker.py);
  1. resolves free-agent auctions ONCE (global work, not per team);
  2. processes matured day/week-tick events for every team
     (sponsor income, loan installments, investments, scouting, wellness,
     stadium degradation, annual events, freshness recovery);
  3. advances public championship / tournaments;
  4. advances any active match whose turn timer has elapsed;
  5. on match days, auto-resolves PvP challenges nobody started;
  6. emits notifications (match day, auctions closing, sponsor offers).

Deployment:
  • dev / single process: run.py starts it in-process (SCHEDULER_ENABLED=1);
  • production: run the web app with SCHEDULER_ENABLED=0 and a separate
    `python worker.py` process. The DB lease makes accidental double starts safe.
"""
import os
import json
import socket
import logging
import uuid
from datetime import datetime, timedelta

from app.parametri import MATCH_WEEKDAYS, MATCH_BACKUP_AUTOCALC_SECONDS

log = logging.getLogger('futuresoccer.scheduler')

# Auto-resolve match-day games not started within the first 2 minutes (real seconds).
SUNDAY_AUTOCALC_SECONDS = MATCH_BACKUP_AUTOCALC_SECONDS
LOCK_NAME = 'game_tick'
OWNER_ID = f'{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}'

_started = False


def get_turn_duration():
    return int(os.environ.get('MATCH_TURN_SECONDS', 30))


def get_interval():
    return int(os.environ.get('SCHEDULER_INTERVAL', 15))


def acquire_lock(name=LOCK_NAME, owner=OWNER_ID, ttl_seconds=None):
    """Try to take (or renew) the lease `name`. Atomic on SQLite and PostgreSQL:
    a conditional UPDATE succeeds only if the lease is expired or already ours;
    if the row does not exist yet, the primary key makes the INSERT race-safe."""
    from app import db
    from app.models.notification import SchedulerLock
    from sqlalchemy.exc import IntegrityError

    ttl = ttl_seconds if ttl_seconds is not None else max(30, get_interval() * 3)
    now = datetime.utcnow()
    until = now + timedelta(seconds=ttl)
    updated = SchedulerLock.query.filter(
        SchedulerLock.name == name,
        db.or_(SchedulerLock.expires_at < now, SchedulerLock.owner == owner),
    ).update({'owner': owner, 'expires_at': until}, synchronize_session=False)
    if updated:
        db.session.commit()
        return True
    if SchedulerLock.query.get(name) is None:
        db.session.add(SchedulerLock(name=name, owner=owner, expires_at=until))
        try:
            db.session.commit()
            return True
        except IntegrityError:
            db.session.rollback()
    db.session.rollback()
    return False


def run_scheduled_tasks(use_lock=True):
    """One scheduler tick. Must run inside an app context.
    Returns False when another process holds the lease (tick skipped)."""
    from app import db
    from app.models.team import Team
    from app.models.game import FriendlyMatch
    from app.services.team_events import process_due_team_events
    from app.services.market import _process_free_agent_auctions
    from app.utils.match_engine import advance_match_if_due

    if use_lock:
        try:
            if not acquire_lock():
                return False
        except Exception:
            db.session.rollback()
            log.exception('scheduler lock failed')
            return False

    # 1. Global work, once per tick
    try:
        _process_free_agent_auctions()
    except Exception:
        db.session.rollback()
        log.exception('free-agent auction processing failed')

    # 2. Matured events for every managed team (bots have no economy)
    for team in Team.query.filter(Team.is_bot.isnot(True)).all():
        try:
            process_due_team_events(team, run_global=False)
        except Exception:
            db.session.rollback()
            log.exception('event processing failed for team %s', getattr(team, 'id', '?'))

    # 3. Private leagues, public monthly championship, tournaments
    for mod, fn in (('app.utils.league_engine', 'process_due_league_events'),
                    ('app.utils.championship_engine', 'process_due_championship_events'),
                    ('app.utils.tournament_engine', 'process_due_tournament_events')):
        try:
            getattr(__import__(mod, fromlist=[fn]), fn)()
        except Exception:
            db.session.rollback()
            log.exception('%s failed', fn)

    # 4. Advance active matches whose turn timer elapsed
    turn_seconds = get_turn_duration()
    for match in FriendlyMatch.query.filter_by(status='active').all():
        try:
            if advance_match_if_due(match, turn_seconds):
                db.session.commit()
        except Exception:
            db.session.rollback()
            log.exception('advancing match %s failed', match.id)

    # 5. Match-day auto-resolution
    try:
        _auto_resolve_match_day_matches()
    except Exception:
        db.session.rollback()
        log.exception('match-day auto-resolution failed')

    # 6. Notifications
    try:
        from app.services.notifications import process_due_notifications
        process_due_notifications()
    except Exception:
        db.session.rollback()
        log.exception('notifications failed')
    return True


def _auto_resolve_match_day_matches():
    from app import db
    from app.models.team import Team
    from app.models.game import FriendlyMatch, MatchChallenge, TeamFormation
    from app.utils.gameclock import (get_game_weekday, get_seconds_into_game_day,
                                      get_game_day_number)
    from app.utils.match_engine import (build_home_lineup, simulate_match_to_completion,
                                         team_has_match_on_day)

    if get_game_weekday() not in MATCH_WEEKDAYS:
        return
    if get_seconds_into_game_day() < SUNDAY_AUTOCALC_SECONDS:
        return

    week_monday = get_game_day_number() - get_game_weekday()
    challenges = MatchChallenge.query.filter(
        MatchChallenge.status == 'accepted',
        MatchChallenge.match_id == None,
        MatchChallenge.game_day >= week_monday,
    ).all()

    current_day = get_game_day_number()
    for ch in challenges:
        if ch.match_id is not None:  # started in the meantime
            continue
        home = Team.query.get(ch.challenger_id)
        away = Team.query.get(ch.challenged_id)
        cf = TeamFormation.query.filter_by(team_id=ch.challenger_id).first()
        df = TeamFormation.query.filter_by(team_id=ch.challenged_id).first()
        if not (home and away and cf and df):
            continue  # cannot simulate without both formations
        # One friendly per day per team
        if team_has_match_on_day(home.id, current_day) or team_has_match_on_day(away.id, current_day):
            continue

        match = FriendlyMatch(
            home_team_id=home.id,
            away_team_id=away.id,
            game_day=current_day,
            home_lineup_json=json.dumps(build_home_lineup(home, cf)),
            away_lineup_json=json.dumps(build_home_lineup(away, df)),
            last_turn_at=datetime.utcnow(),
            status='active',
            current_turn=0,
        )
        db.session.add(match)
        db.session.flush()
        ch.match_id = match.id
        simulate_match_to_completion(match)
        db.session.commit()
        log.info('auto-resolved Sunday match %s (%s vs %s) %d-%d',
                 match.id, home.name, away.name, match.home_score, match.away_score)


def start_scheduler(app):
    """Start the background scheduler once for this process (dev / single worker)."""
    global _started
    if _started:
        return None
    interval = get_interval()
    from apscheduler.schedulers.background import BackgroundScheduler

    scheduler = BackgroundScheduler(daemon=True)

    def _job():
        with app.app_context():
            run_scheduled_tasks()

    scheduler.add_job(_job, 'interval', seconds=interval,
                      max_instances=1, coalesce=True, id='game_tick')
    scheduler.start()
    _started = True
    log.info('scheduler started (interval=%ss, owner=%s)', interval, OWNER_ID)
    return scheduler


def run_forever(app):
    """Blocking loop for the dedicated worker process (worker.py)."""
    import time
    interval = get_interval()
    log.info('worker started (interval=%ss, owner=%s)', interval, OWNER_ID)
    while True:
        started = time.monotonic()
        with app.app_context():
            try:
                ran = run_scheduled_tasks()
                if not ran:
                    log.debug('tick skipped: lease held by another process')
            except Exception:
                log.exception('scheduler tick crashed')
        time.sleep(max(1.0, interval - (time.monotonic() - started)))
