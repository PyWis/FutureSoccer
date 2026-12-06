"""
parametri.py — Parametri di gioco di FutureSoccer (FONTE REALE).

Questo modulo è importato dal codice di gioco: modificare un valore qui cambia
davvero il comportamento (motore partita, scheduler, generatori, notifiche).
Le sezioni non ancora collegate sono indicate con "(fonte: …)" e riportano il
modulo dove il valore è tuttora definito.

Alcune costanti restano sovrascrivibili da variabile d'ambiente (vedi
.env.example): dove esiste un override env, è indicato accanto al valore.
"""

# ─────────────────────────────────────────────────────────────────────────────
# OROLOGIO DI GIOCO            (fonte: app/utils/gameclock.py, .env.example)
# ─────────────────────────────────────────────────────────────────────────────
GAME_CLOCK_RATIO = 3600          # secondi reali per ogni giorno di gioco in modalità default
                                 # (env GAME_CLOCK_RATIO; 3600 = 1 ora reale = 1 giorno)
GAME_START = "31 agosto 2099"    # data di inizio del mondo di gioco

# Modalità tempo selezionabili dal superadmin (salvate in GameConfig.time_mode):
#   'default' → GAME_CLOCK_RATIO (1 ora reale = 1 giorno)
#   'week'    → 1 giorno reale ≈ 1 settimana di gioco
#   'month'   → 1 giorno reale = 1 mese di gioco
TIME_MODE_WEEK_DAY_SECONDS = 12_000   # week mode: 3h20m per giorno (7 giorni + pausa = 24h reali)
TIME_MODE_MONTH_DAY_SECONDS = 2_880   # month mode: 48 min per giorno (30 giorni = 24h reali)
WEEK_REAL_SECONDS = 86_400            # in week mode una settimana occupa 24h reali allineate all'ora del server
# Check superadmin:
FREEZE_AUG15 = False                  # blocca il gioco al 15 agosto finché attivo, poi riparte da lì
FAST_AUGUST_DAY_SECONDS = 3_600       # mese veloce: dal 3 agosto, per 24 giorni, 1 ora reale per giorno
FAST_AUGUST_START = "3 agosto"        # (non interviene se il giorno dura già meno di un'ora)
FAST_AUGUST_DAYS = 24

# Giorni della settimana di gioco (0=Lun ... 6=Dom)
TRAINING_WEEKDAYS = (1, 2, 3, 4) # Mar (regolare), Mer (recupero Mar), Gio (regolare), Ven (recupero Gio)
SPONSOR_WEEKDAY = 4              # Venerdì: offerte sponsor
MATCH_WEEKDAYS = (2, 6)          # Mercoledì e Domenica: match day (fonte: match.py / scheduler.py)
WELLNESS_PURCHASE_WEEKDAYS = (2, 3, 4, 5, 6)  # Mer–Dom: acquisto sessioni benessere

# ─────────────────────────────────────────────────────────────────────────────
# PARTITE                      (fonte: questo file → app/utils/match_engine.py)
# ─────────────────────────────────────────────────────────────────────────────
MATCH_TURN_SECONDS = 30          # durata reale di un turno (env MATCH_TURN_SECONDS)
MATCH_REGULAR_TURNS = 6          # turni di gioco regolamentari (+ 1 supplementare in caso di parità)

# Modello gol a curva morbida (sostituisce il vecchio modello a soglia, che
# rendeva impossibile segnare quando Difesa+Porta avversaria >= 2×Attacco).
# Per ogni turno una squadra ha GOAL_CHANCES_PER_TURN occasioni; ciascuna diventa
# gol con probabilità:
#   p = GOAL_SCALE * GOAL_COEFF * A^k / (A^k + D^k) * moltiplicatori
#   con A = attacco, D = difesa + porta avversari, k = GOAL_CURVE_K,
#   poi limitata in [GOAL_PROB_FLOOR, GOAL_PROB_CAP].
GOAL_COEFF = 1.0                 # coefficiente globale (env GOAL_COEFF)
GOAL_CURVE_K = 2.0               # ripidità della curva (più alto = più conta il divario)
GOAL_SCALE = 0.50                # tarato per ~2,4 gol a squadra tra squadre equivalenti
GOAL_CHANCES_PER_TURN = 2        # occasioni per turno → fino a 2 gol per squadra per turno
GOAL_PROB_FLOOR = 0.02           # probabilità minima per occasione: la sorpresa è sempre possibile
GOAL_PROB_CAP = 0.45             # probabilità massima per occasione

