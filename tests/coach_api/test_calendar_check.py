"""The weekly check of saved calendars: when it runs, what it reports, and what it leaves alone."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coach_api import calendar_check as K
from coach_api import calendar_import as I
from coach_api.config import settings
from coach_api.main import app

from .conftest import signup
from .test_calendar_import import LINK, fixed_today, ics, meets, take  # noqa: F401  (fixed_today is a fixture)


@pytest.fixture()
def feed(monkeypatch):
    """The calendar site: text (or an error) by address, with what was asked for. It is always check time."""
    site = {"pages": {}, "asked": []}

    def fetch(url):
        site["asked"].append(url)
        page = site["pages"][I.clean_url(url)]
        if isinstance(page, Exception):
            raise page
        return page

    monkeypatch.setattr(I, "fetch", fetch)
    monkeypatch.setattr(K, "today_local", lambda: datetime(2027, 2, 20).date())
    monkeypatch.setattr(K, "is_check_time", lambda: True)
    monkeypatch.setattr(K, "FRESH", timedelta(0))
    site["put"] = lambda text, link=LINK: site["pages"].__setitem__(I.clean_url(link), text)
    return site


def news(c):
    return [(n["kind"], n["name"], n["date"], n["from"]) for n in c.get("/calendar").json()["news"]]


def weekly(c):
    assert c.get("/calendar/weekly").json() == {"ok": True}


def test_runs_once_on_tuesday_at_five_all_year():
    schedules = [c["schedule"] for c in json.loads((Path(__file__).parents[2] / "vercel.json").read_text())["crons"]
                 if c["path"] == "/calendar/weekly"]
    assert schedules == ["0 0 * * 3", "0 1 * * 3"]  # Wednesday 00:00 and 01:00 UTC
    for winter_or_summer in (datetime(2027, 1, 6, tzinfo=timezone.utc), datetime(2027, 7, 7, tzinfo=timezone.utc)):
        for minute in (0, 59):  # the host may start a job at any minute of its hour
            runs = [K.is_check_time(winter_or_summer + timedelta(hours=h, minutes=minute)) for h in (0, 1)]
            assert sorted(runs) == [False, True]
    assert not K.is_check_time(datetime(2027, 1, 7, 1, tzinfo=timezone.utc))


def test_changes_wait_for_the_coach(coach, feed):
    feed["put"](ics(("a", "20270313", "League Meet"), ("b", "20270403", "Old Name"), ("c", "20270410", "Dual"),
                    ("p", "20270301", "First Practice")))
    take(coach, LINK)
    before = meets(coach)
    weekly(coach)
    assert news(coach) == []

    feed["put"](ics(("a", "20270316", "League Meet"), ("b", "20270403", "New Name"), ("c", "20270410", "Dual", "STATUS:CANCELLED"),
                    ("p", "20270302", "First Practice"), ("d", "20270501", "Added Meet")))
    weekly(coach)
    assert news(coach) == [("moved", "League Meet", "2027-03-16", "2027-03-13"), ("renamed", "New Name", "2027-04-03", "Old Name"),
                           ("cancelled", "Dual", "2027-04-10", None), ("new", "Added Meet", "2027-05-01", None)]
    assert meets(coach) == before  # nothing changes until a coach approves
    assert coach.get("/calendar").json()["checked_at"]


def test_reviewed_changes_are_not_raised_again(coach, feed):
    feed["put"](ics(("a", "20270313", "League Meet")))
    take(coach, LINK)
    feed["put"](ics(("a", "20270316", "League Meet"), ("d", "20270501", "Added Meet")))
    weekly(coach)
    assert len(news(coach)) == 2

    # The coach takes the new date but not the new meet.
    rows = coach.post("/calendar/preview", json={"saved": True}).json()["rows"]
    moved = next(r for r in rows if r["meet"])
    coach.post("/calendar/commit", json={"seen": [r["key"] for r in rows], "rows": [
        {"action": "link", "meet_id": moved["meet"]["id"], "name": moved["name"], "date": moved["date"], "uid": moved["uid"]}]})
    assert news(coach) == []
    weekly(coach)
    assert news(coach) == []

    feed["put"](ics(("a", "20270316", "League Meet"), ("d", "20270502", "Added Meet")))
    weekly(coach)
    assert news(coach) == [("new", "Added Meet", "2027-05-02", None)]
    assert coach.post("/calendar/dismiss").status_code == 200
    weekly(coach)
    assert news(coach) == []


def test_one_teams_problem_does_not_stop_the_others(coach, feed):
    feed["put"](ics(("a", "20270313", "League Meet")))
    take(coach, LINK)
    other = TestClient(app)
    signup(other, email="other@example.com", team="Other HS")
    theirs = LINK.replace("id=1", "id=2")
    feed["put"](ics(("x", "20270320", "Their Meet")), theirs)
    take(other, theirs)

    feed["put"](I.CalendarError("Refused."))
    feed["put"](ics(("x", "20270321", "Their Meet")), theirs)
    weekly(coach)
    assert coach.get("/calendar").json()["error"] == "Refused."
    assert news(coach) == [] and news(other) == [("moved", "Their Meet", "2027-03-21", "2027-03-20")]

    feed["put"](ics(("a", "20270313", "League Meet")))
    weekly(coach)
    assert coach.get("/calendar").json()["error"] is None

    # A removed link is not checked, and its notice goes with it.
    other.delete("/calendar")
    feed["asked"].clear()
    weekly(coach)
    assert len(feed["asked"]) == 1 and news(other) == []


def test_it_cannot_be_used_to_hammer_the_calendar_site(coach, feed, monkeypatch):
    feed["put"](ics(("a", "20270313", "League Meet")))
    take(coach, LINK)
    feed["asked"].clear()
    monkeypatch.setattr(K, "is_check_time", lambda: False)
    weekly(coach)
    assert feed["asked"] == []
    monkeypatch.setattr(K, "is_check_time", lambda: True)
    monkeypatch.setattr(K, "FRESH", timedelta(hours=6))
    weekly(TestClient(app))  # the scheduler has no login
    weekly(coach)
    assert len(feed["asked"]) == 1

    secret = "s" * 20
    monkeypatch.setattr("coach_api.routers.calendar.settings", type(settings)(cron_secret=secret))
    assert coach.get("/calendar/weekly").status_code == 401
    assert coach.get("/calendar/weekly", headers={"Authorization": f"Bearer {secret}"}).status_code == 200
