from app import db
from datetime import datetime


class Team(db.Model):
    __tablename__ = 'teams'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    city = db.Column(db.String(100), nullable=False)
    stadium = db.Column(db.String(100), nullable=False)
    logo = db.Column(db.String(200), default='default_team.png')
    budget = db.Column(db.Float, default=50_000_000.0)
    wins = db.Column(db.Integer, default=0)
    draws = db.Column(db.Integer, default=0)
    losses = db.Column(db.Integer, default=0)
    goals_for = db.Column(db.Integer, default=0)
    goals_against = db.Column(db.Integer, default=0)
    color_primary = db.Column(db.String(7), default='#00f5ff')
    color_secondary = db.Column(db.String(7), default='#7b2fff')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Public monthly championship: bot teams fill empty group slots; current_tier
    # is the division a team belongs to between months (elite|gold|silver|bronze|iron).
    is_bot = db.Column(db.Boolean, default=False, index=True)
    current_tier = db.Column(db.String(10), default='iron', index=True)

    # Game events tracking
    scouting_paid_week_id = db.Column(db.Integer, default=-1)
    scouting_enabled = db.Column(db.Boolean, default=False)
    last_processed_day = db.Column(db.Integer, default=-1)
    dark_sponsor_last_week_id = db.Column(db.Integer, default=-1)  # last week dark sponsor used
    federation_loan_streak = db.Column(db.Integer, default=0)      # consecutive weeks with fed loan

    # Stadium facilities (0 = not built, 1-5 = stars)
    facility_training = db.Column(db.Integer, default=0)   # Impianto di allenamento
    facility_stream   = db.Column(db.Integer, default=0)   # Servizi stream
    facility_locker   = db.Column(db.Integer, default=0)   # Spogliatoi
    facility_ground   = db.Column(db.Integer, default=0)   # Ground
    last_degraded_month = db.Column(db.Integer, default=0) # year*100+month last degradation applied

    # Wellness sessions
    physio_sessions    = db.Column(db.Integer, default=0)   # fisioterapia, max 20
    health_sessions    = db.Column(db.Integer, default=0)   # salute, max 5
    cyber_sessions     = db.Column(db.Integer, default=0)   # cyberfisio, max 5
    locker_last_grant_week_id  = db.Column(db.Integer, default=-1)
    wellness_last_buy_week_id  = db.Column(db.Integer, default=-1)  # one purchase per week window
    soccer_pro_end_week_id     = db.Column(db.Integer, default=-1)  # week Pro expires (-1=never)
    soccer_future_end_week_id  = db.Column(db.Integer, default=-1)
    soccer_future_skill_boosted = db.Column(db.Boolean, default=False)

    # Annual event tracking
    last_age_year    = db.Column(db.Integer, default=0)
    last_retire_year = db.Column(db.Integer, default=0)

    # Premium (Gold) recurring features — billed once per game month
    gold_scouting_active   = db.Column(db.Boolean, default=False)  # Scouting Gold: 1 Gold/mese → 1 giocatore
    gold_scouting_last_month = db.Column(db.Integer, default=0)
    gold_roster_slots      = db.Column(db.Integer, default=0)      # slot rosa extra (max 3), 1 Gold/mese ciascuno
    gold_roster_last_month = db.Column(db.Integer, default=0)
    gold_sponsor_slots     = db.Column(db.Integer, default=0)      # slot sponsor secondario extra (max 1)
    gold_sponsor_last_month = db.Column(db.Integer, default=0)
    xmas_pass_last_year    = db.Column(db.Integer, default=0)      # ultimo anno di gioco in cui è stato dato il Gold di Natale

    # Social / influence
    social_effects_json   = db.Column(db.Text, default='[]')   # active effect keys (max 3)
    social_deactivated_json = db.Column(db.Text, default='{}') # {effect_key: deactivated_game_day}
    social_last_month_id  = db.Column(db.Integer, default=0)    # last month monthly bonuses applied
    social_last_week_id   = db.Column(db.Integer, default=-1)   # last week channel freshness charged

    # Ritiro estivo
    ritiro_year     = db.Column(db.Integer, default=0)    # year ritiro was bought or penalty applied
    ritiro_type     = db.Column(db.String(20), nullable=True)  # sss|luna_mare|luna_dark|marte|giove
    ritiro_end_day  = db.Column(db.Integer, default=-1)   # game day when end effects fire

    manager_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, unique=True)
    manager = db.relationship('User', back_populates='team')

    players = db.relationship('Player', foreign_keys='Player.team_id',
                              back_populates='team', lazy='dynamic')
    hof_players = db.relationship('Player', foreign_keys='Player.hof_team_id',
                                  back_populates='hof_team', lazy='dynamic')

    @property
    def points(self):
        return self.wins * 3 + self.draws

    @property
    def goals_diff(self):
        return self.goals_for - self.goals_against

    @property
    def hof_score(self):
        players = self.hof_players.all()
        return round(min(100.0, sum(p.avg_skill for p in players)), 2)

    @property
    def scouting_active(self):
        from app.utils.gameclock import get_game_week_id
        return self.scouting_paid_week_id == get_game_week_id()

    @property
    def scouting_pending_next_week(self):
        from app.utils.gameclock import get_next_game_week_id
        return self.scouting_enabled and self.scouting_paid_week_id == get_next_game_week_id()

    @property
    def top7_avg_skill(self):
        """Average skill of top-7 players by avg_skill (used for sponsor value)."""
        sorted_players = sorted(self.players.all(), key=lambda p: p.avg_skill, reverse=True)
        top = sorted_players[:7]
        if not top:
            return 0.0
        return round(sum(p.avg_skill for p in top) / len(top), 2)

    def __repr__(self):
        return f'<Team {self.name}>'


