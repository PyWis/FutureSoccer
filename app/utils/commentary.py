"""commentary.py — Testi di cronaca variati per il log partita."""
import random

_GOAL = [
    'GOAL! {p} insacca per {t}!',
    'GOAL! Bordata di {p}, rete per {t}!',
    'GOAL! {p} salta il portiere e segna per {t}!',
    'GOAL! Colpo di testa di {p}: {t} esulta!',
    'GOAL! {p} finalizza un\'azione corale di {t}!',
    'GOAL! Tiro a giro di {p}, palla all\'incrocio per {t}!',
]
_GOAL_ANON = ['GOAL! {t} segna!', 'GOAL! Rete di {t}!']
_DOUBLE = ['Doppio colpo per {t} in un solo turno!', 'Che momento per {t}: due reti in pochi minuti!']
_SAVE = [
    'Parata decisiva di {gk} su una conclusione ravvicinata!',
    '{gk} vola e devia in angolo!',
    'Miracolo di {gk}, che chiude lo specchio!',
]
_MISS = [
    'Occasione sprecata da {p}: palla a lato di un soffio.',
    '{p} colpisce il palo!',
    'Conclusione di {p} alta sopra la traversa.',
]
_TACTIC = 'Lettura perfetta per {t}: la tattica «{tac}» mette in difficoltà gli avversari.'


def goal_text(scorer, team_label):
    if scorer:
        return random.choice(_GOAL).format(p=scorer, t=team_label)
    return random.choice(_GOAL_ANON).format(t=team_label)


def double_text(team_label):
    return random.choice(_DOUBLE).format(t=team_label)


def chance_text(shooter, goalkeeper):
    """Near-miss line: a save if the opponent has a goalkeeper, else a miss."""
    if goalkeeper and random.random() < 0.55:
        return random.choice(_SAVE).format(gk=goalkeeper)
    return random.choice(_MISS).format(p=shooter or 'un attaccante')


def tactic_text(team_label, tactic_label):
    return _TACTIC.format(t=team_label, tac=tactic_label)
