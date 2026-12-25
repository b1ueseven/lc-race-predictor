"""Changing and resetting passwords, and the limit on wrong ones."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from coach_api import db as dbmod, login_limit
from coach_api.main import app
from coach_api.models import LoginTry

from .conftest import signup

HEAD = "head@example.com"
PW = "correct-horse-1"
NEW = "brand-new-horse-2"
TEMP = "temporary-pass-1"


def login(c, password, email=HEAD):
    return c.post("/auth/login", json={"email": email, "password": password})


def change(c, old, new):
    return c.put("/auth/password", json={"current_password": old, "new_password": new})


def add_assistant(c, email="asst@example.com", role="assistant"):
    r = c.post("/auth/coaches", json={"name": "Asst", "email": email, "password": TEMP, "role": role})
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture()
def clock(monkeypatch):
    class Clock:
        now = 1_800_000_000

        def time(self):
            return self.now

    clock = Clock()
    monkeypatch.setattr(login_limit, "time", clock)
    return clock


def test_changing_a_password_ends_other_logins_only(coach):
    laptop = TestClient(app)
    assert login(laptop, PW).status_code == 200
    r = change(coach, PW, NEW)
    assert r.status_code == 200 and r.json()["email"] == HEAD
    assert coach.get("/athletes").status_code == 200
    assert laptop.get("/athletes").status_code == 401
    assert login(laptop, PW).status_code == 401
    assert login(laptop, NEW).status_code == 200
    assert laptop.get("/athletes").status_code == 200


def test_password_change_rules(coach, client):
    assert change(coach, "not-my-password", NEW).status_code == 400
    assert change(coach, PW, "short").status_code == 422
    assert change(coach, PW, PW).status_code == 422
    assert login(TestClient(app), PW).status_code == 200  # nothing changed
    assert change(TestClient(app), PW, NEW).status_code == 401


def test_a_temporary_password_has_to_be_replaced_first(coach):
    add_assistant(coach)
    asst = TestClient(app)
    assert login(asst, TEMP, "asst@example.com").json()["temporary_password"] is True
    assert asst.get("/auth/me").json()["temporary_password"] is True
    for path in ("/athletes", "/auth/coaches", "/team/home", "/shares"):
        assert asst.get(path).status_code == 403
    assert change(asst, TEMP, NEW).json()["temporary_password"] is False
    assert asst.get("/athletes").status_code == 200
    assert coach.get("/auth/me").json()["temporary_password"] is False


def test_head_coach_resets_a_forgotten_password(coach):
    cid = add_assistant(coach)
    asst = TestClient(app)
    login(asst, TEMP, "asst@example.com")
    change(asst, TEMP, NEW)
    for _ in range(6):
        r = login(asst, "forgotten-it-1", "asst@example.com")
    assert r.status_code == 429
    assert coach.put(f"/auth/coaches/{cid}/password", json={"password": "second-temp-1"}).status_code == 200
    assert asst.get("/auth/me").status_code == 401
    assert login(asst, NEW, "asst@example.com").status_code == 401
    r = login(asst, "second-temp-1", "asst@example.com")  # the reset also ended the wait
    assert r.status_code == 200 and r.json()["temporary_password"] is True


def test_who_can_reset(coach):
    cid = add_assistant(coach)
    me = coach.get("/auth/me").json()["coach_id"]
    asst = TestClient(app)
    login(asst, TEMP, "asst@example.com")
    change(asst, TEMP, NEW)
    body = {"password": "second-temp-1"}
    assert asst.put(f"/auth/coaches/{me}/password", json=body).status_code == 403
    assert coach.put(f"/auth/coaches/{me}/password", json=body).status_code == 400
    rival = TestClient(app)
    signup(rival, "rival@example.com", "Rival HS")
    assert rival.put(f"/auth/coaches/{cid}/password", json=body).status_code == 404
    assert login(asst, NEW, "asst@example.com").status_code == 200


@pytest.mark.parametrize("email", [HEAD, "nobody@example.com"])
def test_wrong_passwords_are_limited(coach, clock, email):
    other = TestClient(app)
    said = [login(other, "wrong-password", email) for _ in range(5)]
    assert [r.status_code for r in said] == [401] * 5
    assert said[0].json()["detail"] == "Wrong email or password."
    assert "2 tries left" in said[2].json()["detail"] and "last try" in said[4].json()["detail"]
    clock.now += 60
    r = login(other, PW, email)  # even the right one has to wait
    assert r.status_code == 429 and "14 minutes" in r.json()["detail"] and r.headers["retry-after"] == "840"
    clock.now += 840  # tries made while waiting don't make the wait longer
    assert login(other, PW, email).status_code == (200 if email == HEAD else 401)


def test_the_right_password_clears_the_count(coach, clock):
    other = TestClient(app)
    for _ in range(3):
        for _ in range(4):
            assert login(other, "wrong-password").status_code == 401
        assert login(other, PW).status_code == 200


def test_someone_elses_guesses_do_not_lock_the_coach_out(coach, clock):
    coach.post("/auth/logout")
    stranger = TestClient(app)
    for _ in range(6):
        r = login(stranger, "wrong-password")
    assert r.status_code == 429
    assert login(TestClient(app), PW).status_code == 429
    assert login(coach, PW).status_code == 200  # logged in on this browser before
    coach.post("/auth/logout")
    for _ in range(6):
        r = login(coach, "wrong-password")
    assert r.status_code == 429  # still limited, on its own count


def test_a_device_cookie_only_helps_its_own_account_and_is_not_a_login(client, clock):
    signup(client)
    rival = TestClient(app)
    signup(rival, "rival@example.com", "Rival HS")
    device = rival.cookies["coach_device"]
    stranger = TestClient(app)
    for _ in range(5):
        login(stranger, "wrong-password")
    assert login(rival, "wrong-password").status_code == 429
    assert TestClient(app, headers={"Authorization": f"Bearer {device}"}).get("/auth/me").status_code == 401


def test_the_current_password_box_is_limited_too(coach, clock):
    for _ in range(5):
        assert change(coach, "wrong-password", NEW).status_code == 400
    assert change(coach, PW, NEW).status_code == 429


def test_old_counts_are_cleaned_up_and_hold_no_emails(coach, engine, clock):
    Session = sessionmaker(bind=engine)
    login(TestClient(app), "wrong-password", "nobody@example.com")
    with Session() as s:
        assert all("@" not in t.key for t in s.query(LoginTry))
    clock.now += login_limit.EMAIL_WINDOW
    login(coach, PW)
    with Session() as s:
        assert s.query(LoginTry).count() == 0


def test_guesses_sent_at_once_cannot_pass_the_limit(tmp_path, engine):
    eng = engine  # Postgres when the tests run on it; in-memory SQLite can't be shared between threads
    if engine.dialect.name == "sqlite":
        eng = dbmod.make_engine(f"sqlite:///{tmp_path}/t.db")
        dbmod.init_db(eng)
    Session = sessionmaker(bind=eng)

    def guess(_):
        with Session() as s:
            try:
                login_limit.start_try(s, "k")
                return True
            except login_limit.HTTPException:
                return False

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(guess, range(24))) == login_limit.MAX_TRIES
