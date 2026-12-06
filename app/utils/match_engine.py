"""
match_engine.py — Simulazione delle partite (amichevoli, PvP, leghe, campionato).

Tutte le costanti di bilanciamento sono in app/parametri.py.
"""
import json
import os
import random
from datetime import datetime

from app import parametri as P
from app.utils import commentary


def get_goal_coeff():
    """Global goal coefficient (env GOAL_COEFF overrides parametri.GOAL_COEFF)."""
    return float(os.environ.get('GOAL_COEFF', P.GOAL_COEFF))


def get_injury_base():
    """Base injury probability per turn (env INJURY_BASE overrides parametri.INJURY_BASE)."""
    return float(os.environ.get('INJURY_BASE', P.INJURY_BASE))


# Formation caps: 1 goalkeeper + up to 3 defenders + up to 3 attackers.
MAX_DEFENDERS = P.MAX_DEFENDERS
MAX_ATTACKERS = P.MAX_ATTACKERS
FRESH_MIN = P.FRESHNESS_MATCH_THRESHOLD

_BOT_FIRST_NAMES = ['Marco', 'Luigi', 'Giovanni', 'Pietro', 'Antonio',
                    'Sandro', 'Fabio', 'Carlo', 'Pino', 'Dario']
_BOT_LAST_NAMES = ['Rossi', 'Bianchi', 'Ferrari', 'Russo', 'Esposito']


def player_to_dict(player):
    """Convert a SQLAlchemy Player ORM object to a lineup dict."""
    return {
        'player_id': player.id,
        'name': player.name,
        'type': player.type,
        'porta': player.porta,
        'difesa': player.difesa,
        'attacco': player.attacco,
        'resistenza': player.resistenza,
        'freshness': player.freshness,
    }


def _formation_tactic(formation):
    t = getattr(formation, 'tactic', None) or 'equilibrato'
    return t if t in P.TACTICS else 'equilibrato'


def build_home_lineup(team, formation):
    """
    Build initial lineup JSON dict from team's saved TeamFormation + Player objects.
    Excludes players with freshness < 2 and tries to fill gaps from reserves.
    """
    from app.models.team import Player

    def load_player(pid):
        if pid is None:
            return None
        p = Player.query.get(pid)
        if p is None or p.team_id != team.id:
            return None
        return p

    # Teams in a ritiro play with freshness pinned to 3 for the whole match.
    in_ritiro = bool(getattr(team, 'ritiro_end_day', 0) and team.ritiro_end_day > 0)
    if in_ritiro:
        def d3(p):
            d = player_to_dict(p)
            d['freshness'] = 3.0
            return d
        gk = load_player(formation.goalkeeper_id)
        defs = [load_player(pid) for pid in formation.defender_ids]
        atts = [load_player(pid) for pid in formation.attacker_ids]
        res = [load_player(pid) for pid in formation.reserve_ids]
        return {
            'engagement': formation.engagement,
            'tactic': _formation_tactic(formation),
            'frozen_freshness': 3.0,
            'goalkeeper': d3(gk) if gk else None,
            'defenders': [d3(p) for p in defs if p is not None],
            'attackers': [d3(p) for p in atts if p is not None],
            'reserves':  [d3(p) for p in res if p is not None],
        }

    # Load all players from formation
    gk_player = load_player(formation.goalkeeper_id)
    defender_players = [load_player(pid) for pid in formation.defender_ids]
    defender_players = [p for p in defender_players if p is not None]
    attacker_players = [load_player(pid) for pid in formation.attacker_ids]
    attacker_players = [p for p in attacker_players if p is not None]
    reserve_players = [load_player(pid) for pid in formation.reserve_ids]
    reserve_players = [p for p in reserve_players if p is not None]

    # Filter reserves to only fresh ones (freshness >= 2)
    available_reserves = [p for p in reserve_players if p.freshness >= FRESH_MIN]

    def maybe_replace(player, role_label):
        """If player has freshness < 2, try to replace with first available reserve."""
        if player is None:
            return None
        if player.freshness >= FRESH_MIN:
            return player
        # Player excluded — try reserve replacement
        if available_reserves:
            replacement = available_reserves.pop(0)
            return replacement
        # No replacement available
        return None

    # Process goalkeeper
    final_gk = maybe_replace(gk_player, 'goalkeeper')

    # Process defenders
    final_defenders = []
    for p in defender_players:
        result = maybe_replace(p, 'defender')
        if result is not None:
            final_defenders.append(result)

    # Process attackers
    final_attackers = []
    for p in attacker_players:
        result = maybe_replace(p, 'attacker')
        if result is not None:
            final_attackers.append(result)

    # Remaining available reserves become actual reserves in the lineup
    final_reserves = list(available_reserves)

    lineup = {
        'engagement': formation.engagement,
        'tactic': _formation_tactic(formation),
        'goalkeeper': player_to_dict(final_gk) if final_gk else None,
        'defenders': [player_to_dict(p) for p in final_defenders],
        'attackers': [player_to_dict(p) for p in final_attackers],
        'reserves': [player_to_dict(p) for p in final_reserves],
    }
    return lineup


