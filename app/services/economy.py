"""Eventi economici periodici: sponsor, prestiti, Federazione, cedole, scouting, degrado stadio, Gold."""
import random
from app import db
from app.models.game import (ActiveSponsor, Loan, Investment)
from app.utils.gameclock import (
    get_game_week_id, get_game_month_id, get_game_date,
)
from app.utils.generators import (
    generate_gold_scout_player,
)
from app.utils import ledger, gold
from app.services.notify import notify
from app.services.constants import (MAX_ROSTER, _FACILITY_ATTRS, FEDERATION_TARGET, BOND_TYPES)


def _process_scouting_payment(team):
    """Every new week (on first market visit), charge 1M€ if recurring scouting is enabled."""
    if not team.scouting_enabled:
        return
    current_week = get_game_week_id()
    # paid_week_id is already set to current week or next week — only charge when a new week has arrived
    if team.scouting_paid_week_id >= current_week:
        return
    cost = 1_000_000
    if team.budget >= cost:
        ledger.record(team, -cost, ledger.CAT_SCOUTING, 'Scouting avanzato settimanale')
        team.scouting_paid_week_id = current_week
        db.session.commit()
        notify('💰 Scouting avanzato: €1.000.000 addebitati per questa settimana.', 'info')
    else:
        team.scouting_enabled = False
        db.session.commit()
        notify('⚠️ Scouting avanzato disattivato: budget insufficiente per il pagamento settimanale.', 'warning')


def _process_sponsor_payments(team):
    """Credit unpaid sponsor weeks to team budget."""
    current_week = get_game_week_id()
    sponsors = ActiveSponsor.query.filter_by(team_id=team.id).all()
    paid_any = False
    for sp in sponsors:
        if sp.remaining_weeks <= 0:
            db.session.delete(sp)
            paid_any = True
            continue
        weeks_due = max(0, current_week - sp.last_paid_week_id)
        if weeks_due > 0:
            to_pay = min(weeks_due, sp.remaining_weeks)
            rate = sp.weekly_amount if sp.type in ('main', 'gold', 'stadium') else sp.weekly_amount * 0.3
            ledger.record(team, rate * to_pay, ledger.CAT_SPONSOR,
                          f'{sp.sponsor_name} ({to_pay} sett.)')
            sp.remaining_weeks -= to_pay
            sp.last_paid_week_id = current_week
            paid_any = True
            if sp.remaining_weeks <= 0:
                db.session.delete(sp)
    if paid_any:
        db.session.commit()


def _process_stadium_degradation(team):
    """On first visit of a new game month, randomly reduce 2 facilities by 1 star.

    Uno Sponsor Stadio attivo blocca la manutenzione (nessuna degradazione)."""
    current_month = get_game_month_id()
    if team.last_degraded_month >= current_month:
        return
    if ActiveSponsor.query.filter_by(team_id=team.id, type='stadium').first():
        team.last_degraded_month = current_month
        db.session.commit()
        return
    eligible = [f for f in _FACILITY_ATTRS if getattr(team, f) > 0]
    if eligible:
        for f in random.sample(eligible, min(2, len(eligible))):
            setattr(team, f, getattr(team, f) - 1)
    team.last_degraded_month = current_month
    db.session.commit()


def _process_loan_payments(team):
    """Deduct all overdue weekly loan installments (catches up missed weeks)."""
    current_week = get_game_week_id()
    active_loans = Loan.query.filter_by(team_id=team.id, is_active=True).all()
    paid_any = False
    for loan in active_loans:
        weeks_overdue = current_week - loan.last_paid_week_id
        if weeks_overdue <= 0:
            continue
        # Cap to remaining installments
        remaining = loan.weeks_total - loan.weeks_paid
        installments_due = min(weeks_overdue, remaining)
        ledger.record(team, -loan.weekly_payment * installments_due, ledger.CAT_LOAN_PAY,
                      f'Rata prestito {loan.loan_type} ×{installments_due}')
        loan.weeks_paid += installments_due
        loan.last_paid_week_id = current_week
        if loan.weeks_paid >= loan.weeks_total:
            loan.is_active = False
        paid_any = True
    if paid_any:
        db.session.commit()
    # Emergency federation loan if budget went negative
    _check_federation_loan(team)