# Freschezza in campo: la forza di ogni giocatore è moltiplicata per
#   FRESHNESS_STRENGTH_MIN + (1 - FRESHNESS_STRENGTH_MIN) * freschezza/10
FRESHNESS_STRENGTH_MIN = 0.70    # a freschezza 0 il giocatore rende il 70%

# Resistenza: riduce il calo di freschezza per turno del singolo giocatore
RESISTENZA_FRESH_REDUCTION = 0.04  # −4% di calo per punto (resistenza 10 → −40%)
RESISTENZA_INJURY_DIVISOR = 2500   # riduzione prob. infortunio = resistenza / questo valore

INJURY_BASE = 0.010              # probabilità base infortunio per turno (env INJURY_BASE)
INJURY_MALUS_MIN = -12.0         # malus freschezza minimo per infortunio
INJURY_MALUS_MAX = -5.0          # malus freschezza massimo per infortunio (la freschezza può andare in negativo)
FRESHNESS_LOSS_PER_TURN = -0.3   # calo freschezza dei titolari per turno (prima di resistenza/tattica)
FRESHNESS_MATCH_THRESHOLD = 2.0  # sotto questa soglia il giocatore è escluso/sostituito
GROUND_INJURY_REDUCTION_PER_STAR = 0.001  # Manto Erboso: -0,1 punti percentuali di prob. infortunio per stella
STREAMING_REVENUE_PER_STAR = 100_000      # ricavo streaming per stella, a ogni partita in casa
MIN_PLAYERS_ON_FIELD = 5         # sotto questa soglia: sconfitta a tavolino 0-3

# Formazione: 1 portiere + fino a MAX_DEFENDERS difensori + fino a MAX_ATTACKERS attaccanti
MAX_DEFENDERS = 3
MAX_ATTACKERS = 3

NO_GOALKEEPER_PORTA = 2.0       # valore di porta usato se la squadra gioca senza portiere

# Peso dei non specialisti nella forza di reparto (es. attacco dei difensori)
OFF_ROLE_WEIGHT = 0.5

# Modificatori di ingaggio
ENGAGEMENT_GOAL_MULT = {         # moltiplicatore gol
    'basso': 0.80, 'moderato': 0.80,        # -20% gol
    'normale': 1.00,
    'aggressivo': 1.10, 'super_aggressivo': 1.10,  # +10% gol
}
ENGAGEMENT_INJURY_ADD = {        # probabilità infortunio aggiuntiva per turno
    'aggressivo': 0.03, 'super_aggressivo': 0.03,
}
ENGAGEMENT_FRESH_MULT = {        # moltiplicatore del calo di freschezza
    'basso': 0.50, 'moderato': 0.50,        # -50% calo freschezza
}

# Tattiche (sasso-carta-forbice): contropiede > pressing > possesso > contropiede.
# 'equilibrato' è neutro contro tutte.
TACTICS = {
    'equilibrato': {'label': 'Equilibrato', 'desc': 'Nessun vantaggio né svantaggio.'},
    'pressing':    {'label': 'Pressing alto', 'desc': 'Batte il possesso, soffre il contropiede. +20% calo freschezza.'},
    'contropiede': {'label': 'Contropiede', 'desc': 'Batte il pressing, soffre il possesso.'},
    'possesso':    {'label': 'Possesso palla', 'desc': 'Batte il contropiede, soffre il pressing.'},
}
TACTIC_BEATS = {'contropiede': 'pressing', 'pressing': 'possesso', 'possesso': 'contropiede'}
TACTIC_WIN_MULT = 1.12           # +12% gol per chi ha la tattica vincente
TACTIC_LOSE_MULT = 0.92          # −8% gol per chi ha la tattica perdente
TACTIC_FRESH_MULT = {'pressing': 1.20}