def _random_bot_skills():
    """Generate 4 skills averaging to ~2.0, each in [0.5, 2.5]."""
    skills = []
    for _ in range(4):
        s = random.uniform(0.5, 2.5)
        skills.append(round(s, 2))
    # Adjust to get average close to 2.0
    total = sum(skills)
    target_total = 8.0
    diff = target_total - total
    # Distribute the difference evenly
    for i in range(4):
        skills[i] = round(min(2.5, max(0.5, skills[i] + diff / 4)), 2)
    return skills


def _bot_player(pid_str, name):
    skills = _random_bot_skills()
    return {
        'player_id': pid_str,
        'name': name,
        'type': 'uomo',
        'porta': skills[0],
        'difesa': skills[1],
        'attacco': skills[2],
        'resistenza': skills[3],
        'freshness': 10.0,
    }


def generate_bot_lineup():
    """Generate 'Squadra del Bar' lineup with 5 bot players."""
    def rname():
        return random.choice(_BOT_FIRST_NAMES) + ' ' + random.choice(_BOT_LAST_NAMES)

    gk = _bot_player('bot_gk', rname())
    def0 = _bot_player('bot_def_0', rname())
    def1 = _bot_player('bot_def_1', rname())
    att0 = _bot_player('bot_att_0', rname())
    att1 = _bot_player('bot_att_1', rname())
    res0 = _bot_player('bot_res_0', rname())
    res1 = _bot_player('bot_res_1', rname())

    return {
        'engagement': 'normale',
        'tactic': random.choice(list(P.TACTICS)),
        'goalkeeper': gk,
        'defenders': [def0, def1],
        'attackers': [att0, att1],
        'reserves': [res0, res1],
    }


def _pick_scorer(lineup_dict):
    """Pick the scorer among players on the field, weighted by their attacco:
    attackers count fully, defenders 30%, goalkeeper 5%. Returns a name or None."""
    pool, weights = [], []
    for slot, w in (('attackers', 1.0), ('defenders', 0.3)):
        for p in lineup_dict.get(slot) or []:
            if p and p.get('name'):
                pool.append(p['name'])
                weights.append(max(0.05, p.get('attacco', 1.0)) * w)
    gk = lineup_dict.get('goalkeeper')
    if gk and gk.get('name'):
        pool.append(gk['name'])
        weights.append(max(0.05, gk.get('attacco', 1.0)) * 0.05)
    if not pool:
        return None
    return random.choices(pool, weights=weights, k=1)[0]


def freshness_factor(freshness):
    """Strength multiplier from freshness: FRESHNESS_STRENGTH_MIN at 0, 1.0 at 10."""
    f = max(0.0, min(10.0, float(freshness if freshness is not None else 10.0)))
    lo = P.FRESHNESS_STRENGTH_MIN
    return lo + (1.0 - lo) * f / 10.0


def chemistry_bonus(lineup_dict):
    """Bonus from many starters of the same type (uomo/donna/cyber)."""
    starters = _starters(lineup_dict)
    counts = {}
    for p in starters:
        t = p.get('type') or 'uomo'
        counts[t] = counts.get(t, 0) + 1
    top = max(counts.values()) if counts else 0
    for need in sorted(P.CHEMISTRY_BONUS, reverse=True):
        if top >= need:
            return P.CHEMISTRY_BONUS[need]
    return 0.0


def _starters(lineup_dict):
    out = []
    gk = lineup_dict.get('goalkeeper')
    if gk:
        out.append(gk)
    out.extend(lineup_dict.get('defenders') or [])
    out.extend(lineup_dict.get('attackers') or [])
    return out


