"""Monte Carlo balance checks: guard rails for future tuning of app/parametri.py.

They play a few hundred full matches with the real engine; thresholds are wide
enough to be stable with a fixed seed but catch regressions such as a return of
the "unbeatable wall" or scoring exploding/collapsing."""
import random
import statistics

import pytest

from app.utils import match_engine as me
from tools import simulate_balance as sim

N = 400


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setattr(me, 'finalize_match', lambda m: None)
    random.seed(42)


def play_many(home_fn, away_fn, n=N):
    return [sim.play_current(home_fn(), away_fn()) for _ in range(n)]


def test_equal_teams_are_balanced_and_score_realistically():
    res = play_many(lambda: sim.make_lineup(3.0), lambda: sim.make_lineup(3.0))
    goals = [h + a for h, a, _ in res]
    home_wins = sum(h > a for h, a, _ in res) / N
    assert 3.0 <= statistics.mean(goals) <= 6.5
    assert 0.35 <= home_wins <= 0.60


def test_stronger_team_usually_wins():
    res = play_many(lambda: sim.make_lineup(4.5), lambda: sim.make_lineup(3.0))
    assert sum(h > a for h, a, _ in res) / N >= 0.75


def test_defensive_wall_is_not_impenetrable():
    """Regression test for the old threshold model (weak side scored in ~6% of matches)."""
    res = play_many(lambda: sim.make_lineup(3.0, specialist='def'), lambda: sim.make_lineup(3.0))
    assert sum(a > 0 for _, a, _ in res) / N >= 0.40


def test_underdog_can_still_score_against_much_stronger_team():
    res = play_many(lambda: sim.make_lineup(6.0), lambda: sim.make_lineup(3.0))
    assert sum(a > 0 for _, a, _ in res) / N >= 0.25


def test_winning_tactic_gives_an_edge():
    adv = play_many(lambda: sim.make_lineup(3.0, tactic='contropiede'),
                    lambda: sim.make_lineup(3.0, tactic='pressing'), n=800)
    base = play_many(lambda: sim.make_lineup(3.0), lambda: sim.make_lineup(3.0), n=800)
    assert statistics.mean(h - a for h, a, _ in adv) > statistics.mean(h - a for h, a, _ in base)
