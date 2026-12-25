"""Agreeing to the Terms of Use and Privacy Policy, switched on and off."""

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from coach_api import db as dbmod
from coach_api import terms
from coach_api.main import app
from coach_api.models import Team, TermsAgreement

from .conftest import signup

PASSWORD = "correct-horse-1"
NEW = {"team_name": "New HS", "name": "New Coach", "email": "new@example.com", "password": PASSWORD}


@pytest.fixture()
def on(monkeypatch, tmp_path):
    """Switch the terms on, with stand-in wording. Call it again for a newer version."""
    def switch(version="2027-02-01", text="Be kind."):
        for doc in terms.DOCS:
            (tmp_path / f"{doc}.md").write_text(f"# {doc}\n\n{text}")
        monkeypatch.setattr(terms, "FOLDER", tmp_path)
        monkeypatch.setattr(terms, "VERSION", version)
        return version
    return switch


def records():
    with dbmod.SessionLocal() as db:
        return db.scalars(select(TermsAgreement).order_by(TermsAgreement.id)).all()


def shares():
    with dbmod.SessionLocal() as db:
        return db.scalar(select(Team.share_for_models))


def test_wording_that_is_switched_on_is_finished():
    if terms.VERSION is not None:
        for doc in terms.DOCS:
            assert not re.search(r"\[[^\]]*\](?!\()", terms.text(doc)), f"{doc}.md still has [brackets]"


def test_nothing_changes_while_off(coach):
    assert terms.VERSION is None
    me = coach.get("/auth/me").json()
    assert me["terms_version"] is None and me["must_agree"] is False
    assert coach.get("/legal/terms").status_code == 404
    assert coach.get("/auth/signup-info").json()["terms_version"] is None
    assert coach.patch("/auth/team", json={"share_for_models": False}).json()["share_for_models"] is False
    assert coach.post("/auth/agree", json={"terms_version": ""}).status_code == 200
    assert records() == [] and shares() is False


def test_a_new_team_has_to_agree(client, on):
    version = on()
    assert client.get("/legal/privacy").json() == {"version": version, "text": "# privacy\n\nBe kind."}
    assert client.get("/legal/other").status_code == 404
    assert client.get("/auth/signup-info").json()["terms_version"] == version
    assert client.post("/auth/signup", json=NEW).status_code == 422
    assert client.post("/auth/signup", json={**NEW, "terms_version": "2026-01-01"}).status_code == 409
    me = client.post("/auth/signup", json={**NEW, "terms_version": version}).json()
    assert me["must_agree"] is False and client.get("/athletes").status_code == 200
    [r] = records()
    assert (r.coach_name, r.role, r.version, r.digest) == ("New Coach", "head", version, terms.digest())
    assert r.agreed_at is not None


def test_a_founding_team_has_to_agree(client, on, monkeypatch):
    from coach_api.models import FoundingRequest
    version = on()
    with dbmod.SessionLocal() as db:
        db.add(FoundingRequest(team_name="F HS", name="F", email="f@example.com", token="t" * 24, free_months=24))
        db.commit()
    body = {"token": "t" * 24, "team_name": "F HS", "name": "F", "password": PASSWORD}
    assert client.post("/founding/setup", json=body).status_code == 422
    assert client.post("/founding/setup", json={**body, "terms_version": version}).status_code == 200  # the link still works
    assert len(records()) == 1


def test_coaches_already_here_agree_once_per_version(coach, on):
    coach.patch("/auth/team", json={"share_for_models": False})
    coach.post("/auth/coaches", json={"name": "Asst", "email": "a@example.com", "password": "temporary-1", "role": "assistant"})
    version = on()
    assert coach.get("/auth/me").json()["must_agree"] is True
    assert coach.get("/athletes").status_code == 403 and coach.get("/auth/coaches").status_code == 403

    a = TestClient(app)
    a.post("/auth/login", json={"email": "a@example.com", "password": "temporary-1"})
    assert a.post("/auth/agree", json={"terms_version": version}).status_code == 403  # their own password first
    a.put("/auth/password", json={"current_password": "temporary-1", "new_password": "my-own-pass-1"})
    assert a.post("/auth/agree", json={"terms_version": version}).json()["must_agree"] is False
    assert a.get("/athletes").status_code == 200
    assert shares() is False  # only the head coach agrees for the team

    assert coach.post("/auth/agree", json={"terms_version": "old"}).status_code == 409
    for _ in range(2):
        me = coach.post("/auth/agree", json={"terms_version": version}).json()
    assert me["must_agree"] is False and me["share_for_models"] is True and shares() is True
    assert coach.patch("/auth/team", json={"share_for_models": False}).status_code == 409
    assert coach.patch("/auth/team", json={"name": "Renamed HS"}).status_code == 200
    assert [r.role for r in records()] == ["assistant", "head"]

    newer = on("2027-08-01", "Be kinder.")
    assert coach.get("/athletes").status_code == 403
    coach.post("/auth/agree", json={"terms_version": newer})
    assert coach.get("/athletes").status_code == 200
    first, last = records()[1], records()[-1]
    assert last.version == newer and last.digest != first.digest

    # The team keeps the record of a coach who is removed.
    coach.delete(f"/auth/coaches/{next(c['id'] for c in coach.get('/auth/coaches').json() if c['name'] == 'Asst')}")
    assert [(r.coach_name, r.coach_id) for r in records()][0] == ("Asst", None)


def test_a_head_coach_who_wont_agree_can_still_leave(coach, on):
    on()
    assert coach.get("/team/export").status_code == 200
    assert coach.post("/team/delete", json={"team_name": "Test HS", "password": PASSWORD}).status_code == 200


def test_the_demo_team_needs_no_agreement(client, on):
    on()
    client.post("/demo/start")
    assert client.get("/auth/me").json()["must_agree"] is False
    assert client.get("/athletes").status_code == 200