def compute_strength(lineup_dict):
    """Compute {'porta', 'difesa', 'attacco'} for a lineup dict.

    Each player's contribution is scaled by freshness_factor(freshness); the
    whole team gets the chemistry bonus. Specialists count fully in their
    department, every other starter at OFF_ROLE_WEIGHT."""
    gk = lineup_dict.get('goalkeeper')
    defenders = lineup_dict.get('defenders') or []
    attackers = lineup_dict.get('attackers') or []
    starters = _starters(lineup_dict)
    w = P.OFF_ROLE_WEIGHT

    def ff(p):
        return freshness_factor(p.get('freshness', 10.0))

    porta = gk['porta'] * ff(gk) if gk else P.NO_GOALKEEPER_PORTA

    def_ids = {id(p) for p in defenders}
    att_ids = {id(p) for p in attackers}
    difesa = sum(p['difesa'] * ff(p) for p in defenders) \
        + w * sum(p['difesa'] * ff(p) for p in starters if id(p) not in def_ids)
    attacco = sum(p['attacco'] * ff(p) for p in attackers) \
        + w * sum(p['attacco'] * ff(p) for p in starters if id(p) not in att_ids)

    mult = 1.0 + chemistry_bonus(lineup_dict)
    return {
        'porta': round(porta * mult, 2),
        'difesa': round(difesa * mult, 2),
        'attacco': round(attacco * mult, 2),
    }


def goal_probability(att, opp_def, opp_porta, mult=1.0):
    """Probability that ONE scoring chance becomes a goal (soft logistic curve).

    Unlike the old threshold model there is no wall: the weaker side always
    keeps at least GOAL_PROB_FLOOR per chance."""
    k = P.GOAL_CURVE_K
    a = max(0.0, att)
    d = max(0.0, opp_def + opp_porta)
    if a <= 0:
        base = 0.0
    elif d <= 0:
        base = 1.0
    else:
        base = a ** k / (a ** k + d ** k)
    p = P.GOAL_SCALE * get_goal_coeff() * base * mult
    return max(P.GOAL_PROB_FLOOR, min(P.GOAL_PROB_CAP, p))


def tactic_mult(my_tactic, opp_tactic):
    """Goal multiplier from the tactics matchup (rock-paper-scissors)."""
    if P.TACTIC_BEATS.get(my_tactic) == opp_tactic:
        return P.TACTIC_WIN_MULT
    if P.TACTIC_BEATS.get(opp_tactic) == my_tactic:
        return P.TACTIC_LOSE_MULT
    return 1.0


# ── Engagement effects (applied per turn in process_turn) ─────────────────────
_ENGAGEMENT_GOAL_MULT = P.ENGAGEMENT_GOAL_MULT
_ENGAGEMENT_INJURY_ADD = P.ENGAGEMENT_INJURY_ADD
_ENGAGEMENT_FRESH_MULT = P.ENGAGEMENT_FRESH_MULT


def engagement_goal_mult(engagement):
    return _ENGAGEMENT_GOAL_MULT.get(engagement, 1.0)


def engagement_injury_add(engagement):
    return _ENGAGEMENT_INJURY_ADD.get(engagement, 0.0)


def engagement_fresh_mult(engagement):
    return _ENGAGEMENT_FRESH_MULT.get(engagement, 1.0)


def apply_freshness_loss(lineup_dict, delta=-0.3):
    """Reduce freshness of all starters (not reserves) by delta (min 0). Modifies in-place.

    Teams in a ritiro have freshness pinned (frozen_freshness) for the whole
    match, so they neither lose freshness nor get excluded."""
    frozen = lineup_dict.get('frozen_freshness')
    if frozen is not None:
        gk = lineup_dict.get('goalkeeper')
        if gk:
            gk['freshness'] = frozen
        for p in lineup_dict.get('defenders') or []:
            p['freshness'] = frozen
        for p in lineup_dict.get('attackers') or []:
            p['freshness'] = frozen
        return lineup_dict

    for p in _starters(lineup_dict):
        res = max(0.0, min(10.0, p.get('resistenza', 0.0)))
        own = delta * max(0.0, 1.0 - P.RESISTENZA_FRESH_REDUCTION * res)
        p['freshness'] = round(max(0.0, p['freshness'] + own), 2)

    return lineup_dict


def check_freshness_exclusions(lineup_dict):
    """
    Check all slots. Any player with freshness < FRESH_MIN is removed.
    If a starter is removed, try to replace from reserves (first with freshness >= 2).
    Returns (modified_lineup_dict, list_of_excluded_names).
    """
    excluded_names = []
    reserves = lineup_dict.get('reserves') or []

    def get_fresh_reserve():
        for i, r in enumerate(reserves):
            if r['freshness'] >= FRESH_MIN:
                return reserves.pop(i)
        return None

    # Check goalkeeper
    gk = lineup_dict.get('goalkeeper')
    if gk and gk['freshness'] < FRESH_MIN:
        excluded_names.append(gk['name'])
        replacement = get_fresh_reserve()
        lineup_dict['goalkeeper'] = replacement  # None if no replacement

    # Check defenders
    new_defenders = []
    for p in lineup_dict.get('defenders') or []:
        if p['freshness'] < FRESH_MIN:
            excluded_names.append(p['name'])
            replacement = get_fresh_reserve()
            if replacement:
                new_defenders.append(replacement)
        else:
            new_defenders.append(p)
    lineup_dict['defenders'] = new_defenders

    # Check attackers
    new_attackers = []
    for p in lineup_dict.get('attackers') or []:
        if p['freshness'] < FRESH_MIN:
            excluded_names.append(p['name'])
            replacement = get_fresh_reserve()
            if replacement:
                new_attackers.append(replacement)
        else:
            new_attackers.append(p)
    lineup_dict['attackers'] = new_attackers

    lineup_dict['reserves'] = reserves
    return lineup_dict, excluded_names


