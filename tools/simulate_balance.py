"""simulate_balance.py — Simulatore Monte Carlo del bilanciamento partite.

Gioca migliaia di partite complete con il motore reale (process_turn), senza
database, e confronta il modello gol attuale con il vecchio modello a soglia.

Uso:
    python tools/simulate_balance.py               # report completo
    python tools/simulate_balance.py -n 20000      # più partite
    python tools/simulate_balance.py --seed 1

Metriche: gol medi per squadra, % vittorie della squadra più forte, %
pareggi/supplementari, e la percentuale di partite in cui la squadra debole
segna almeno un gol (con il vecchio modello, oltre un certo divario era 0%).
"""
import argparse
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.utils import match_engine as me  # noqa: E402


class SimMatch:
    def __init__(self, home, away):
        self.home_team_id = None
        self.away_team_id = None
        self.home_team = None
        self.away_team = None
        self.status = 'active'
        self.current_turn = 0
        self.home_score = 0
        self.away_score = 0
        self.last_turn_at = None
        self.home_lineup_json = json.dumps(home)
        self.away_lineup_json = json.dumps(away)
        self.home_pending_subs_json = '{}'
        self.away_pending_subs_json = '{}'
        self.injuries_json = '[]'
        self.turns_json = '[]'


def make_player(pid, avg, spread=0.6, ptype='uomo', freshness=10.0):
    sk = [max(0.5, min(10.0, random.gauss(avg, spread))) for _ in range(4)]
    return {'player_id': f's{pid}', 'name': f'P{pid}', 'type': ptype,
            'porta': sk[0], 'difesa': sk[1], 'attacco': sk[2], 'resistenza': sk[3],
            'freshness': freshness}


def make_lineup(avg, n_def=2, n_att=2, n_res=3, tactic='equilibrato',
                engagement='normale', freshness=10.0, specialist=None):
    """specialist='def' builds a wall: defenders/gk with +3 on difesa/porta."""
    pid = iter(range(10 ** 6))
    lu = {'engagement': engagement, 'tactic': tactic,
          'goalkeeper': make_player(next(pid), avg, freshness=freshness),
          'defenders': [make_player(next(pid), avg, freshness=freshness) for _ in range(n_def)],
          'attackers': [make_player(next(pid), avg, freshness=freshness) for _ in range(n_att)],
          'reserves': [make_player(next(pid), avg, freshness=freshness) for _ in range(n_res)]}
    if specialist == 'def':
        lu['goalkeeper']['porta'] = min(10.0, avg + 3)
        for p in lu['defenders']:
            p['difesa'] = min(10.0, avg + 3)
    return lu


def legacy_goal(att, opp_def, opp_porta, mult):
    """Old threshold model: goal if att*U(0,2)/(def+porta)*mult >= 1, max 1/turn."""
    denom = opp_def + opp_porta
    if denom <= 0:
        return 1
    return 1 if att * random.uniform(0, 2) / denom * mult >= 1.0 else 0


def legacy_strength(lu):
    """Old compute_strength: no freshness, no chemistry, porta default 2.0."""
    gk = lu.get('goalkeeper')
    d, a = lu.get('defenders') or [], lu.get('attackers') or []
    st = ([gk] if gk else []) + d + a
    return {'porta': gk['porta'] if gk else 2.0,
            'difesa': sum(p['difesa'] for p in d) + 0.5 * sum(p['difesa'] for p in st if p not in d),
            'attacco': sum(p['attacco'] for p in a) + 0.5 * sum(p['attacco'] for p in st if p not in a)}


def play_legacy(home, away):
    hs, as_ = legacy_strength(home), legacy_strength(away)
    h = a = 0
    for t in range(1, 7):
        h += legacy_goal(hs['attacco'], as_['difesa'], as_['porta'], 1.0)
        a += legacy_goal(as_['attacco'], hs['difesa'], hs['porta'], 1.0)
    extra = h == a
    if extra:
        h += legacy_goal(hs['attacco'], as_['difesa'], as_['porta'], 1.0)
        a += legacy_goal(as_['attacco'], hs['difesa'], hs['porta'], 1.0)
    return h, a, extra


def play_current(home, away):
    m = SimMatch(home, away)
    while m.status == 'active':
        me.process_turn(m)
    turns = json.loads(m.turns_json)
    return m.home_score, m.away_score, len(turns) > 7


def run(label, n, home_fn, away_fn, engine):
    hg = ag = hw = dr = ex = weak_scored = 0
    for _ in range(n):
        h, a, extra = engine(home_fn(), away_fn())
        hg += h
        ag += a
        hw += h > a
        dr += h == a
        ex += extra
        weak_scored += a > 0
    return {'scenario': label, 'gol_casa': hg / n, 'gol_ospite': ag / n,
            'vince_casa_%': 100 * hw / n, 'pareggi_%': 100 * dr / n,
            'supplementari_%': 100 * ex / n, 'ospite_segna_%': 100 * weak_scored / n}


SCENARIOS = [
    ('Pari livello (3.0 vs 3.0)', lambda: make_lineup(3.0), lambda: make_lineup(3.0)),
    ('Divario medio (4.0 vs 3.0)', lambda: make_lineup(4.0), lambda: make_lineup(3.0)),
    ('Divario forte (6.0 vs 3.0)', lambda: make_lineup(6.0), lambda: make_lineup(3.0)),
    ('Muro difensivo vs 3.0', lambda: make_lineup(3.0, specialist='def'), lambda: make_lineup(3.0)),
    ('Freschi vs stanchi (fresch. 5)', lambda: make_lineup(3.0), lambda: make_lineup(3.0, freshness=5.0)),
    ('Contropiede vs Pressing', lambda: make_lineup(3.0, tactic='contropiede'),
     lambda: make_lineup(3.0, tactic='pressing')),
]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('-n', type=int, default=2000, help='partite per scenario')
    ap.add_argument('--seed', type=int, default=None)
    args = ap.parse_args(argv)
    if args.seed is not None:
        random.seed(args.seed)
    me.finalize_match = lambda match: None   # niente DB

    cols = ['gol_casa', 'gol_ospite', 'vince_casa_%', 'pareggi_%', 'supplementari_%', 'ospite_segna_%']
    print(f'{"scenario":34} {"modello":8} ' + ' '.join(f'{c:>15}' for c in cols))
    for label, hf, af in SCENARIOS:
        for name, eng in (('vecchio', play_legacy), ('nuovo', play_current)):
            r = run(label, args.n, hf, af, eng)
            print(f'{label:34} {name:8} ' + ' '.join(f'{r[c]:15.2f}' for c in cols))
    return 0


if __name__ == '__main__':
    sys.exit(main())
