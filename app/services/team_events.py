"""Orchestratore: applica tutti gli eventi maturati per una squadra."""
from app.services.economy import (_process_sponsor_payments, _process_investments, _process_scouting_payment,
                                  _process_loan_payments, _process_stadium_degradation, _process_gold_features)
from app.services.social_events import (_process_social_weekly, _process_social_affordability,
                                        _process_social_monthly)
from app.services.market import _process_free_agent_auctions
from app.services.wellness import _process_wellness, _process_annual_events, _process_team_freshness


def process_due_team_events(team, run_global=True):
    """Apply every game event that has come due for a team.

    Invoked on each authenticated request (see app before_request) so that
    day/week-tick events — sponsor income, loan installments, investments,
    stadium degradation, wellness grants, annual events — always fire as soon
    as the game day advances, regardless of which page the manager opens.

    Every underlying processor is idempotent (guarded by week/day/month/year
    ids), so repeated calls within the same period are no-ops. Income is
    credited before costs so the federation emergency loan only triggers when
    the team is genuinely insolvent.

    run_global=False skips world-wide work (free-agent auctions): the scheduler
    runs it once per tick instead of once per team.
    """
    # Bot teams (public championship fillers) have no manager, finances or market
    # activity — skip the entire economic loop for them.
    if getattr(team, 'is_bot', False):
        return

    # Global: resolve any auctions whose windows have closed (may credit/debit
    # this team as buyer or seller).
    if run_global:
        _process_free_agent_auctions()

    # Income first
    _process_sponsor_payments(team)
    _process_investments(team)

    # Then costs (loans run last among financials → federation check sees final budget)
    _process_scouting_payment(team)
    _process_loan_payments(team)

    # Non-financial / mixed
    _process_wellness(team)
    _process_social_weekly(team)
    _process_social_affordability(team)
    _process_social_monthly(team)
    _process_stadium_degradation(team)
    _process_annual_events(team)
    _process_gold_features(team)
    _process_team_freshness(team)