# Chimica: bonus a tutta la forza se molti titolari sono dello stesso tipo
# (uomo/donna/cyber). Chiave = titolari minimi dello stesso tipo.
CHEMISTRY_BONUS = {5: 0.06, 4: 0.03}

# Autostart / risoluzione sfide PvP
MATCH_AUTOSTART_DELAY_SECONDS = 60     # avvio automatico lato richiesta (fonte: match.py)
MATCH_BACKUP_AUTOCALC_SECONDS = 120    # risoluzione automatica di backup (fonte: scheduler.py)

# ─────────────────────────────────────────────────────────────────────────────
# GIOCATORI E ABILITÀ          (fonte: app/utils/generators.py, app/models/team.py)
# ─────────────────────────────────────────────────────────────────────────────
SKILLS = ['porta', 'difesa', 'attacco', 'resistenza']

# Giovani talenti con potenziale nascosto (fonte: generators.py, events.py/training)
# Un talento ha un tetto "potenziale" (media skill) che non viene mostrato; finché
# è giovane e sotto il potenziale si allena molto meglio.
TALENT_OFFER_CHANCE = 0.12           # prob. che l'offerta settimanale sia un giovane talento
TALENT_OFFER_CHANCE_SCOUTED = 0.25   # con Scouting Avanzato
TALENT_GOLD_SCOUT_CHANCE = 0.20      # con Scouting Gold
TALENT_AGE_RANGE = (16, 18)          # età di un talento alla scoperta
TALENT_START_AVG = (2.0, 2.8)        # media skill iniziale (bassa: il valore è nel futuro)
TALENT_POTENTIAL_RANGE = (5.5, 9.0)  # tetto nascosto della media skill
TALENT_MAX_AGE = 23                  # oltre questa età il bonus di crescita si esaurisce
TALENT_TRAINING_PROB_BONUS = 0.25    # +25 punti percentuali di successo (standard/P50k)
TALENT_TRAINING_EXTRA_DELTA = 0.1    # +0.1 di crescita extra quando l'allenamento riesce
SKILL_GENERATION_MAX = 6.5       # tetto delle abilità alla generazione procedurale
SKILL_ABSOLUTE_MAX = 10.0        # tetto massimo raggiungibile con allenamento/ritiro/social
FRESHNESS_SCALE = (0, 10)        # scala nominale della freschezza
FRESHNESS_DAILY_RECOVERY = 0.3   # recupero freschezza per giorno di riposo (fonte: questo file → services/wellness.py)

# ─────────────────────────────────────────────────────────────────────────────
# ROSA E MERCATO               (fonte: app/routes/events.py, app/routes/game.py)
# ─────────────────────────────────────────────────────────────────────────────
MAX_ROSTER = 12                  # giocatori massimi in rosa
MARKET_OFFER_COST = 250_000      # costo acquisto offerta settimanale di mercato
SCOUTING_WEEKLY_COST = 1_000_000 # abbonamento settimanale Scouting Avanzato

# Aste agenti liberi
AUCTION_DECAY_PER_WEEK = 0.70    # prezzo *= 0.70 ogni settimana (decadimento -30%/settimana)
AUCTION_MIN_PRICE = 200_000      # prezzo minimo d'asta
AUCTION_BID_WINDOW_DAYS = 7      # finestra d'asta dopo la prima offerta
AUCTION_ENDING_NOTICE_DAYS = 1   # notifica "asta in chiusura" quando mancano ≤ N giorni
AUCTION_LISTING_EXPIRY_DAYS = 90 # scadenza massima del listing: alla scadenza si assegna alla miglior offerta o si svincola
SELLER_PCT_WITHIN_60 = 0.75      # quota al venditore se ceduto entro 60 giorni
SELLER_PCT_AFTER_60 = 0.50       # quota al venditore oltre i 60 giorni
SELL_BASE_PRICE_MULT = 1_000_000 # prezzo base messa in vendita = avg_skill * questo valore

