"""Checklist "primi passi" per i nuovi manager (mostrata in dashboard)."""
from app.models.game import (TeamFormation, FriendlyMatch, ActiveSponsor, TrainingRecord,
                             TeamWeeklyOffer)


def onboarding_steps(team):
    """Returns {'steps': [...], 'done': n, 'total': n, 'complete': bool}.
    Each step is derived from real game state, so it ticks itself off."""
    from app import db
    form = TeamFormation.query.filter_by(team_id=team.id).first()
    has_formation = bool(form and (form.goalkeeper_id or form.defender_ids or form.attacker_ids))
    played = db.session.query(FriendlyMatch.id).filter(
        db.or_(FriendlyMatch.home_team_id == team.id, FriendlyMatch.away_team_id == team.id)
    ).first() is not None
    sponsor = ActiveSponsor.query.filter_by(team_id=team.id).first() is not None
    trained = TrainingRecord.query.filter_by(team_id=team.id).first() is not None
    bought = TeamWeeklyOffer.query.filter_by(team_id=team.id, purchased=True).first() is not None
    facility = any((team.facility_training, team.facility_stream, team.facility_locker, team.facility_ground))

    steps = [
        {'key': 'formation', 'label': 'Schiera la formazione e scegli una tattica',
         'hint': 'Portiere, difensori e attaccanti: la tattica giusta vale +12% di gol.',
         'endpoint': 'game.formation', 'done': has_formation},
        {'key': 'match', 'label': 'Gioca la prima partita',
         'hint': 'Mercoledì e domenica sono match day: sfida la Squadra del Bar.',
         'endpoint': 'match.lobby', 'done': played},
        {'key': 'sponsor', 'label': 'Firma uno sponsor',
         'hint': 'Ogni venerdì arriva un\'offerta: è la tua entrata principale.',
         'endpoint': 'events.sponsors', 'done': sponsor},
        {'key': 'training', 'label': 'Allena i giocatori',
         'hint': 'Martedì e giovedì. I giovani talenti 🌱 crescono molto più in fretta.',
         'endpoint': 'events.training', 'done': trained},
        {'key': 'market', 'label': 'Acquista un giocatore dal mercato',
         'hint': 'Un\'offerta a settimana a €250.000: occhio ai giovani con potenziale.',
         'endpoint': 'events.market', 'done': bought},
        {'key': 'stadium', 'label': 'Potenzia una struttura dello stadio',
         'hint': 'Lo streaming paga a ogni partita in casa; il manto erboso riduce gli infortuni.',
         'endpoint': 'game.stadium', 'done': facility},
    ]
    done = sum(1 for s in steps if s['done'])
    return {'steps': steps, 'done': done, 'total': len(steps), 'complete': done == len(steps)}
