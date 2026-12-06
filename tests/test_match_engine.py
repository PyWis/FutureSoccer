"""Unit tests for the match engine (pure functions, no database)."""
import json
import random

import pytest

from app import parametri as P
from app.utils import match_engine as me


def player(pid, porta=3.0, difesa=3.0, attacco=3.0, resistenza=3.0, freshness=10.0, ptype='uomo', name=None):
    return {'player_id': pid, 'name': name or f'P{pid}', 'type': ptype, 'porta': porta, 'difesa': difesa,
            'attacco': attacco, 'resistenza': resistenza, 'freshness': freshness}


def lineup(skill=3.0, n_def=2, n_att=2, n_res=2, freshness=10.0, tactic='equilibrato', ptype='uomo'):
    ids = iter(range(1, 100))
    mk = lambda: player(f'x{next(ids)}', skill, skill, skill, skill, freshness, ptype)  # noqa: E731
    return {'engagement': 'normale', 'tactic': tactic, 'goalkeeper': mk(),
            'defenders': [mk() for _ in range(n_def)], 'attackers': [mk() for _ in range(n_att)],
            'reserves': [mk() for _ in range(n_res)]}


class FakeMatch:
    def __init__(self, home, away):
        self.home_team_id = self.away_team_id = None
        self.home_team = self.away_team = None
        self.status = 'active'
        self.current_turn = 0
        self.home_score = self.away_score = 0
        self.last_turn_at = None
        self.home_lineup_json = json.dumps(home)
        self.away_lineup_json = json.dumps(away)
        self.home_pending_subs_json = self.away_pending_subs_json = '{}'
        self.injuries_json = '[]'
        self.turns_json = '[]'


@pytest.fixture(autouse=True)
def no_db(monkeypatch):
    monkeypatch.setattr(me, 'finalize_match', lambda m: None)
    random.seed(1234)


# ── goal probability ─────────────────────────────────────────────────────────

def test_goal_probability_has_no_wall():
    """Old model: zero chance when defense+keeper >= 2x attack. New: never below the floor."""
    p = me.goal_probability(att=5, opp_def=40, opp_porta=10)
    assert p == pytest.approx(P.GOAL_PROB_FLOOR)
    assert p > 0


def test_goal_probability_is_monotonic_and_capped():
    values = [me.goal_probability(a, 10, 3) for a in (1, 5, 10, 20, 50, 500)]
    assert values == sorted(values)
    assert max(values) <= P.GOAL_PROB_CAP


def test_goal_probability_multiplier():
    base = me.goal_probability(10, 10, 3)
    assert me.goal_probability(10, 10, 3, mult=1.1) == pytest.approx(base * 1.1)


# ── strength ─────────────────────────────────────────────────────────────────

def test_freshness_factor_bounds():
    assert me.freshness_factor(10) == pytest.approx(1.0)
    assert me.freshness_factor(0) == pytest.approx(P.FRESHNESS_STRENGTH_MIN)
    assert me.freshness_factor(-5) == pytest.approx(P.FRESHNESS_STRENGTH_MIN)
    assert me.freshness_factor(15) == pytest.approx(1.0)


def test_tired_team_is_weaker():
    fresh = me.compute_strength(lineup(freshness=10))
    tired = me.compute_strength(lineup(freshness=4))
    for k in ('porta', 'difesa', 'attacco'):
        assert tired[k] < fresh[k]


def test_chemistry_bonus():
    mixed = lineup()
    mixed['defenders'][0]['type'] = 'donna'
    mixed['attackers'][0]['type'] = 'cyber'          # 3 uomo out of 5
    four = lineup()
    four['attackers'][0]['type'] = 'cyber'           # 4 uomo
    five = lineup()                                  # 5 uomo
    assert me.chemistry_bonus(mixed) == 0
    assert me.chemistry_bonus(four) == P.CHEMISTRY_BONUS[4]
    assert me.chemistry_bonus(five) == P.CHEMISTRY_BONUS[5]
    assert me.compute_strength(five)['attacco'] > me.compute_strength(mixed)['attacco']


def test_no_goalkeeper_uses_default_porta():
    lu = lineup()
    lu['goalkeeper'] = None
    lu['attackers'][0]['type'] = 'cyber'           # break chemistry: 3 uomo + 1 cyber
    assert me.chemistry_bonus(lu) == 0
    assert me.compute_strength(lu)['porta'] == pytest.approx(P.NO_GOALKEEPER_PORTA)


