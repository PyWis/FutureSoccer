"""Benessere, ritiro estivo ed eventi annuali (età, ritiri, Hall of Fame)."""
import random
from app import db
from app.parametri import FRESHNESS_DAILY_RECOVERY
from app.models.game import Loan
from app.utils.gameclock import (
    get_game_week_id, get_game_day_number, get_game_date,
)
from app.services.notify import notify
from app.services.constants import (SKILLS, MAX_PHYSIO, MAX_HEALTH, RITIRO_OPTIONS, HOF_MAX_AGE_HUMAN,
                                    HOF_MAX_AGE_CYBER)


def _process_wellness(team):
    """Grant weekly sessions from locker + active shoe upgrades."""
    current_week = get_game_week_id()
    if team.locker_last_grant_week_id >= current_week:
        return  # already processed this week

    granted_physio = 0
    granted_health = 0

    # Locker stars → physio sessions
    granted_physio += team.facility_locker

    # Soccer Pro: +3 physio/week while active
    if team.soccer_pro_end_week_id > 0 and current_week < team.soccer_pro_end_week_id:
        granted_physio += 3

    # Soccer Future: +5 physio +1 health/week while active
    if team.soccer_future_end_week_id > 0 and current_week < team.soccer_future_end_week_id:
        granted_physio += 5
        granted_health += 1
        # One-time skill boost on first grant week
        if not team.soccer_future_skill_boosted:
            import random as _r
            skills = ['porta', 'difesa', 'attacco', 'resistenza']
            for player in team.players.all():
                sk = _r.choice(skills)
                setattr(player, sk, round(getattr(player, sk) + 0.1, 2))
            team.soccer_future_skill_boosted = True

    team.physio_sessions = min(MAX_PHYSIO, team.physio_sessions + granted_physio)
    team.health_sessions = min(MAX_HEALTH, team.health_sessions + granted_health)
    team.locker_last_grant_week_id = current_week
    db.session.commit()


def _apply_ritiro_end_effects(team):
    """Apply type-specific skill bonuses and freshness at end of ritiro."""
    players = list(team.players.all())
    rtype = team.ritiro_type
    current_week = get_game_week_id()

    if rtype == 'sss':
        for p in players:
            sk = random.choice(SKILLS)
            setattr(p, sk, round(getattr(p, sk) + 2.0, 2))
            p.freshness = 10.0

    elif rtype == 'luna_mare':
        for p in players:
            for sk in SKILLS:
                setattr(p, sk, round(getattr(p, sk) + 0.5, 2))
            p.freshness = 10.0

    elif rtype == 'luna_dark':
        by_skill = sorted(players, key=lambda x: x.avg_skill, reverse=True)
        titolari_ids = {p.id for p in by_skill[:11]}
        riserve_ids  = {p.id for p in by_skill[11:16]}
        for p in players:
            if p.id in titolari_ids:
                role_sk = max(['porta', 'difesa', 'attacco'], key=lambda s: getattr(p, s))
                setattr(p, role_sk, round(getattr(p, role_sk) + 2.0, 2))
                p.freshness = 5.0
            elif p.id in riserve_ids:
                for sk in SKILLS:
                    setattr(p, sk, round(getattr(p, sk) + 0.5, 2))
                p.freshness = 7.0
            else:
                p.freshness = 10.0

    elif rtype == 'marte':
        for p in players:
            for sk in SKILLS:
                setattr(p, sk, round(getattr(p, sk) + 2.0, 2))
            p.freshness = 3.0
        # Mons Olimpo loan: 50 × 4M
        loan = Loan(
            team_id=team.id,
            loan_type='mons_olimpo',
            principal=200_000_000,
            total_due=200_000_000,
            weekly_payment=4_000_000,
            weeks_total=50,
            weeks_paid=0,
            last_paid_week_id=current_week,
        )
        db.session.add(loan)

    elif rtype == 'giove':
        for p in players:
            if random.random() < 0.8:
                for sk in SKILLS:
                    setattr(p, sk, round(getattr(p, sk) + 5.0, 2))
            else:
                for sk in SKILLS:
                    setattr(p, sk, 0.5)
            p.age += 1
            p.freshness = 0.0
        # Gravity loan: 100 × 10M
        loan = Loan(
            team_id=team.id,
            loan_type='gravity',
            principal=1_000_000_000,
            total_due=1_000_000_000,
            weekly_payment=10_000_000,
            weeks_total=100,
            weeks_paid=0,
            last_paid_week_id=current_week,
        )
        db.session.add(loan)

    # Cap all skills at 10.0 (common end effect) and re-anchor freshness recovery
    # to today so the frozen retreat days aren't recovered retroactively.
    end_day = get_game_day_number()
    for p in players:
        for sk in SKILLS:
            if getattr(p, sk) > 10.0:
                setattr(p, sk, 10.0)
        p.last_freshness_day = end_day

    db.session.commit()
    notify(f'🏕️ Ritiro completato! ({RITIRO_OPTIONS[rtype]["label"]}) — effetti applicati a tutti i giocatori.', 'success')