def roll_injuries(lineup_dict, facility_field_stars=0, injury_add=0.0):
    """
    For each starter, roll injury probability (injury_add raises it per turn,
    e.g. for aggressive engagement). An injured player leaves the field, cannot
    return, and loses 5.0–12.0 freshness (applied to the real player at the end).
    Returns (modified_lineup_dict, list of injury events).
    """
    injury_events = []
    reserves = lineup_dict.get('reserves') or []

    def get_fresh_reserve():
        for i, r in enumerate(reserves):
            if r['freshness'] >= FRESH_MIN:
                return reserves.pop(i)
        return None

    def roll_for_player(p):
        prob = max(0.0, get_injury_base() - p['resistenza'] / P.RESISTENZA_INJURY_DIVISOR
                   - P.GROUND_INJURY_REDUCTION_PER_STAR * facility_field_stars + injury_add)
        return random.random() < prob

    # Goalkeeper
    gk = lineup_dict.get('goalkeeper')
    if gk and roll_for_player(gk):
        replacement = get_fresh_reserve()
        malus = round(random.uniform(P.INJURY_MALUS_MIN, P.INJURY_MALUS_MAX), 1)
        event = {
            'player_name': gk['name'],
            'player_id': gk['player_id'],
            'replaced_by': replacement['name'] if replacement else None,
            'freshness_malus': malus,
        }
        injury_events.append(event)
        lineup_dict['goalkeeper'] = replacement  # None if no replacement

    # Defenders
    new_defenders = []
    for p in list(lineup_dict.get('defenders') or []):
        if roll_for_player(p):
            replacement = get_fresh_reserve()
            malus = round(random.uniform(P.INJURY_MALUS_MIN, P.INJURY_MALUS_MAX), 1)
            event = {
                'player_name': p['name'],
                'player_id': p['player_id'],
                'replaced_by': replacement['name'] if replacement else None,
                'freshness_malus': malus,
            }
            injury_events.append(event)
            if replacement:
                new_defenders.append(replacement)
        else:
            new_defenders.append(p)
    lineup_dict['defenders'] = new_defenders

    # Attackers
    new_attackers = []
    for p in list(lineup_dict.get('attackers') or []):
        if roll_for_player(p):
            replacement = get_fresh_reserve()
            malus = round(random.uniform(P.INJURY_MALUS_MIN, P.INJURY_MALUS_MAX), 1)
            event = {
                'player_name': p['name'],
                'player_id': p['player_id'],
                'replaced_by': replacement['name'] if replacement else None,
                'freshness_malus': malus,
            }
            injury_events.append(event)
            if replacement:
                new_attackers.append(replacement)
        else:
            new_attackers.append(p)
    lineup_dict['attackers'] = new_attackers

    lineup_dict['reserves'] = reserves
    return lineup_dict, injury_events