# ─────────────────────────────────────────────────────────────────────────────
# ALLENAMENTO                  (fonte: app/routes/events.py)
# ─────────────────────────────────────────────────────────────────────────────
TRAINING_STANDARD_PROB = 0.20    # gratuito: 20% di successo, +0.1
TRAINING_P50K_COST = 50_000      # 50% di successo, +0.1
TRAINING_P50K_PROB = 0.50
TRAINING_P200K_COST = 200_000    # successo garantito (+0.1; 30% di probabilità di +0.2)
TRAINING_P200K_BIG_DELTA_PROB = 0.30
TRAINING_BULK_COST = 500_000     # bulk Mar/Gio: 500k flat, probabilità tipo P50k (50%) per tutti
TRAINING_FRESHNESS_COST = 0.1    # calo freschezza per sessione

# ─────────────────────────────────────────────────────────────────────────────
# STRUTTURE STADIO             (fonte: app/routes/game.py)
# ─────────────────────────────────────────────────────────────────────────────
# Soglie CUMULATIVE per raggiungere ogni livello di stelle (indice = stelle).
# Il costo del singolo upgrade = FACILITY_PRICES[n+1] - FACILITY_PRICES[n].
FACILITY_PRICES = [0, 1_000_000, 3_000_000, 5_000_000, 10_000_000, 25_000_000]
#   1★ tot. 1M  (upgrade 1M) | 2★ tot. 3M (upgrade 2M) | 3★ tot. 5M (upgrade 2M)
#   4★ tot. 10M (upgrade 5M) | 5★ tot. 25M (upgrade 15M)
FACILITY_MAX_STARS = 5
FACILITY_TYPES = ['training', 'stream', 'locker', 'ground']
# Effetti:
#   training → sessioni P200k gratuite il Sabato (slot = stelle)
#   stream   → +100k per stella a ogni partita in casa
#   locker   → 1 sessione fisioterapia/settimana per stella (riscuoti in Benessere)
#   ground   → -0,1 punti percentuali di prob. infortunio per stella

# ─────────────────────────────────────────────────────────────────────────────
# SPONSOR                      (fonte: app/routes/events.py)
# ─────────────────────────────────────────────────────────────────────────────
MAX_SECONDARY_SPONSORS = 2       # 1 principale + fino a 2 secondari
SECONDARY_SPONSOR_RATE = 0.30    # i secondari pagano il 30% del principale
SPONSOR_DURATION_WEEKS = (4, 10) # durata contrattuale configurabile
DARK_SPONSOR_COOLDOWN_WEEKS = 200          # Sponsor Oscuro: 1 uso ogni 200 settimane di gioco
DARK_SPONSOR_PAYOUT_MULT = 10_000_000      # payout = top7_avg_skill * questo valore (con conseguenze casuali)

# ─────────────────────────────────────────────────────────────────────────────
# PRESTITI / FEDERAZIONE       (fonte: app/routes/events.py)
# ─────────────────────────────────────────────────────────────────────────────
MAX_LOANS = 3
FEDERATION_TARGET = 2_000_000              # budget portato a questa soglia dal prestito d'emergenza
FEDERATION_STREAK_LIMIT = 25               # settimane consecutive in rosso prima dell'intervento federale
                                           # (dona ~50M ma dimezza tutte le abilità)

# ─────────────────────────────────────────────────────────────────────────────
# SOCIAL                       (fonte: app/utils/social.py)
# ─────────────────────────────────────────────────────────────────────────────
SOCIAL_CHANNELS = ['instok', 'sportsocial', 'fantasoccer']
CHANNEL_FRESHNESS_COST = 0.5     # calo freschezza per canale aperto, ogni settimana (Lunedì)
MAX_ACTIVE_SOCIAL_EFFECTS = 3
EFFECT_RELOCK_DAYS = 180         # un effetto spento da >=180 giorni non è riattivabile
CHANNEL_REOPEN_COOLDOWN_DAYS = 90
CARISMA_RANGE = {                # carisma nascosto per tipo (min, max)
    'uomo': (1, 8), 'cyber': (1, 5), 'donna': (4, 12),
}

