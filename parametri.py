"""Compatibilità: i parametri di gioco vivono ora in app/parametri.py,
che è la fonte reale importata dal codice (non più solo documentazione)."""
from app.parametri import *  # noqa: F401,F403
