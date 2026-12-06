"""Smoke tests for pages and the new endpoints."""
import json

import pytest


@pytest.mark.parametrize('url', ['/game/dashboard', '/game/formation', '/game/guida', '/game/my-team',
                                 '/notifications/', '/events/market', '/premium/'])
def test_pages_render(client, url):
    resp = client.get(url)
    assert resp.status_code == 200, url


def test_pwa_files(app):
    c = app.test_client()
    sw = c.get('/sw.js')
    assert sw.status_code == 200
    assert sw.headers['Service-Worker-Allowed'] == '/'
    assert 'javascript' in sw.content_type
    mf = c.get('/manifest.webmanifest')
    assert mf.status_code == 200
    assert json.loads(mf.data)['display'] == 'standalone'
    assert c.get('/offline').status_code == 200
    assert c.get('/static/icons/icon-192.png').status_code == 200


def test_dashboard_shows_onboarding_and_can_dismiss(client, manager):
    assert 'PRIMI PASSI' in client.get('/game/dashboard').get_data(as_text=True)
    client.post('/game/onboarding/dismiss')
    assert 'PRIMI PASSI' not in client.get('/game/dashboard').get_data(as_text=True)


def test_save_tactic(client, manager):
    from app.models.game import TeamFormation
    f = TeamFormation.query.filter_by(team_id=manager.team.id).one()
    data = {'engagement': 'normale', 'tactic': 'contropiede',
            f'role_{f.goalkeeper_id}': 'goalkeeper'}
    for pid in f.defender_ids:
        data[f'role_{pid}'] = 'defender'
    for pid in f.attacker_ids:
        data[f'role_{pid}'] = 'attacker'
    assert client.post('/game/formation', data=data).status_code == 200
    assert TeamFormation.query.filter_by(team_id=manager.team.id).one().tactic == 'contropiede'


def test_invalid_tactic_falls_back(client, manager):
    from app.models.game import TeamFormation
    client.post('/game/formation', data={'engagement': 'normale', 'tactic': 'catenaccio-hack'})
    assert TeamFormation.query.filter_by(team_id=manager.team.id).one().tactic == 'equilibrato'


def test_notifications_api_and_open(client, manager):
    from app.services.notifications import notify_user
    notify_user(manager, 'match', 'Test', 'key-a', link='/match/')
    d = client.get('/notifications/api/unread?after=0').get_json()
    assert d['count'] == 1 and d['max_id'] >= 1 and d['items'][0]['text'] == 'Test'
    r = client.get(d['items'][0]['url'])
    assert r.status_code == 302 and r.headers['Location'].endswith('/match/')
    assert client.get('/notifications/api/unread').get_json()['count'] == 0


def test_notification_open_rejects_external_links(client, manager):
    from app.services.notifications import notify_user
    from app.models.notification import Notification
    notify_user(manager, 'info', 'x', 'evil', link='//evil.example.com')
    n = Notification.query.filter_by(dedupe_key='evil').one()
    r = client.get(f'/notifications/{n.id}/open')
    assert 'evil.example.com' not in r.headers['Location']


def test_completed_match_page_shows_highlights(client, manager, db):
    from app.models.game import FriendlyMatch
    from app.utils import match_engine as me
    from app.utils.gameclock import get_game_day_number
    team = manager.team
    m = FriendlyMatch(home_team_id=team.id, away_team_id=None, game_day=get_game_day_number(),
                      home_lineup_json=json.dumps(me.build_home_lineup(team, team.formation)),
                      away_lineup_json=json.dumps(me.generate_bot_lineup()), status='active', current_turn=0)
    db.session.add(m)
    db.session.commit()
    me.simulate_match_to_completion(m)
    db.session.commit()
    html = client.get(f'/match/{m.id}').get_data(as_text=True)
    assert 'Marcatori' in html and 'PRESSIONE' in html and 'MVP' in html


def test_gold_freshness_boost_blocked_on_match_day(client, manager, db, monkeypatch):
    import app.utils.gameclock as gc
    monkeypatch.setattr(gc, 'get_game_weekday', lambda: 6)
    manager.gold = 5
    db.session.commit()
    client.post('/premium/freshness-boost')
    assert manager.gold == 5                       # nothing spent


def test_gold_freshness_boost_works_on_normal_days(client, manager, db, monkeypatch):
    import app.utils.gameclock as gc
    monkeypatch.setattr(gc, 'get_game_weekday', lambda: 1)
    manager.gold = 5
    for p in manager.team.players.all():
        p.freshness = 5.0
    db.session.commit()
    client.post('/premium/freshness-boost')
    assert manager.gold == 4
    assert all(p.freshness == 7.0 for p in manager.team.players.all())
