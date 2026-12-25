"""Resetting a forgotten password from an emailed link, and the email sender."""

import io
import json
import re
import time
import urllib.error
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from coach_api import login_limit, mailer, security
from coach_api.config import settings
from coach_api.main import app
from coach_api.routers import auth


HEAD = "head@example.com"
PW = "correct-horse-1"
NEW = "brand-new-horse-2"


@pytest.fixture()
def outbox(monkeypatch):
    """Email set up, with what would go to Resend collected here instead."""
    sent = []

    def urlopen(req, timeout):
        sent.append({"headers": dict(req.header_items()), "url": req.full_url, **json.loads(req.data)})
        return io.BytesIO(b'{"id": "1"}')

    monkeypatch.setattr(mailer, "settings", replace(settings, resend_api_key="re_test", email_from="Gressen <hi@x.test>",
                                                    app_url="https://x.test"))
    monkeypatch.setattr(mailer.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(auth, "FORGOT_SECONDS", 0)
    return sent


def login(c, password, email=HEAD):
    return c.post("/auth/login", json={"email": email, "password": password})


def forgot(c, email=HEAD):
    return c.post("/auth/forgot-password", json={"email": email})


def token_in(email):
    return re.search(r"https://x\.test/reset-password#(\S+)", email["text"]).group(1)


def reset(c, token, password=NEW):
    return c.post("/auth/reset-password", json={"token": token, "password": password})


def test_a_locked_out_head_coach_gets_back_in(coach, outbox):
    phone = TestClient(app)
    for _ in range(6):
        r = login(phone, "forgotten-it-1")
    assert r.status_code == 429
    assert forgot(phone, " Head@Example.com ").json() == {"ok": True}
    [email] = outbox
    assert email["to"] == [HEAD] and email["from"] == "Gressen <hi@x.test>"
    assert email["url"] == mailer.API_URL and email["headers"]["Authorization"] == "Bearer re_test"
    assert token_in(email) in email["html"]
    r = reset(phone, token_in(email))
    assert r.status_code == 200 and r.json()["email"] == HEAD and r.json()["temporary_password"] is False
    assert phone.get("/athletes").status_code == 200    # logged in here
    assert coach.get("/athletes").status_code == 401    # and out everywhere else
    assert login(TestClient(app), PW).status_code == 401
    assert login(TestClient(app), NEW).status_code == 200


def test_a_link_works_once_and_a_newer_password_ends_it(coach, outbox):
    forgot(coach)
    forgot(coach)
    first, second = map(token_in, outbox)
    assert reset(coach, first).status_code == 200
    assert reset(coach, first, "another-horse-3").status_code == 400
    assert reset(coach, second, "another-horse-3").status_code == 400
    assert login(TestClient(app), NEW).status_code == 200


def test_bad_links_are_refused(coach, outbox):
    me = coach.get("/auth/me").json()["coach_id"]
    old = jwt.encode({"sub": str(me), "v": 0, "iss": "coach-reset", "exp": datetime.now(timezone.utc) - timedelta(seconds=1)},
                     settings.secret_key, algorithm="HS256")
    forged = jwt.encode({"sub": str(me), "v": 0, "iss": "coach-reset", "exp": time.time() + 600}, "x" * 40, algorithm="HS256")
    # Login and device tokens are signed with the same key but must not reset a password, nor a reset link log in.
    for t in (old, forged, "nonsense", security.make_token(me), security.make_device_token(me)):
        assert reset(TestClient(app), t).status_code == 400
    link = security.make_reset_token(me, 0)
    assert TestClient(app).get("/athletes", headers={"Authorization": f"Bearer {link}"}).status_code == 401
    assert reset(coach, link, "short").status_code == 422
    assert login(TestClient(app), PW).status_code == 200


def test_the_answer_never_shows_who_has_an_account(coach, outbox, monkeypatch):
    known, unknown = forgot(coach), forgot(coach, "nobody@example.com")
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert [e["to"] for e in outbox] == [[HEAD]]
    monkeypatch.setattr(auth, "FORGOT_SECONDS", 0.3)
    for email in (HEAD, "nobody@example.com"):
        t = time.monotonic()
        forgot(coach, email)
        assert time.monotonic() - t >= 0.3

    def down(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 500, "down", {}, io.BytesIO(b"oops"))
    monkeypatch.setattr(mailer.urllib.request, "urlopen", down)
    assert forgot(coach).json() == {"ok": True}


def test_only_so_many_emails_an_hour(coach, outbox, monkeypatch):
    now = [1_800_000_000]
    monkeypatch.setattr(login_limit.time, "time", lambda: now[0])
    for email in (HEAD, "nobody@example.com"):
        assert [forgot(coach, email).status_code for _ in range(4)] == [200, 200, 200, 429]
    assert len(outbox) == 3
    now[0] += 20 * 60
    assert login(coach, PW).status_code == 200  # clears old password tries, but not this count
    assert "try again in 40 minutes" in forgot(coach).json()["detail"]
    now[0] += 40 * 60
    assert forgot(coach).status_code == 200


def test_a_coach_removed_from_the_team_gets_no_link(coach, outbox):
    cid = coach.post("/auth/coaches", json={"name": "Asst", "email": "asst@example.com", "password": PW}).json()["id"]
    forgot(coach, "asst@example.com")
    coach.delete(f"/auth/coaches/{cid}")
    assert reset(TestClient(app), token_in(outbox[0])).status_code == 400
    forgot(coach, "asst@example.com")
    assert len(outbox) == 1


def test_a_reset_replaces_a_temporary_password(coach, outbox):
    coach.post("/auth/coaches", json={"name": "Asst", "email": "asst@example.com", "password": PW})
    forgot(coach, "asst@example.com")
    asst = TestClient(app)
    assert reset(asst, token_in(outbox[0])).json()["temporary_password"] is False
    assert asst.get("/athletes").status_code == 200


def test_without_email_set_up_the_app_says_so(coach):
    assert coach.get("/auth/signup-info").json()["email_reset"] is False
    assert forgot(coach).status_code == 503
    assert mailer.send(HEAD, mailer.message("Hi", "Hi", [])) is False


def test_email_is_offered_once_set_up(client, outbox):
    assert client.get("/auth/signup-info").json()["email_reset"] is True


def test_names_are_escaped_in_the_html():
    m = mailer.message("S", "H", ["Hi <b>Al</b>,"], ("Go", "https://x.test/?a=1&b=2"))
    assert "<b>Al" not in m.html and "&lt;b&gt;Al" in m.html and "a=1&amp;b=2" in m.html
    assert "Hi <b>Al</b>," in m.text and "https://x.test/?a=1&b=2" in m.text


def test_failures_are_logged_without_the_address(outbox, monkeypatch, caplog):
    def refuse(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 403, "no", {}, io.BytesIO(b'{"name": "validation_error"}'))
    monkeypatch.setattr(mailer.urllib.request, "urlopen", refuse)
    assert mailer.send(HEAD, mailer.message("S", "H", [])) is False
    assert "403 (validation_error)" in caplog.text and HEAD not in caplog.text
