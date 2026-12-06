"""Eventi periodici dei social (freschezza settimanale, bonus mensili, sostenibilità)."""
from app import db
from app.utils.gameclock import (
    get_game_week_id, get_game_day_number, get_game_month_id,
)
from app.utils import ledger
from app.services.notify import notify
from app.services.economy import _grant_free_white_bond


def _process_social_affordability(team):
    """If available influence is negative, deactivate the most expensive effect(s)."""
    from app.utils import social
    removed = social.enforce_affordability(team, get_game_day_number())
    if removed:
        db.session.commit()
        labels = ', '.join(social.SOCIAL_EFFECTS[k]['label'] for k in removed)
        notify(f'🥂 Influenza insufficiente: disattivati gli effetti più costosi ({labels}).', 'warning')


def _process_social_weekly(team):
    """On a new game week (Monday), drain 0.5 freshness per open channel.
    Skipped during a ritiro, when freshness is frozen."""
    if team.ritiro_end_day > 0:
        return
    current_week = get_game_week_id()
    if team.social_last_week_id == current_week:
        return
    from app.utils.social import channel_count, CHANNEL_FRESHNESS_COST
    for p in team.players.all():
        n = channel_count(p)
        if n > 0:
            p.freshness = round(p.freshness - CHANNEL_FRESHNESS_COST * n, 2)
    team.social_last_week_id = current_week
    db.session.commit()


def _process_social_monthly(team):
    """On the 1st of a new game month, apply active social effects' monthly bonuses."""
    current_month = get_game_month_id()
    if team.social_last_month_id >= current_month:
        return
    from app.utils import social
    state = social.compute_state(team)
    mult = state['multiplier']
    granted = []
    for key in state['active']:
        if not state['applies'][key]:
            continue
        spec = social.SOCIAL_EFFECTS[key]
        if spec.get('doubler'):
            continue  # doublers have no direct bonus
        if spec['monthly_money']:
            amount = spec['monthly_money'] * mult
            ledger.record(team, amount, ledger.CAT_SOCIAL, f"{spec['label']} (mensile)")
            granted.append(f"+€{amount/1_000_000:.1f}M")
        if spec['monthly_resistenza']:
            bump = spec['monthly_resistenza'] * mult
            for p in team.players.all():
                p.resistenza = min(10.0, round(p.resistenza + bump, 2))
            granted.append(f"+{bump} resistenza")
        if spec['monthly_white_bond']:
            for _ in range(mult):
                _grant_free_white_bond(team)
            granted.append(f"cedola White ×{mult}" if mult > 1 else "cedola White")
    team.social_last_month_id = current_month
    db.session.commit()
    if granted:
        notify('🥂 Bonus social mensili: ' + ', '.join(granted) + '.', 'success')
