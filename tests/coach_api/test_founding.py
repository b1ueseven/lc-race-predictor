"""Founding team sign-up: request a spot, approve, set up from the link, and stop at the limit."""

from dataclasses import replace
from datetime import date

import pytest
from fastapi.testclient import TestClient

from coach_api import founding
from coach_api.main import app

from .conftest import signup

OWNER = "owner@example.com"
SETUP = {"team_name": "North HS", "name": "Coach N", "password": "correct-horse-2"}


@pytest.fixture()
def owner(client, monkeypatch):
    monkeypatch.setattr(founding, "settings", replace(founding.settings, owner_email=OWNER))
    signup(client, OWNER, "Owner HS")
    return client


@pytest.fixture()
def visitor(owner):
    return TestClient(app)


def ask(c, n=1, **kw):
    return c.post("/founding/requests", json={"team_name": f"Team {n}", "name": f"Coach {n}", "email": f"c{n}@example.com"} | kw)


def open_up(owner, **kw):
    r = owner.patch("/founding", json={"open": True} | kw)
    assert r.status_code == 200, r.text
    return r.json()


def approve_next(owner):
    first = owner.get("/founding").json()["waiting"][0]
    return owner.post(f"/founding/requests/{first['id']}/approve")


def test_closed_until_the_owner_opens_it(owner, visitor):
    info = visitor.get("/auth/signup-info").json()
    assert info["founding"] is None
    assert info["planned"] == {"spots": 10, "free_months": 24}  # web/lib/founding.ts, PLANNED_OFFER
    assert ask(visitor).status_code == 403
    view = owner.get("/founding").json()
    assert (view["open"], view["spots"], view["free_months"], view["taken"]) == (False, 10, 24, 0)
    open_up(owner)
    assert visitor.get("/auth/signup-info").json()["founding"] == {"spots": 10, "free_months": 24, "full": False}


def test_opening_retires_the_invite_code(owner, visitor, monkeypatch):
    from coach_api.routers import auth
    monkeypatch.setattr(auth, "settings", replace(auth.settings, signup_code="track-2027"))
    body = {**SETUP, "email": "x@example.com", "invite_code": "track-2027"}
    open_up(owner)
    assert visitor.post("/auth/signup", json=body).status_code == 403
    owner.patch("/founding", json={"open": False})
    r = visitor.post("/auth/signup", json=body)
    assert r.status_code == 200 and r.json()["founding_until"] is None
    assert owner.get("/founding").json()["taken"] == 0


def test_the_owners_team_has_the_mark_without_a_spot(owner, visitor):
    signup(visitor, "other@example.com", "Other HS")
    assert visitor.get("/auth/me").json()["founding"] is False
    me = owner.get("/auth/me").json()
    assert (me["founding"], me["founding_until"]) == (True, None)
    body = {"name": "Helper", "email": "helper@example.com", "password": "correct-horse-3", "role": "assistant"}
    assert owner.post("/auth/coaches", json=body).status_code == 200
    helper = TestClient(app)
    r = helper.post("/auth/login", json={"email": body["email"], "password": body["password"]})
    assert r.status_code == 200 and (r.json()["founding"], r.json()["owner"]) == (True, False)
    view = owner.get("/founding").json()
    assert (view["taken"], view["teams"]) == (0, [])


def test_only_the_owner(owner, visitor):
    assert owner.get("/auth/me").json()["owner"] is True
    assert visitor.get("/founding").status_code == 401
    assert signup(visitor, "other@example.com", "Other HS")["owner"] is False
    assert visitor.get("/founding").status_code == 404
    assert visitor.patch("/founding", json={"open": True}).status_code == 404
    assert visitor.post("/founding/requests/1/approve").status_code == 404
    assert visitor.delete("/founding/requests/1").status_code == 404
    demo = TestClient(app)
    demo.post("/demo/start")
    assert demo.get("/founding").status_code == 404


