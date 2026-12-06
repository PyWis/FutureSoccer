"""Processo dedicato allo scheduler di gioco (consigliato in produzione).

    SCHEDULER_ENABLED=0 gunicorn -w 4 run:app    # web, senza scheduler
    python worker.py                             # un solo worker di gioco

Il lease su DB (tabella scheduler_locks) garantisce comunque che un solo
processo alla volta esegua il tick, anche se ne vengono avviati più di uno.
"""
import logging
import os

os.environ.setdefault('SCHEDULER_ENABLED', '0')

from app import create_app  # noqa: E402
from app.scheduler import run_forever  # noqa: E402

if __name__ == '__main__':
    logging.basicConfig(level=os.environ.get('LOG_LEVEL', 'INFO'),
                        format='%(asctime)s %(name)s %(levelname)s %(message)s')
    run_forever(create_app())
