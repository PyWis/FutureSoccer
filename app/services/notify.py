"""Messaggi flash sicuri sia in richiesta web sia nello scheduler."""
from flask import flash, has_request_context


def notify(message, category='info'):
    """Flash a message only when inside a request context.

    Event processors run both during web requests (where the manager should
    see the message) and from the background scheduler (where there is no
    session to flash into). This keeps them safe in both contexts.
    """
    if has_request_context():
        flash(message, category)
