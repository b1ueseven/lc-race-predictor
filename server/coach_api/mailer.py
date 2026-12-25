"""Email Gressen sends to coaches, through Resend (https://resend.com).

Every email goes through `send`, built with `message` so they all look the
same. Nothing is sent until RESEND_API_KEY, EMAIL_FROM and APP_URL are all set
(`ready`), so callers can offer another way until then.

A failure is logged and returned as False, never raised: whether to tell the
person is up to the caller (a password reset doesn't, since that would show
which emails have accounts). The log leaves out the address and the content.
"""

from __future__ import annotations

import http.client
import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass
from html import escape

from .config import settings

log = logging.getLogger("coach_api.mailer")
API_URL = "https://api.resend.com/emails"
TIMEOUT = 8  # seconds


@dataclass(frozen=True)
class Message:
    subject: str
    text: str
    html: str


def ready() -> bool:
    return bool(settings.resend_api_key and settings.email_from and settings.app_url)


def app_link(path: str) -> str:
    """A full link into the app. Uses APP_URL, never the request's own host, which a sender can fake."""
    return settings.app_url + path


def message(subject: str, heading: str, paragraphs: list[str], button: tuple[str, str] | None = None,
            after: list[str] | None = None) -> Message:
    """An email in plain text and HTML. `button` is (label, link); `after` goes below it. Pass plain text."""
    after = after or []
    text = [heading, *paragraphs, *([f"{button[0]}: {button[1]}"] if button else []), *after, "Gressen"]
    p = '<p style="margin:0 0 16px">{}</p>'
    html = [f'<h1 style="font-size:22px;line-height:1.3;margin:0 0 16px">{escape(heading)}</h1>']
    html += [p.format(escape(x)) for x in paragraphs]
    if button:
        html.append(f'<p style="margin:24px 0"><a href="{escape(button[1])}" style="display:inline-block;padding:12px 20px;'
                    f'background:#0f1213;color:#ffffff;font-weight:bold;text-decoration:none">{escape(button[0])}</a></p>')
    html += [p.format(escape(x)) for x in after]
    html.append('<p style="margin:32px 0 0;color:#5b6266;font-size:14px">Gressen</p>')
    body = ('<!doctype html><html lang="en"><body style="margin:0;padding:24px;background:#ffffff;color:#0f1213;'
            'font-family:Arial,Helvetica,sans-serif;font-size:16px;line-height:1.5"><div style="max-width:480px">'
            + "".join(html) + "</div></body></html>")
    return Message(subject, "\n\n".join(text) + "\n", body)


def send(to: str, msg: Message) -> bool:
    """Send one email. True once Resend has accepted it."""
    if not ready():
        log.error("Email not sent: RESEND_API_KEY, EMAIL_FROM and APP_URL must all be set.")
        return False
    body = {"from": settings.email_from, "to": [to], "subject": msg.subject, "text": msg.text, "html": msg.html}
    req = urllib.request.Request(API_URL, data=json.dumps(body).encode(), method="POST", headers={
        "Authorization": f"Bearer {settings.resend_api_key}",
        "Content-Type": "application/json",
        "User-Agent": "coach-api/1.0",  # Resend refuses requests without one
    })
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT):
            return True
    except urllib.error.HTTPError as err:
        try:
            reason = json.loads(err.read(2000)).get("name")  # a short code such as validation_error
        except (ValueError, AttributeError, OSError):
            reason = None
        log.error("Email not sent: Resend answered %s (%s).", err.code, reason)
    except (OSError, http.client.HTTPException, ValueError) as err:
        log.error("Email not sent: %s.", type(err).__name__)
    return False