# ── tactics ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('winner,loser', [('contropiede', 'pressing'), ('pressing', 'possesso'),
                                          ('possesso', 'contropiede')])
def test_tactics_rock_paper_scissors(winner, loser):
    assert me.tactic_mult(winner, loser) == P.TACTIC_WIN_MULT
    assert me.tactic_mult(loser, winner) == P.TACTIC_LOSE_MULT


def test_balanced_tactic_is_neutral():
    for t in P.TACTICS:
        assert me.tactic_mult('equilibrato', t) == 1.0
        assert me.tactic_mult(t, 'equilibrato') == 1.0


# ── freshness / resistenza ───────────────────────────────────────────────────

def test_resistenza_reduces_freshness_loss():
    lu = lineup()
    lu['attackers'][0]['resistenza'] = 10.0
    lu['attackers'][1]['resistenza'] = 0.0
    me.apply_freshness_loss(lu, delta=-1.0)
    strong, weak = lu['attackers']
    assert weak['freshness'] == pytest.approx(9.0)
    assert strong['freshness'] == pytest.approx(10 - (1 - 10 * P.RESISTENZA_FRESH_REDUCTION))


def test_ritiro_freezes_freshness():
    lu = lineup()
    lu['frozen_freshness'] = 3.0
    me.apply_freshness_loss(lu, delta=-1.0)
    assert all(p['freshness'] == 3.0 for p in me._starters(lu))


# ── scorer ───────────────────────────────────────────────────────────────────

def test_scorer_prefers_high_attacco():
    lu = lineup()
    lu['attackers'][0].update(name='Bomber', attacco=9.0)
    lu['attackers'][1].update(name='Panchinaro', attacco=0.5)
    picks = [me._pick_scorer(lu) for _ in range(2000)]
    assert picks.count('Bomber') > 5 * picks.count('Panchinaro')


def test_scorer_none_when_empty():
    assert me._pick_scorer({'goalkeeper': None, 'defenders': [], 'attackers': []}) is None


# ── full turns ───────────────────────────────────────────────────────────────

def test_kickoff_turn_has_no_goals():
    m = FakeMatch(lineup(skill=9), lineup(skill=1))
    me.process_turn(m)
    assert (m.home_score, m.away_score) == (0, 0)
    assert m.current_turn == 1


def test_match_completes_with_consistent_records():
    for _ in range(50):
        m = FakeMatch(lineup(), lineup())
        me.simulate_match_to_completion(m)
        assert m.status == 'completed'
        turns = json.loads(m.turns_json)
        assert len(turns) in (7, 8)                      # T0..T6 (+ extra time)
        assert sum(t['home_goals'] for t in turns) == m.home_score
        assert sum(t['away_goals'] for t in turns) == m.away_score
        for t in turns:
            assert 0 <= t['home_goals'] <= P.GOAL_CHANCES_PER_TURN
            assert 0 <= t['home_pressure'] <= 100
            goals = [e for e in t['events'] if e['type'] == 'goal']
            assert len(goals) == t['home_goals'] + t['away_goals']
        if len(turns) == 7:
            assert m.home_score != m.away_score


def test_forfeit_when_fewer_than_min_players():
    short = lineup(n_def=1, n_att=1, n_res=0)        # 3 players
    m = FakeMatch(lineup(), short)
    me.process_turn(m)
    assert m.status == 'completed'
    assert (m.home_score, m.away_score) == (3, 0)


def test_bot_lineup_has_valid_tactic():
    assert me.generate_bot_lineup()['tactic'] in P.TACTICS


def test_highlights_summary():
    turns = [{'home_pressure': 60, 'events': [
        {'team': 'home', 'type': 'goal', 'scorer': 'A'},
        {'team': 'home', 'type': 'goal', 'scorer': 'A'},
        {'team': 'away', 'type': 'goal', 'scorer': 'B'},
        {'team': 'away', 'type': 'chance', 'text': '...'}]},
        {'home_pressure': 40, 'events': []}]
    h = me.match_highlights(turns)
    assert h['home_scorers'] == [('A', 2)]
    assert h['mvp'] == {'name': 'A', 'goals': 2, 'team': 'home'}
    assert h['home_pressure'] == 50
    assert h['away_chances'] == 1