# ─────────────────────────────────────────────────────────────────────────────
# LEGHE PRIVATE                (fonte: app/utils/league_engine.py)
# ─────────────────────────────────────────────────────────────────────────────
LEAGUE_CREATION_COST = 100_000_000
LEAGUE_LOAN_TOTAL_DUE = 105_000_000
LEAGUE_LOAN_WEEKLY_PAYMENT = 1_050_000
LEAGUE_LOAN_WEEKS = 100
LEAGUE_ENTRY_FEE = 10_000_000
LEAGUE_PERMANENCE_FEE = 5_000_000
LEAGUE_MIN_TEAMS = 4
LEAGUE_MAX_CAPACITY = 24
# Ripartizione del montepremi: erogato PER INTERO una sola volta a fine stagione,
# poi il budget della lega viene azzerato.
LEAGUE_OWNER_SHARE = 0.02        # 2% al proprietario
LEAGUE_EQUAL_SHARE = 0.68        # 68% in parti uguali
LEAGUE_MERIT_SHARE = 0.30        # 30% meritocratico
LEAGUE_POSITION_BONUSES = {1: 100, 2: 50, 3: 20, 4: 10}

# ─────────────────────────────────────────────────────────────────────────────
# CAMPIONATO PUBBLICO          (fonte: app/utils/championship_engine.py)
# ─────────────────────────────────────────────────────────────────────────────
CHAMPIONSHIP_BOT_ROSTER_SIZE = 7 # i bot del campionato schierano una rosa da 7

# ─────────────────────────────────────────────────────────────────────────────
# VALUTA PREMIUM (GOLD)        (fonte: app/utils/gold.py)
# ─────────────────────────────────────────────────────────────────────────────
# Acquisto con denaro reale (predisposto, attivo solo con provider es. Stripe):
GOLD_PACK_5_EUR = (5, 10)        # 5 € → 10 Gold
GOLD_PACK_20_EUR = (20, 50)      # 20 € → 50 Gold
GOLD_SUB_EUR = (5, 8, 16, 6)     # 5 €/mese: 8 Gold per i primi 6 pagamenti, poi 16
# Pass:
PASS_STAGIONALE = (3, 10, 25_000_000)  # 3 € → 10 Gold + 25M€ (1 volta/stagione, set–dic)
PASS_NATALE_GOLD = 2                    # gratuiti ogni 25 dicembre di gioco
PASS_FINANZA = (250_000_000, 5)         # 250M€ di gioco → 5 Gold
# Spese Gold ricorrenti (1 Gold/mese di gioco):
GOLD_SCOUTING_COST = 1                   # → 1 giocatore (media fino a 6.0)
GOLD_ROSTER_SLOT_COST, GOLD_ROSTER_SLOT_MAX = 1, 3    # slot rosa extra
GOLD_SPONSOR_SLOT_COST, GOLD_SPONSOR_SLOT_MAX = 1, 1  # slot sponsor secondario extra
# Spese Gold una tantum:
GOLD_SPONSOR_COST = 10           # Sponsor Gold: 4M/sett. × 5 settimane (10 e bloccato se aiuto federazione attivo)
GOLD_STADIUM_COST = 5            # Sponsor Stadio: 50 settimane, blocca la manutenzione stadio
GOLD_FRESHNESS_COST = 1          # +2 freschezza istantanea a tutti i giocatori
GOLD_ADMIN_GIFT = 10             # regalo del superadmin a tutti gli utenti

# ─────────────────────────────────────────────────────────────────────────────
# ECONOMIA GENERALE
# ─────────────────────────────────────────────────────────────────────────────
STARTING_BUDGET = 50_000_000     # budget iniziale di ogni squadra
POINTS_WIN = 3
POINTS_DRAW = 1
POINTS_LOSS = 0