def _process_annual_events(team):
    """Jan 1: age increment. Aug 1: retirements. Ongoing: ritiro end effects & penalty."""
    gd = get_game_date()
    current_year = gd.year
    current_month = gd.month
    current_day = get_game_day_number()

    # ── Ritiro end effects (any time, triggered by day counter) ───────────────
    if team.ritiro_end_day > 0 and current_day >= team.ritiro_end_day:
        _apply_ritiro_end_effects(team)
        team.ritiro_end_day = -1
        db.session.commit()

    # ── Non-ritiro penalty (September+, no ritiro this year) ──────────────────
    if current_month >= 9 and current_year > team.ritiro_year:
        players = list(team.players.all())
        for p in players:
            for sk in SKILLS:
                setattr(p, sk, round(getattr(p, sk) * 0.8, 2))
        team.ritiro_year = current_year
        db.session.commit()
        notify('📉 La squadra non è andata in ritiro estivo — tutte le skill −20%.', 'danger')

    # ── January: age increment (squad + HoF) ──────────────────────────────────
    if current_year > team.last_age_year:
        squad = list(team.players.all())
        hof = list(team.hof_players.all())
        hof_removed = []
        for p in squad:
            p.age += 1
        for p in hof:
            p.age += 1
            limit = HOF_MAX_AGE_CYBER if p.type == 'cyber' else HOF_MAX_AGE_HUMAN
            if p.age >= limit:
                hof_removed.append(p.name)
                db.session.delete(p)
        team.last_age_year = current_year
        db.session.commit()
        if hof_removed:
            notify(f'⚰️ Hall of Fame: {", ".join(hof_removed)} rimoss{"i" if len(hof_removed)>1 else "o"} (età massima raggiunta).', 'info')

    # ── August: retirement events (squad only, not cyber) ────────────────────
    if current_year > team.last_retire_year and current_month >= 8:
        squad = list(team.players.all())
        released, skill_loss, removed = [], [], []
        for p in squad:
            if p.type == 'cyber':
                continue
            if p.age >= 35:
                removed.append(p.name)
                db.session.delete(p)
                continue
            if p.age >= 32:
                for sk in SKILLS:
                    setattr(p, sk, round(getattr(p, sk) * 0.7, 2))
                skill_loss.append(p.name)
            if p.age >= 30 and random.random() < 0.5:
                p.team_id = None
                p.is_free_agent = True
                released.append(p.name)
        team.last_retire_year = current_year
        db.session.commit()
        if removed:
            notify(f'🏁 Ritirati (35+): {", ".join(removed)}.', 'warning')
        if skill_loss:
            notify(f'📉 Calo skill 30% (32+): {", ".join(skill_loss)}.', 'warning')
        if released:
            notify(f'👋 Svincolati (30+): {", ".join(released)}.', 'info')


def _process_team_freshness(team):
    """Add daily recovery (+FRESHNESS_DAILY_RECOVERY/day, cap 10) for all players based on days elapsed.

    During an active summer retreat (ritiro) freshness is frozen: players stay
    at 0 / negative until the retreat ends. We still advance last_freshness_day
    so recovery doesn't retroactively catch up once the retreat is over."""
    current_day = get_game_day_number()
    ritiro_active = team.ritiro_end_day > 0
    changed = False
    for player in team.players.all():
        days = max(0, current_day - player.last_freshness_day)
        if days > 0:
            if not ritiro_active:
                player.freshness = min(10.0, round(player.freshness + days * FRESHNESS_DAILY_RECOVERY, 1))
            player.last_freshness_day = current_day
            changed = True
    if changed:
        db.session.commit()