def _check_federation_loan(team):
    """If budget < 0, auto-issue a federation emergency loan to bring to +2M.
    Tracks consecutive weeks with federation help; at 25 weeks triggers a donation + skill penalty."""
    if team.budget >= 0:
        # Team healthy: reset streak
        if team.federation_loan_streak > 0:
            team.federation_loan_streak = 0
            db.session.commit()
        return
    existing = Loan.query.filter_by(team_id=team.id, loan_type='federation', is_active=True).first()
    if existing:
        return
    amount = FEDERATION_TARGET - team.budget
    interest = round(amount * 0.01, 2)
    total_due = round(amount + interest, 2)
    loan = Loan(
        team_id=team.id,
        loan_type='federation',
        principal=amount,
        total_due=total_due,
        weekly_payment=total_due,
        weeks_total=1,
        weeks_paid=0,
        last_paid_week_id=get_game_week_id(),
    )
    ledger.record(team, amount, ledger.CAT_FEDERATION, 'Aiuto dalla Federazione')
    team.federation_loan_streak += 1
    db.session.add(loan)

    if team.federation_loan_streak >= 25:
        # Federazione dona 50M ma i giocatori devono fare la "lunga promozione"
        ledger.record(team, 50_000_000, ledger.CAT_FEDERATION, 'Donazione federale (Lunga Promozione)')
        team.federation_loan_streak = 0
        for player in team.players.all():
            player.porta       = round(player.porta       * 0.5, 2)
            player.difesa      = round(player.difesa      * 0.5, 2)
            player.attacco     = round(player.attacco     * 0.5, 2)
            player.resistenza  = round(player.resistenza  * 0.5, 2)
        db.session.commit()
        notify('🏛️ La Federazione ha donato €50M — ma la "Lunga Promozione" ha dimezzato tutte le skill dei giocatori.', 'warning')
    else:
        db.session.commit()
        streak_left = 25 - team.federation_loan_streak
        notify(
            f'🚨 Aiuto dalla Federazione attivato: €{amount/1_000_000:.2f}M '
            f'(+1% = €{total_due/1_000_000:.2f}M da restituire). '
            f'Crisi finanziaria: settimana {team.federation_loan_streak}/25 '
            f'(mancano {streak_left} alla donazione federale).',
            'warning'
        )


def _process_investments(team):
    """Pay out matured investments."""
    current_week = get_game_week_id()
    matured = Investment.query.filter_by(team_id=team.id, is_active=True).filter(
        Investment.game_week_id_maturity <= current_week
    ).all()
    for inv in matured:
        ledger.record(team, inv.payout, ledger.CAT_BOND,
                      f'Cedola {BOND_TYPES[inv.bond_type]["label"]} maturata')
        inv.is_active = False
        notify(
            f'📈 Cedola {BOND_TYPES[inv.bond_type]["label"]} maturata! '
            f'+€{inv.payout/1_000_000:.2f}M accreditati.',
            'success'
        )
    if matured:
        db.session.commit()


def _grant_free_white_bond(team):
    """Create a free White bond (cost 0) that matures normally via investments."""
    bt = BOND_TYPES['white']
    current_week = get_game_week_id()
    inv = Investment(
        team_id=team.id, bond_type='white', original_type='white', degraded=False,
        cost=0.0, payout=bt['payout'], weeks_total=bt['weeks'],
        game_week_id_bought=current_week, game_week_id_maturity=current_week + bt['weeks'],
    )
    db.session.add(inv)


def _process_gold_features(team):
    """Pass di Natale + fatturazione mensile (in Gold) delle feature premium ricorrenti.

    Tutto è idempotente per mese di gioco. La valuta Gold è del manager (User)."""
    manager = team.manager
    if manager is None:
        return
    changed = False

    # PASS NATALE: 2 Gold gratuiti al primo 25 dicembre di gioco di ogni anno
    gd = get_game_date()
    if gd.month == 12 and gd.day >= 25 and (team.xmas_pass_last_year or 0) < gd.year:
        from app.utils.gold import PASS_NATALE_GOLD
        gold.grant(manager, PASS_NATALE_GOLD, 'Pass Natale')
        team.xmas_pass_last_year = gd.year
        changed = True
        notify(f'🎄 Pass Natale: +{PASS_NATALE_GOLD} Gold gratuiti!', 'success')

    current_month = get_game_month_id()
    roster_cap = MAX_ROSTER + (team.gold_roster_slots or 0)

    # Scouting Gold: 1 Gold/mese → 1 giocatore (media fino a 6.0)
    if team.gold_scouting_active and (team.gold_scouting_last_month or 0) < current_month:
        if team.players.count() >= roster_cap:
            team.gold_scouting_last_month = current_month
            changed = True
            notify('🔭 Scouting Gold: rosa al completo, nessun giocatore questo mese.', 'warning')
        elif gold.spend(manager, gold.GOLD_SCOUTING_COST, 'Scouting Gold'):
            player = generate_gold_scout_player(team.id)
            db.session.add(player)
            team.gold_scouting_last_month = current_month
            changed = True
            notify(f'🔭 Scouting Gold: ingaggiato {player.name} (media {player.avg_skill:.2f}) per 1 Gold.', 'success')
        else:
            team.gold_scouting_active = False
            changed = True
            notify('🔭 Scouting Gold disattivato: Gold insufficiente.', 'warning')

    # Slot rosa extra: 1 Gold/mese per slot
    if (team.gold_roster_slots or 0) > 0 and (team.gold_roster_last_month or 0) < current_month:
        if gold.spend(manager, gold.GOLD_ROSTER_SLOT_COST * team.gold_roster_slots, 'Slot rosa extra'):
            team.gold_roster_last_month = current_month
        else:
            team.gold_roster_slots = 0
            notify('➖ Slot rosa extra disattivati: Gold insufficiente.', 'warning')
        changed = True

    # Slot sponsor secondario extra: 1 Gold/mese per slot
    if (team.gold_sponsor_slots or 0) > 0 and (team.gold_sponsor_last_month or 0) < current_month:
        if gold.spend(manager, gold.GOLD_SPONSOR_SLOT_COST * team.gold_sponsor_slots, 'Slot sponsor extra'):
            team.gold_sponsor_last_month = current_month
        else:
            team.gold_sponsor_slots = 0
            notify('➖ Slot sponsor extra disattivati: Gold insufficiente.', 'warning')
        changed = True

    if changed:
        db.session.commit()
