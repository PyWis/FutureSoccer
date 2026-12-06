"""Service-layer tests (in-memory SQLite): economy ticks, scheduler lease,
notifications, onboarding and young talents."""
from datetime import datetime, timedelta

import pytest

from app import parametri as P


@pytest.fixture()
def team(manager):
    return manager.team


def test_sponsor_payments_catch_up_missed_weeks(db, team):
    from app.models.game import ActiveSponsor
    from app.services.economy import _process_sponsor_payments
    from app.utils.gameclock import get_game_week_id
    week = get_game_week_id()
    db.session.add(ActiveSponsor(team_id=team.id, sponsor_name='NeoCorp', weekly_amount=1_000_000,
                                 remaining_weeks=5, type='main', last_paid_week_id=week - 2))
    db.session.commit()
    before = team.budget
    _process_sponsor_payments(team)
    assert team.budget == pytest.approx(before + 2_000_000)
    _process_sponsor_payments(team)                       # idempotent within the week
    assert team.budget == pytest.approx(before + 2_000_000)


def test_secondary_sponsor_pays_thirty_percent(db, team):
    from app.models.game import ActiveSponsor
    from app.services.economy import _process_sponsor_payments
    from app.utils.gameclock import get_game_week_id
    db.session.add(ActiveSponsor(team_id=team.id, sponsor_name='Mini', weekly_amount=1_000_000,
                                 remaining_weeks=5, type='secondary',
                                 last_paid_week_id=get_game_week_id() - 1))
    db.session.commit()
    before = team.budget
    _process_sponsor_payments(team)
    assert team.budget == pytest.approx(before + 300_000)


def test_federation_rescues_negative_budget(db, team):
    from app.models.game import Loan
    from app.services.economy import _check_federation_loan
    team.budget = -1_500_000
    db.session.commit()
    _check_federation_loan(team)
    assert team.budget == pytest.approx(P.FEDERATION_TARGET)
    assert team.federation_loan_streak == 1
    assert Loan.query.filter_by(team_id=team.id, loan_type='federation', is_active=True).count() == 1


def test_process_due_team_events_is_idempotent(db, team):
    from app.services.team_events import process_due_team_events
    process_due_team_events(team)
    snapshot = (team.budget, [p.freshness for p in team.players.all()])
    process_due_team_events(team)
    assert (team.budget, [p.freshness for p in team.players.all()]) == snapshot


def test_freshness_recovers_per_game_day(db, team, monkeypatch):
    from app.services import wellness
    p = team.players.first()
    p.freshness = 5.0
    p.last_freshness_day = 0
    db.session.commit()
    monkeypatch.setattr(wellness, 'get_game_day_number', lambda: 3)
    wellness._process_team_freshness(team)
    assert p.freshness == pytest.approx(5.0 + 3 * P.FRESHNESS_DAILY_RECOVERY)


# ── scheduler lease ──────────────────────────────────────────────────────────

def test_scheduler_lock_is_exclusive_and_expires(db):
    from app.scheduler import acquire_lock
    from app.models.notification import SchedulerLock
    assert acquire_lock('t', owner='A', ttl_seconds=60)
    assert not acquire_lock('t', owner='B', ttl_seconds=60)
    assert acquire_lock('t', owner='A', ttl_seconds=60)      # renewal
    SchedulerLock.query.get('t').expires_at = datetime.utcnow() - timedelta(seconds=1)
    db.session.commit()
    assert acquire_lock('t', owner='B', ttl_seconds=60)      # takeover after expiry


def test_scheduler_tick_runs_and_skips_when_lease_is_taken(db, team):
    from app import scheduler
    assert scheduler.run_scheduled_tasks() is True
    assert scheduler.acquire_lock(owner='someone-else') is False
    assert scheduler.run_scheduled_tasks(use_lock=False) is True


def test_scheduler_resolves_auctions_once_per_tick(db, team, monkeypatch):
    import app.services.market as market
    calls = []
    monkeypatch.setattr(market, '_process_free_agent_auctions', lambda: calls.append(1))
    from app import scheduler
    scheduler.run_scheduled_tasks(use_lock=False)
    assert len(calls) == 1


# ── notifications ────────────────────────────────────────────────────────────

def test_notifications_are_deduplicated_and_emailed(db, manager):
    from app.services.notifications import notify_user, unread_count
    from app.models.notification import Notification
    assert notify_user(manager, 'match', 'È match day!', 'k1', link='/match/', email=True)
    assert not notify_user(manager, 'match', 'È match day!', 'k1', link='/match/', email=True)
    n = Notification.query.filter_by(user_id=manager.id).one()
    assert n.emailed is True                      # Brevo mock returns True without API key
    assert unread_count(manager) == 1


def test_email_opt_out(db, manager):
    from app.services.notifications import notify_user
    from app.models.notification import Notification
    manager.notify_email = False
    db.session.commit()
    notify_user(manager, 'auction', 'Asta in chiusura', 'k2', email=True)
    assert Notification.query.filter_by(dedupe_key='k2').one().emailed is False


def test_match_day_notification(db, manager, monkeypatch):
    from app.services import notifications
    from app.models.notification import Notification
    import app.utils.gameclock as gc
    monkeypatch.setattr(gc, 'get_game_weekday', lambda: 6)
    notifications._match_day_notifications()
    notifications._match_day_notifications()
    assert Notification.query.filter_by(user_id=manager.id, kind='match').count() == 1


# ── onboarding ───────────────────────────────────────────────────────────────

def test_onboarding_steps_reflect_game_state(db, team):
    from app.services.onboarding import onboarding_steps
    o = onboarding_steps(team)
    done = {s['key'] for s in o['steps'] if s['done']}
    assert done == {'formation'}
    team.facility_stream = 1
    db.session.commit()
    assert onboarding_steps(team)['done'] == 2


# ── young talents ────────────────────────────────────────────────────────────

def test_talent_generation_ranges():
    from app.utils.generators import generate_talent_data
    for _ in range(200):
        d = generate_talent_data()
        assert P.TALENT_AGE_RANGE[0] <= d['age'] <= P.TALENT_AGE_RANGE[1]
        assert P.TALENT_POTENTIAL_RANGE[0] <= d['potential'] <= P.TALENT_POTENTIAL_RANGE[1]
        assert d['avg'] < d['potential']


def test_talent_growth_window(db, team):
    from app.models.team import potential_to_stars
    p = team.players.first()
    assert not p.is_growing_talent
    p.potential, p.age = 7.0, 17
    assert p.is_growing_talent
    p.age = P.TALENT_MAX_AGE + 1
    assert not p.is_growing_talent
    assert potential_to_stars(5.5) == 1 and potential_to_stars(9.0) == 5


def test_formation_preview_matches_engine(db, team):
    from app.utils.match_engine import build_home_lineup, compute_strength
    players = {p.id: p for p in team.players.all()}
    preview = team.formation.compute_strength(players)
    engine = compute_strength(build_home_lineup(team, team.formation))
    assert preview['attacco'] == engine['attacco']
    assert preview['difesa'] == engine['difesa']
