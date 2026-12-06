import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ['DATABASE_URL'] = 'sqlite://'          # in-memory
os.environ['SECRET_KEY'] = 'test-secret'
os.environ['ADMIN_PASSWORD'] = 'test-admin-password-123'
os.environ['SCHEDULER_ENABLED'] = '0'
os.environ.pop('BREVO_API_KEY', None)             # never send real e-mails


@pytest.fixture()
def app():
    from app import create_app, db
    application = create_app()
    application.config.update(TESTING=True, WTF_CSRF_ENABLED=False, RATELIMIT_ENABLED=False)
    with application.app_context():
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def db(app):
    from app import db as _db
    return _db


@pytest.fixture()
def manager(db):
    """A verified user with a team of 9 players and a saved formation."""
    from app.models.user import User
    from app.models.team import Team, Player
    from app.models.game import TeamFormation
    import json

    user = User(username='mister', email='mister@example.com', is_verified=True)
    user.set_password('password123')
    db.session.add(user)
    db.session.flush()
    team = Team(name='Neo Milano', city='Milano', stadium='Arena 2099', manager_id=user.id)
    db.session.add(team)
    db.session.flush()
    players = []
    for i in range(9):
        p = Player(name=f'Giocatore {i}', type='uomo', age=22, porta=3.0, difesa=3.0,
                   attacco=3.0, resistenza=3.0, is_free_agent=False, team_id=team.id,
                   last_freshness_day=0)
        db.session.add(p)
        players.append(p)
    db.session.flush()
    db.session.add(TeamFormation(
        team_id=team.id, engagement='normale', tactic='equilibrato',
        goalkeeper_id=players[0].id,
        defender_ids_json=json.dumps([players[1].id, players[2].id]),
        attacker_ids_json=json.dumps([players[3].id, players[4].id]),
        reserve_ids_json=json.dumps([players[5].id, players[6].id]),
    ))
    db.session.commit()
    return user


@pytest.fixture()
def client(app, manager):
    c = app.test_client()
    resp = c.post('/auth/login', data={'email': 'mister@example.com', 'username': 'mister',
                                       'password': 'password123'}, follow_redirects=False)
    assert resp.status_code == 302, 'login failed'
    return c