def apply_role_changes(lineup_dict, role_changes):
    """
    Apply role changes to starters.
    role_changes: {str(player_id): 'goalkeeper'|'defender'|'attacker'}
    Moves a starter from their current role slot to the requested slot.
    Only valid target roles are goalkeeper/defender/attacker.
    """
    if not role_changes:
        return lineup_dict

    valid_roles = {'goalkeeper', 'defender', 'attacker'}

    for pid_str, new_role in role_changes.items():
        if new_role not in valid_roles:
            continue
        try:
            pid = int(pid_str)
        except (ValueError, TypeError):
            pid = pid_str  # bot players have string ids

        # Find the player in their current slot
        player = None
        current_role = None

        gk = lineup_dict.get('goalkeeper')
        if gk and gk['player_id'] == pid:
            player = gk
            current_role = 'goalkeeper'

        if player is None:
            for p in lineup_dict.get('defenders') or []:
                if p['player_id'] == pid:
                    player = p
                    current_role = 'defender'
                    break

        if player is None:
            for p in lineup_dict.get('attackers') or []:
                if p['player_id'] == pid:
                    player = p
                    current_role = 'attacker'
                    break

        if player is None or current_role == new_role:
            continue

        # Snapshot so an out-of-bounds change can be rolled back without
        # losing the moved player from the lineup.
        snap_gk = lineup_dict.get('goalkeeper')
        snap_def = list(lineup_dict.get('defenders') or [])
        snap_att = list(lineup_dict.get('attackers') or [])

        # Remove from current slot
        if current_role == 'goalkeeper':
            lineup_dict['goalkeeper'] = None
        elif current_role == 'defender':
            lineup_dict['defenders'] = [p for p in lineup_dict['defenders'] if p['player_id'] != pid]
        elif current_role == 'attacker':
            lineup_dict['attackers'] = [p for p in lineup_dict['attackers'] if p['player_id'] != pid]

        # Add to new slot
        if new_role == 'goalkeeper':
            # If there's already a goalkeeper, demote them to defender
            existing_gk = lineup_dict.get('goalkeeper')
            if existing_gk:
                lineup_dict['defenders'] = lineup_dict.get('defenders') or []
                lineup_dict['defenders'].append(existing_gk)
            lineup_dict['goalkeeper'] = player
        elif new_role == 'defender':
            lineup_dict['defenders'] = lineup_dict.get('defenders') or []
            lineup_dict['defenders'].append(player)
        elif new_role == 'attacker':
            lineup_dict['attackers'] = lineup_dict.get('attackers') or []
            lineup_dict['attackers'].append(player)

        # Enforce formation caps (1 GK + up to 3 defenders + up to 3 attackers).
        if (len(lineup_dict.get('defenders') or []) > MAX_DEFENDERS
                or len(lineup_dict.get('attackers') or []) > MAX_ATTACKERS
                or lineup_dict.get('goalkeeper') is None):
            lineup_dict['goalkeeper'] = snap_gk
            lineup_dict['defenders'] = snap_def
            lineup_dict['attackers'] = snap_att

    return lineup_dict


def apply_pending_subs(lineup_dict, subs_dict):
    """
    Apply pending substitutions.
    subs_dict format: {"swap": [{"out_id": 123, "in_id": 456}, ...]}
    Silently skips invalid swaps.
    """
    swaps = subs_dict.get('swap') or []
    reserves = lineup_dict.get('reserves') or []

    for swap in swaps:
        out_id = swap.get('out_id')
        in_id = swap.get('in_id')
        if out_id is None or in_id is None:
            continue

        # Find the reserve player to bring in
        reserve_player = None
        reserve_idx = None
        for i, r in enumerate(reserves):
            if r['player_id'] == in_id:
                reserve_player = r
                reserve_idx = i
                break
        if reserve_player is None:
            continue

        # Find the starter player to take out
        # Check goalkeeper
        gk = lineup_dict.get('goalkeeper')
        if gk and gk['player_id'] == out_id:
            reserves[reserve_idx] = gk
            lineup_dict['goalkeeper'] = reserve_player
            continue

        # Check defenders
        swapped = False
        new_defenders = []
        for p in lineup_dict.get('defenders') or []:
            if not swapped and p['player_id'] == out_id:
                reserves[reserve_idx] = p
                new_defenders.append(reserve_player)
                swapped = True
            else:
                new_defenders.append(p)
        if swapped:
            lineup_dict['defenders'] = new_defenders
            continue

        # Check attackers
        new_attackers = []
        for p in lineup_dict.get('attackers') or []:
            if not swapped and p['player_id'] == out_id:
                reserves[reserve_idx] = p
                new_attackers.append(reserve_player)
                swapped = True
            else:
                new_attackers.append(p)
        if swapped:
            lineup_dict['attackers'] = new_attackers

    lineup_dict['reserves'] = reserves
    return lineup_dict


def _team_labels(match):
    """Team names for the commentary, with generic fallbacks (bots / simulations)."""
    home = getattr(match, 'home_team', None)
    away = getattr(match, 'away_team', None)
    if getattr(match, 'away_team_id', 0) is None and away is None and home is not None:
        away_name = 'la Squadra del Bar'
    else:
        away_name = getattr(away, 'name', None) or 'la squadra ospite'
    return {'home': getattr(home, 'name', None) or 'la squadra di casa', 'away': away_name}