def test_request_approve_set_up(owner, visitor, monkeypatch):
    from coach_api.routers import founding as router
    monkeypatch.setattr(router, "today_local", lambda: date(2028, 2, 29))
    open_up(owner)
    assert ask(visitor).json() == {"waitlist": False}
    assert ask(visitor, team_name="Changed").json() == {"waitlist": False}  # same email: nothing new
    view = approve_next(owner).json()
    assert view["waiting"] == [] and view["taken"] == 1
    link = view["approved"][0]
    assert link["team_name"] == "Team 1" and link["emailed"] is False
    # A shorter offer later doesn't change what this coach was promised.
    open_up(owner, free_months=6)
    assert visitor.post("/founding/link", json={"token": link["token"]}).json()["free_months"] == 24
    assert visitor.post("/founding/link", json={"token": "nope"}).status_code == 404
    me = visitor.post("/founding/setup", json=SETUP | {"token": link["token"]}).json()
    assert (me["email"], me["team_name"], me["role"], me["founding_until"]) == ("c1@example.com", "North HS", "head", "2030-02-28")
    me = visitor.get("/auth/me").json()
    assert (me["founding"], me["founding_until"]) == (True, "2030-02-28")
    assert TestClient(app).post("/founding/setup", json=SETUP | {"token": link["token"]}).status_code == 404
    view = owner.get("/founding").json()
    assert view["approved"] == [] and view["taken"] == 1
    assert view["teams"][0] | {"team_id": 0} == {"team_id": 0, "name": "North HS", "coach": "Coach N",
                                                "started_on": "2028-02-29", "free_until": "2030-02-28"}


def test_stops_at_the_limit_with_a_waitlist(owner, visitor):
    open_up(owner, spots=2)
    for n in (1, 2):
        ask(visitor, n)
        assert approve_next(owner).status_code == 200
    assert visitor.get("/auth/signup-info").json()["founding"]["full"] is True
    assert ask(visitor, 3).json() == {"waitlist": True}
    assert approve_next(owner).status_code == 409
    # Taking back an unused spot, or adding spots, lets the next one in.
    unused = owner.get("/founding").json()["approved"][0]
    owner.delete(f"/founding/requests/{unused['id']}")
    assert visitor.post("/founding/link", json={"token": unused["token"]}).status_code == 404
    assert approve_next(owner).json()["taken"] == 2
    ask(visitor, 4)
    open_up(owner, spots=3)
    assert approve_next(owner).json()["taken"] == 3


def test_an_email_with_an_account_cant_be_approved(owner, visitor):
    open_up(owner)
    assert ask(visitor, email=OWNER).json() == {"waitlist": False}
    assert owner.get("/founding").json()["waiting"][0]["has_account"] is True
    assert approve_next(owner).status_code == 409


def test_emails(owner, visitor, monkeypatch):
    sent = []
    monkeypatch.setattr(founding.mailer, "ready", lambda: True)
    monkeypatch.setattr(founding.mailer, "app_link", lambda path: "https://gressen.example" + path)
    monkeypatch.setattr(founding.mailer, "send", lambda to, msg: sent.append((to, msg)) or True)
    monkeypatch.setattr(founding, "NOTICES_A_DAY", 3)
    open_up(owner)
    ask(visitor, name="Coach\n\nhttps://bad.example")
    to, msg = sent[0]
    assert (to, msg.subject) == (OWNER, "Team 1 requested a spot")
    assert "Coach https://bad.example (" in msg.text and "https://gressen.example/founding" in msg.text
    spot = approve_next(owner).json()["approved"][0]
    assert spot["emailed"] is True
    to, msg = sent[1]
    assert to == "c1@example.com" and f"https://gressen.example/join#{spot['token']}" in msg.text
    assert "free for 2 years" in msg.text
    for n in range(2, 8):
        ask(visitor, n)
    assert len(sent) == 2 + 2  # three notices to the owner in all, then quiet
    assert len(owner.get("/founding").json()["waiting"]) == 6


def test_length():
    assert [founding.length(m) for m in (1, 12, 18, 24)] == ["1 month", "1 year", "18 months", "2 years"]
    assert founding.add_months(date(2026, 12, 31), 2) == date(2027, 2, 28)
