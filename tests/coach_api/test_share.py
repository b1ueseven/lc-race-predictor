"""Shareable athlete reports and their links."""

from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient

from coach_api.main import app

from .conftest import signup

TODAY = date.today()


def d(days_ago):
    return (TODAY - timedelta(days=days_ago)).isoformat()


def setup_athlete(c):
    a = c.post("/athletes", json={"first_name": "Jordan", "last_name": "Lee", "sex": "F", "grad_year": 2027,
                                  "event_group": "Sprints", "code": "S-0042", "notes": "private note"}).json()
    for days, event, mark, meet in ((400, "400m", 60.5, "Old Meet"), (30, "400m", 58.9, "Spring Invite"),
                                    (20, "200m", 26.4, "Spring Invite"), (10, "400m", 59.3, "League")):
        r = c.post(f"/athletes/{a['id']}/marks", json={"date": d(days), "event": event, "mark": mark, "meet": meet})
        assert r.status_code == 200, r.text
    return a


def test_preview_contents(coach):
    a = setup_athlete(coach)
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(15), "event": "300mH", "mark": 47.1})
    r = coach.get(f"/athletes/{a['id']}/report?projections=true")
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["athlete"]["name"] == "Jordan L."  # the default
    assert rep["team"] == "Test HS"
    prs = {p["event"]: p for p in rep["personal_records"]}
    assert prs["400m"]["mark"] == 58.9 and prs["400m"]["meet"] == "Spring Invite"
    assert prs["200m"]["mark"] == 26.4
    assert rep["season_bests"] and rep["season_bests"][0]["bests"]
    assert {p["event"] for p in rep["projections"]} <= {"200m", "400m"}
    assert rep["unpredicted"] == ["300m Hurdles"]
    assert rep["opportunity"] is None  # off by default
    text = r.text
    assert "S-0042" not in text and "private note" not in text

    rep = coach.get(f"/athletes/{a['id']}/report?name=full&meets=false&opportunity=true").json()
    assert rep["athlete"]["name"] == "Jordan Lee"
    assert all(p["meet"] is None for p in rep["personal_records"])
    assert rep["projections"] is None  # off by default


def test_share_link_lifecycle(coach):
    a = setup_athlete(coach)
    r = coach.post(f"/athletes/{a['id']}/shares", json={"label": "Family", "days": 30, "note": "Great season!",
                                                        "options": {"name": "initial"}})
    assert r.status_code == 200, r.text
    link = r.json()
    assert link["status"] == "on" and len(link["token"]) >= 30

    public = TestClient(app)  # not logged in
    r = public.get(f"/share/{link['token']}")
    assert r.status_code == 200, r.text
    assert r.headers["x-robots-tag"].startswith("noindex")
    rep = r.json()
    assert rep["athlete"]["name"] == "Jordan L." and rep["note"] == "Great season!"
    assert rep["projections"] is None  # a link made without choosing leaves them off
    assert "S-0042" not in r.text and "private note" not in r.text and "Head Coach" not in r.text
    assert coach.get(f"/athletes/{a['id']}/shares").json()[0]["views"] == 1

    # A coach on another team can't see or turn it off.
    other = TestClient(app)
    signup(other, email="other@example.com", team="Rival HS")
    assert other.delete(f"/shares/{link['id']}").status_code == 404
    assert other.get(f"/athletes/{a['id']}/shares").status_code == 404
    assert other.get("/shares").json() == []

    assert coach.delete(f"/shares/{link['id']}").json()["status"] == "off"
    r = public.get(f"/share/{link['token']}")
    assert r.status_code == 404 and "turned off" in r.json()["detail"]


def test_bad_tokens_and_expiry(coach, engine):
    a = setup_athlete(coach)
    public = TestClient(app)
    assert public.get("/share/nope").status_code == 404
    assert public.get("/share/" + "x" * 40).status_code == 404
    assert coach.post(f"/athletes/{a['id']}/shares", json={"days": 9999}).status_code == 422

    link = coach.post(f"/athletes/{a['id']}/shares", json={}).json()
    assert link["options"]["name"] == "initial"
    assert 29 <= (datetime.fromisoformat(link["expires_at"]) - datetime.now(timezone.utc)).days <= 30
    from sqlalchemy.orm import Session
    from coach_api.models import ShareLink, utcnow
    with Session(engine) as s:  # a link made when the full name was the default keeps showing it
        row = s.get(ShareLink, link["id"])
        row.options = {"name": "full", "meets": True, "projections": False, "opportunity": False}
        s.commit()
    assert public.get(f"/share/{link['token']}").json()["athlete"]["name"] == "Jordan Lee"
    with Session(engine) as s:
        row = s.get(ShareLink, link["id"])
        row.expires_at = utcnow() - timedelta(minutes=1)
        s.commit()
    assert public.get(f"/share/{link['token']}").status_code == 404
    assert coach.get("/shares").json()[0]["status"] == "expired"


def test_inactive_athlete_and_turn_off_all(coach):
    a = setup_athlete(coach)
    b = coach.post("/athletes", json={"first_name": "Riley", "last_name": "Fox", "sex": "M"}).json()
    l1 = coach.post(f"/athletes/{a['id']}/shares", json={}).json()
    l2 = coach.post(f"/athletes/{b['id']}/shares", json={}).json()
    public = TestClient(app)
    assert public.get(f"/share/{l2['token']}").status_code == 200  # an athlete with no races still opens

    coach.patch(f"/athletes/{a['id']}", json={"active": False})
    assert public.get(f"/share/{l1['token']}").status_code == 404
    assert coach.post(f"/athletes/{a['id']}/shares", json={}).status_code == 422

    assert coach.post("/shares/turn-off-all").json()["turned_off"] == 2
    assert public.get(f"/share/{l2['token']}").status_code == 404

    # Deleting the athlete deletes their links.
    coach.delete(f"/athletes/{b['id']}")
    assert all(x["athlete_id"] != b["id"] for x in coach.get("/shares").json())