def process_turn(match, facility_field_stars=0):
    """
    Main turn processor. Modifies match in-place.
    Called when a turn needs to advance.
    """
    # 1. Parse lineups
    home_lineup = json.loads(match.home_lineup_json or '{}')
    away_lineup = json.loads(match.away_lineup_json or '{}')

    # 2. Apply pending subs + role changes
    home_subs = json.loads(match.home_pending_subs_json or '{}')
    if home_subs:
        home_lineup = apply_pending_subs(home_lineup, home_subs)
        home_lineup = apply_role_changes(home_lineup, home_subs.get('role_changes', {}))
    # Away subs only for a real (human) away team
    if match.away_team_id is not None:
        away_subs = json.loads(match.away_pending_subs_json or '{}')
        if away_subs:
            away_lineup = apply_pending_subs(away_lineup, away_subs)
            away_lineup = apply_role_changes(away_lineup, away_subs.get('role_changes', {}))

    home_eng = home_lineup.get('engagement', 'normale')
    away_eng = away_lineup.get('engagement', 'normale')

    home_tac = home_lineup.get('tactic', 'equilibrato')
    away_tac = away_lineup.get('tactic', 'equilibrato')

    # 3. Freshness loss (halved for low engagement, +20% for pressing,
    #    reduced per player by resistenza — see apply_freshness_loss)
    base_loss = P.FRESHNESS_LOSS_PER_TURN
    home_lineup = apply_freshness_loss(home_lineup, delta=base_loss * engagement_fresh_mult(home_eng)
                                       * P.TACTIC_FRESH_MULT.get(home_tac, 1.0))
    away_lineup = apply_freshness_loss(away_lineup, delta=base_loss * engagement_fresh_mult(away_eng)
                                       * P.TACTIC_FRESH_MULT.get(away_tac, 1.0))

    # 4. Check freshness exclusions
    home_lineup, home_excluded = check_freshness_exclusions(home_lineup)
    away_lineup, away_excluded = check_freshness_exclusions(away_lineup)

    # 5. Roll injuries (+3% per player for high engagement)
    home_lineup, home_injuries = roll_injuries(
        home_lineup, facility_field_stars, injury_add=engagement_injury_add(home_eng))
    away_lineup, away_injuries = roll_injuries(
        away_lineup, 0, injury_add=engagement_injury_add(away_eng))

    # 5b. Forfeit: a team with fewer than 5 players on the field loses 0-3.
    def _on_field(lu):
        return ((1 if lu.get('goalkeeper') else 0)
                + len(lu.get('defenders') or [])
                + len(lu.get('attackers') or []))

    home_n = _on_field(home_lineup)
    away_n = _on_field(away_lineup)
    min_n = P.MIN_PLAYERS_ON_FIELD
    if home_n < min_n or away_n < min_n:
        events = []
        if away_n < min_n and home_n >= min_n:
            match.home_score, match.away_score = 3, 0
            events.append({'team': 'home', 'type': 'forfeit',
                           'text': 'Vittoria a tavolino 3-0: avversario con meno di 5 giocatori in campo.'})
        else:
            match.home_score, match.away_score = 0, 3
            events.append({'team': 'away', 'type': 'forfeit',
                           'text': 'Sconfitta a tavolino 0-3: meno di 5 giocatori in campo.'})
        turns = json.loads(match.turns_json or '[]')
        turns.append({
            'turn': match.current_turn,
            'home_str': compute_strength(home_lineup),
            'away_str': compute_strength(away_lineup),
            'home_goal_val': None, 'away_goal_val': None,
            'home_goal': False, 'away_goal': False,
            'home_goals': 0, 'away_goals': 0,
            'events': events, 'forfeit': True,
        })
        match.home_lineup_json = json.dumps(home_lineup)
        match.away_lineup_json = json.dumps(away_lineup)
        match.turns_json = json.dumps(turns)
        match.home_pending_subs_json = '{}'
        match.away_pending_subs_json = '{}'
        match.last_turn_at = datetime.utcnow()
        match.status = 'completed'
        finalize_match(match)
        return

    # 6. Compute strengths
    home_str = compute_strength(home_lineup)
    away_str = compute_strength(away_lineup)

    # 7-8. Goal model (soft curve, see goal_probability / parametri.py).
    #   Each team gets GOAL_CHANCES_PER_TURN chances per turn; each one scores
    #   with probability p. No scoring on the opening turn (T0).
    home_mult = engagement_goal_mult(home_eng) * tactic_mult(home_tac, away_tac)
    away_mult = engagement_goal_mult(away_eng) * tactic_mult(away_tac, home_tac)
    home_p = goal_probability(home_str['attacco'], away_str['difesa'], away_str['porta'], home_mult)
    away_p = goal_probability(away_str['attacco'], home_str['difesa'], home_str['porta'], away_mult)

    def _roll(p):
        return sum(1 for _ in range(P.GOAL_CHANCES_PER_TURN) if random.random() < p)

    kickoff = match.current_turn == 0
    home_goals = 0 if kickoff else _roll(home_p)
    away_goals = 0 if kickoff else _roll(away_p)
    home_scores = home_goals > 0
    away_scores = away_goals > 0
    match.home_score += home_goals
    match.away_score += away_goals

    # 9. Build events list (varied commentary)
    events = []
    labels = _team_labels(match)
    for side, n, lu in (('home', home_goals, home_lineup), ('away', away_goals, away_lineup)):
        for _ in range(n):
            scorer = _pick_scorer(lu)
            events.append({'team': side, 'type': 'goal', 'scorer': scorer,
                           'text': commentary.goal_text(scorer, labels[side])})
        if n >= 2:
            events.append({'team': side, 'type': 'chance', 'text': commentary.double_text(labels[side])})
    # Near misses: a team that pushed hard (p high) but didn't score.
    if not kickoff:
        for side, n, p, lu, opp_lu in (('home', home_goals, home_p, home_lineup, away_lineup),
                                       ('away', away_goals, away_p, away_lineup, home_lineup)):
            if n == 0 and random.random() < min(0.8, p * 2):
                gk = (opp_lu.get('goalkeeper') or {}).get('name')
                events.append({'team': side, 'type': 'chance',
                               'text': commentary.chance_text(_pick_scorer(lu), gk)})
        if match.current_turn == 1:
            for side, tac, opp_tac in (('home', home_tac, away_tac), ('away', away_tac, home_tac)):
                if P.TACTIC_BEATS.get(tac) == opp_tac:
                    events.append({'team': side, 'type': 'tactic',
                                   'text': commentary.tactic_text(labels[side], P.TACTICS[tac]['label'])})

    for name in home_excluded:
        events.append({'team': 'home', 'type': 'freshness', 'text': f'{name} escluso per stanchezza'})
    for name in away_excluded:
        events.append({'team': 'away', 'type': 'freshness', 'text': f'{name} escluso per stanchezza'})

    for inj in home_injuries:
        txt = f'{inj["player_name"]} infortunato'
        if inj['replaced_by']:
            txt += f', sostituito da {inj["replaced_by"]}'
        events.append({'team': 'home', 'type': 'injury', 'text': txt})

    for inj in away_injuries:
        txt = f'{inj["player_name"]} infortunato'
        if inj['replaced_by']:
            txt += f', sostituito da {inj["replaced_by"]}'
        events.append({'team': 'away', 'type': 'injury', 'text': txt})

    # 10. Append turn record
    turns = json.loads(match.turns_json or '[]')
    turn_record = {
        'turn': match.current_turn,
        'home_str': home_str,
        'away_str': away_str,
        'home_goal_val': round(home_p, 3),
        'away_goal_val': round(away_p, 3),
        'home_goal': home_scores,
        'away_goal': away_scores,
        'home_goals': home_goals,
        'away_goals': away_goals,
        # Share of attacking pressure (0-100) for the home side this turn
        'home_pressure': int(round(100 * home_p / (home_p + away_p))) if (home_p + away_p) > 0 else 50,
        'events': events,
    }
    turns.append(turn_record)

    # 11. Accumulate injuries
    all_injuries = json.loads(match.injuries_json or '[]')
    for inj in home_injuries:
        all_injuries.append({'player_id': inj['player_id'], 'malus': inj['freshness_malus']})
    # Away injuries (bot players have string IDs, finalize_match skips them)
    for inj in away_injuries:
        all_injuries.append({'player_id': inj['player_id'], 'malus': inj['freshness_malus']})

    # 12. Update match
    match.home_lineup_json = json.dumps(home_lineup)
    match.away_lineup_json = json.dumps(away_lineup)
    match.turns_json = json.dumps(turns)
    match.injuries_json = json.dumps(all_injuries)
    match.home_pending_subs_json = '{}'
    match.away_pending_subs_json = '{}'
    match.current_turn += 1
    match.last_turn_at = datetime.utcnow()

    # 13. Check end condition
    if match.current_turn == 7:
        # After turn 6: check if scores equal → extra time (turn 7)
        if match.home_score == match.away_score:
            # Extra time — let it continue (current_turn is now 7)
            pass
        else:
            match.status = 'completed'
            finalize_match(match)
    elif match.current_turn > 7:
        # After turn 7: always complete
        match.status = 'completed'
        finalize_match(match)


