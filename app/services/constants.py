"""Costanti di gioco condivise tra route e servizi (ex app/routes/events.py)."""

MAX_ROSTER = 12
SKILLS = ['porta', 'difesa', 'attacco', 'resistenza']
SKILL_LABELS = {'porta': 'Porta', 'difesa': 'Difesa', 'attacco': 'Attacco', 'resistenza': 'Resistenza'}
MAX_SECONDARY = 2
_FACILITY_ATTRS = ['facility_training', 'facility_stream', 'facility_locker', 'facility_ground']
MAX_PHYSIO = 20
MAX_HEALTH = 5
MAX_CYBER  = 5
WELLNESS_PURCHASE_WEEKDAYS = (2, 3, 4, 5, 6)  # Wed–Sun
LOAN_TIERS = {
    'green':  {'multiplier': 1_000_000, 'rate': 0.01, 'label': 'Green',  'color': 'var(--success)'},
    'yellow': {'multiplier': 2_000_000, 'rate': 0.03, 'label': 'Yellow', 'color': '#ffc800'},
    'red':    {'multiplier': 5_000_000, 'rate': 0.09, 'label': 'Red',    'color': 'var(--danger)'},
    'black':  {'multiplier':10_000_000, 'rate': 0.20, 'label': 'Black',  'color': '#888'},
}
MAX_LOANS = 3
FEDERATION_TARGET = 2_000_000   # bring budget up to this when emergency loan fires
BOND_TYPES = {
    'white': {
        'label': 'White', 'color': '#d0d0d0',
        'cost': 10_000_000, 'payout': 10_100_000, 'weeks': 10,
        'max_count': 10, 'degrade_chance': 0, 'degrade_to': None,
    },
    'green': {
        'label': 'Green', 'color': 'var(--success)',
        'cost': 25_000_000, 'payout': 25_500_000, 'weeks': 25,
        'max_count': 10, 'degrade_chance': 0, 'degrade_to': None,
    },
    'yellow': {
        'label': 'Yellow', 'color': '#ffc800',
        'cost': 50_000_000, 'payout': 55_000_000, 'weeks': 50,
        'max_count': 10, 'degrade_chance': 0.01, 'degrade_to': 'green',
    },
    'red': {
        'label': 'Red', 'color': 'var(--danger)',
        'cost': 50_000_000, 'payout': 60_000_000, 'weeks': 50,
        'max_count': 10, 'degrade_chance': 0.05, 'degrade_to': 'green',
    },
    'black': {
        'label': 'Black', 'color': '#999',
        'cost': 100_000_000, 'payout': 150_000_000, 'weeks': 50,
        'max_count': 5, 'degrade_chance': 0.25, 'degrade_to': 'white',
    },
}
MAX_INVESTMENTS = 20
HOF_MAX = 12
HOF_MIN_AGE = 28
HOF_MAX_AGE_HUMAN = 80
HOF_MAX_AGE_CYBER = 99
RITIRO_OPTIONS = {
    'sss': {
        'label': 'SSS: Stazione Spaziale Soccer',
        'icon': '🚀',
        'desc': 'Allenamento a gravità zero',
        'effect': '+2.0 skill casuale per giocatore · freschezza finale → 10',
        'freshness_end': 10.0,
        'extra_cost': None,
    },
    'luna_mare': {
        'label': 'Luna: Mare della Tranquillità',
        'icon': '🌕',
        'desc': 'Allenamento in superficie lunare',
        'effect': '+0.5 tutte le skill per giocatore · freschezza finale → 10',
        'freshness_end': 10.0,
        'extra_cost': None,
    },
    'luna_dark': {
        'label': 'Luna: Dark Side',
        'icon': '🌑',
        'desc': 'Lato oscuro della Luna',
        'effect': 'Titolari top-11: +2.0 skill ruolo, fr→5 · Riserve: +0.5 tutte, fr→7 · Altri: fr→10',
        'freshness_end': None,
        'extra_cost': None,
    },
    'marte': {
        'label': 'Marte: Mons Olimpo',
        'icon': '🔴',
        'desc': 'Allenamento sul vulcano più alto del sistema solare',
        'effect': '+2.0 tutte le skill per giocatore · freschezza finale → 3',
        'freshness_end': 3.0,
        'extra_cost': 'Prestito Mons Olimpo: 50 rate × €4M (€200M totali)',
    },
    'giove': {
        'label': 'Giove: Gravità Aumentata',
        'icon': '🪐',
        'desc': 'Gravità 2.5× — rischio estremo',
        'effect': '80%: +5.0 skill · 20%: skill→0.5 · età+1 anno · freschezza→0',
        'freshness_end': 0.0,
        'extra_cost': 'Prestito Gravity: 100 rate × €10M (€1.000M totali)',
    },
}
RITIRO_BASE_COST = 25_000_000