def potential_to_stars(potential):
    """5.5→1★ … 9.0→5★ (rough hint, never the exact value)."""
    return max(1, min(5, int((potential - 5.5) / 0.7) + 1))


class Player(db.Model):
    __tablename__ = 'players'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    type = db.Column(db.String(10), default='uomo')   # uomo | donna | cyber
    age = db.Column(db.Integer, default=19)

    # Skills — generati nel range 0.5–6.5, crescono con l'allenamento fino a 10.0
    porta = db.Column(db.Float, default=3.0)
    difesa = db.Column(db.Float, default=3.0)
    attacco = db.Column(db.Float, default=3.0)
    resistenza = db.Column(db.Float, default=3.0)

    # Giovani talenti: tetto nascosto della media skill (None = giocatore normale)
    potential = db.Column(db.Float, nullable=True)

    is_free_agent = db.Column(db.Boolean, default=True)
    is_hof = db.Column(db.Boolean, default=False)        # in Hall of Fame
    freshness = db.Column(db.Float, default=10.0)          # 0–10, starts at 10
    last_freshness_day = db.Column(db.Integer, default=0)  # game day of last freshness update

    # Social: hidden charisma skill + open channels
    carisma = db.Column(db.Integer, default=1)             # hidden: uomo 1-8, cyber 1-5, donna 4-12
    social_instok = db.Column(db.Boolean, default=False)
    social_sportsocial = db.Column(db.Boolean, default=False)
    social_fantasoccer = db.Column(db.Boolean, default=False)
    social_cooldown_json = db.Column(db.Text, default='{}')   # {channel: closed_game_day}

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    team_id = db.Column(db.Integer, db.ForeignKey('teams.id'), nullable=True)
    team = db.relationship('Team', foreign_keys=[team_id], back_populates='players')

    hof_team_id = db.Column(db.Integer, db.ForeignKey('teams.id'), nullable=True)
    hof_team = db.relationship('Team', foreign_keys=[hof_team_id], back_populates='hof_players')

    @property
    def avg_skill(self):
        return round((self.porta + self.difesa + self.attacco + self.resistenza) / 4, 2)

    @property
    def is_growing_talent(self):
        """True while the hidden potential still boosts training."""
        from app.parametri import TALENT_MAX_AGE
        return (self.potential is not None and (self.age or 0) <= TALENT_MAX_AGE
                and self.avg_skill < self.potential)

    @property
    def potential_stars(self):
        """Coarse 1–5 star hint of the hidden potential (used by scouting)."""
        if self.potential is None:
            return 0
        return potential_to_stars(self.potential)

    @property
    def type_icon(self):
        return {'uomo': '👨', 'donna': '👩', 'cyber': '🤖'}.get(self.type, '👤')

    @property
    def type_badge(self):
        return {'uomo': 'badge-cyan', 'donna': 'badge-purple', 'cyber': 'badge-gold'}.get(self.type, 'badge-cyan')

    def __repr__(self):
        return f'<Player {self.name}>'