def finalize_match(match):
    """Apply match end effects to real Player objects."""
    from app import db
    from app.models.team import Player, Team

    # Persist the in-match freshness loss to real players.
    # Skip ritiro lineups (freshness frozen) and bot lineups (no real team).
    def persist_freshness(lineup_json, team_id):
        if team_id is None:
            return
        lineup = json.loads(lineup_json or '{}')
        if lineup.get('frozen_freshness') is not None:
            return
        slots = []
        gk = lineup.get('goalkeeper')
        if gk:
            slots.append(gk)
        slots += lineup.get('defenders') or []
        slots += lineup.get('attackers') or []
        slots += lineup.get('reserves') or []
        for pd in slots:
            pid = pd.get('player_id')
            if isinstance(pid, int):
                player = Player.query.get(pid)
                if player:
                    player.freshness = round(pd.get('freshness', player.freshness), 1)

    persist_freshness(match.home_lineup_json, match.home_team_id)
    persist_freshness(match.away_lineup_json, match.away_team_id)

    # Apply injury maluses (can go negative)
    injuries = json.loads(match.injuries_json or '[]')
    for inj in injuries:
        pid = inj.get('player_id')
        malus = inj.get('malus', 0)
        if isinstance(pid, int):
            player = Player.query.get(pid)
            if player:
                player.freshness = round(player.freshness + malus, 1)

    # Streaming revenue: home team earns 100k per facility_stream star
    home_team = Team.query.get(match.home_team_id)
    if home_team and home_team.facility_stream > 0:
        from app.utils import ledger
        ledger.record(home_team, home_team.facility_stream * P.STREAMING_REVENUE_PER_STAR,
                      ledger.CAT_STREAMING, 'Ricavi streaming partita')

    # Social influence: per-home-match bonuses for active effects
    if home_team:
        from app.utils import ledger, social
        state = social.compute_state(home_team)
        mult = state['multiplier']
        match_bonus = 0
        for key in state['active']:
            if state['applies'][key] and not social.SOCIAL_EFFECTS[key].get('doubler'):
                match_bonus += social.SOCIAL_EFFECTS[key]['match_bonus']
        match_bonus *= mult
        if match_bonus > 0:
            ledger.record(home_team, match_bonus, ledger.CAT_SOCIAL,
                          'Influenza: incasso partita in casa')

    db.session.commit()


def _home_ground_stars(match):
    return match.home_team.facility_ground if match.home_team else 0


def team_has_match_on_day(team_id, game_day):
    """True if the team already has a friendly (any status) on this game day.
    Used to enforce one friendly per day."""
    from app import db
    from app.models.game import FriendlyMatch
    return db.session.query(FriendlyMatch.id).filter(
        FriendlyMatch.game_day == game_day,
        db.or_(FriendlyMatch.home_team_id == team_id,
               FriendlyMatch.away_team_id == team_id),
    ).first() is not None


def advance_match_if_due(match, turn_seconds):
    """Advance one turn if the turn timer has elapsed. Used by the live view and
    by the scheduler so abandoned matches still progress turn by turn."""
    from datetime import datetime as _dt, timedelta as _td
    if match.status != 'active' or match.last_turn_at is None:
        return False
    if _dt.utcnow() >= match.last_turn_at + _td(seconds=turn_seconds):
        process_turn(match, _home_ground_stars(match))
        return True
    return False


def simulate_match_to_completion(match, max_turns=50):
    """Run all remaining turns instantly until the match is completed.
    Used to auto-resolve a Sunday match when neither manager connects."""
    guard = 0
    while match.status == 'active' and guard < max_turns:
        process_turn(match, _home_ground_stars(match))
        guard += 1


def match_highlights(turns):
    """Summary for the post-match screen: scorers per side, average pressure,
    MVP (top scorer) and the biggest moments."""
    scorers = {'home': {}, 'away': {}}
    pressures = []
    chances = {'home': 0, 'away': 0}
    for t in turns:
        if t.get('home_pressure') is not None:
            pressures.append(t['home_pressure'])
        for ev in t.get('events', []):
            side = ev.get('team')
            if side not in scorers:
                continue
            if ev.get('type') == 'goal':
                name = ev.get('scorer') or '—'
                scorers[side][name] = scorers[side].get(name, 0) + 1
            elif ev.get('type') == 'chance':
                chances[side] += 1
    all_scorers = [(n, c, side) for side in scorers for n, c in scorers[side].items() if n != '—']
    mvp = max(all_scorers, key=lambda x: x[1]) if all_scorers else None
    home_pressure = round(sum(pressures) / len(pressures)) if pressures else 50
    return {
        'home_scorers': sorted(scorers['home'].items(), key=lambda x: -x[1]),
        'away_scorers': sorted(scorers['away'].items(), key=lambda x: -x[1]),
        'home_pressure': home_pressure,
        'away_pressure': 100 - home_pressure,
        'home_chances': chances['home'],
        'away_chances': chances['away'],
        'mvp': {'name': mvp[0], 'goals': mvp[1], 'team': mvp[2]} if mvp else None,
    }
