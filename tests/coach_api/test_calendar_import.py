"""Import meets from a calendar link, an .ics file or a pasted schedule."""

import io
import urllib.error
import urllib.request
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from coach_api import calendar_import as I
from coach_api import coach_inputs as C
from coach_api.main import app
from coach_api.routers import calendar as R

from .conftest import signup
from .test_meets import meet, runner

TODAY = date(2027, 2, 20)
LINK = "webcal://www.athletic.net/calendar/team.ics?id=1"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(C, "today_local", lambda: TODAY)
    monkeypatch.setattr(R, "today_local", lambda: TODAY)


def ics(*events):
    out = ["BEGIN:VCALENDAR", "VERSION:2.0"]
    for uid, start, name, *more in events:
        out += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTART;VALUE=DATE:{start}", f"SUMMARY:{name}", *more, "END:VEVENT"]
    return "\r\n".join(out + ["END:VCALENDAR", ""])


def preview(c, text):
    r = c.post("/calendar/preview", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()


def take(c, text, **choice):
    """Import with the suggested choices, or those given by meet name."""
    p = preview(c, text)
    rows = []
    for r in p["rows"]:
        action = choice.get(r["name"], r["suggested"])
        if action != "skip":
            rows.append({**{k: r[k] for k in ("name", "date", "end_date", "location", "uid", "venue", "championship")},
                         "action": action, "meet_id": r["meet"]["id"] if action == "link" else None})
    r = c.post("/calendar/commit", json={"rows": rows, "url": p["url"]})
    assert r.status_code == 200, r.text
    return r.json()


def meets(c):
    return sorted((m["date"], m["name"]) for m in c.get("/meets").json()["meets"])


# ---------- Reading ----------

def test_ics_details():
    text = ics(("a", "20270313", "Mead\\, Ferris @ LC and a long na\r\n me", "LOCATION:Hart Field\\, Spokane"),
               ("b", "20270527", "State Championships", "DTEND;VALUE=DATE:20270530"),
               ("c", "20270320", "One Day", "DTEND;VALUE=DATE:20270321", "STATUS:CANCELLED"))
    a, b, c = I.parse_ics(text)
    assert (a.name, a.location, a.end_date) == ("Mead, Ferris @ LC and a long name", "Hart Field, Spokane", None)
    assert (b.date, b.end_date) == (date(2027, 5, 27), date(2027, 5, 29))
    assert c.end_date is None and c.cancelled


def test_ics_times_and_nested_parts():
    text = ("BEGIN:VCALENDAR\nBEGIN:VTIMEZONE\nBEGIN:DAYLIGHT\nDTSTART:20070311T020000\nEND:DAYLIGHT\nEND:VTIMEZONE\n"
            "BEGIN:VEVENT\nBEGIN:VALARM\nSUMMARY:Alarm\nEND:VALARM\nSUMMARY:Evening Meet\nDTSTART:20270314T010000Z\nEND:VEVENT\n"
            'BEGIN:VEVENT\nSUMMARY:Local\nDTSTART;TZID="GMT-08:00":20270314T230000\nEND:VEVENT\n'
            "BEGIN:VEVENT\nSUMMARY:No date\nEND:VEVENT\nEND:VCALENDAR")
    assert [(r.name, r.date) for r in I.parse_ics(text)] == [
        ("Evening Meet", date(2027, 3, 13)), ("Local", date(2027, 3, 14))]


def test_athletic_net_calendar_shapes(coach):
    """Shapes from a real Athletic.net team calendar, with made-up meets."""
    def event(uid, stamp, start, name, *more):
        return "\r\n".join(["BEGIN:VEVENT", f"UID:{uid}@www.athletic.net", f"DTSTAMP:{stamp}T000000Z", start,
                             *more, "SUMMARY:", f" {name}", "END:VEVENT"])
    day = "DTSTART;VALUE=DATE:"
    text = "\r\n".join([
        "BEGIN:VCALENDAR", "PRODID:-//Athletic.net//Track and Field Team Calendar v1.1//EN",
        event(1, "20270301", "DTSTART:20270302T020000Z", "Track Clean Up Day"),
        event(2, "20270405", day + "20270405", "50% Roster Rule"),
        event(3, "20270402", "DTSTART:20260403T143000", "Big Relays", "DTEND:20260404T213500", "LOCATION:Example Field, Eugene, 97403"),
        event(4, "20270417", "DTSTART:20270417T090000", "2027 Example Invitational", "DTEND:20270417T172000"),
        event(5, "20270520", day + "20270520", "District Champs @ Example"),
        event(6, "20270521", day + "20270521", "District Champs @ Example"),
        event(7, "20270527", "DTSTART:20270527T103000", "State Championships Meet (HS)", "DTEND:20270529T143000"),
        "END:VCALENDAR"])
    rows = {(r["name"], r["date"]): r for r in preview(coach, text)["rows"]}
    assert {k: r["suggested"] for k, r in rows.items()} == {
        ("Track Clean Up Day", "2027-03-01"): "skip", ("50% Roster Rule", "2027-04-05"): "skip",
        ("Big Relays", "2027-04-02"): "add", ("2027 Example Invitational", "2027-04-17"): "add",
        ("District Champs @ Example", "2027-05-20"): "add", ("District Champs @ Example", "2027-05-21"): "add",
        ("State Championships Meet (HS)", "2027-05-27"): "add"}
    relays = rows[("Big Relays", "2027-04-02")]
    assert "2026 meet" in relays["note"] and relays["end_date"] == "2027-04-03" and relays["location"] == "Example Field, Eugene"
    assert rows[("State Championships Meet (HS)", "2027-05-27")]["end_date"] == "2027-05-29"

    meet(coach, name="Example Invitational", date="2027-04-17")
    meet(coach, name="Something Else", date="2027-05-20")
    again = {(r["name"], r["date"]): r for r in preview(coach, text)["rows"]}
    assert again[("2027 Example Invitational", "2027-04-17")]["sure"] is True
    assert again[("District Champs @ Example", "2027-05-20")]["note"] == "You already have Something Else that day"
    assert take(coach, text)["added"] == 4
    assert take(coach, text)["added"] == 0


@pytest.mark.parametrize("text, expected", [
    ("Mar 14\tLeague Meet\tMead HS\nSat, Apr 3, 2027\tInvite", [("League Meet", "2027-03-14", "Mead HS"), ("Invite", "2027-04-03", None)]),
    ("3/14/2027 3:30 PM League Meet\n4/3 Pasco Invite", [("League Meet", "2027-03-14", None), ("Pasco Invite", "2027-04-03", None)]),
    ("League Meet   Mar 14\nInvite   Apr 3", [("League Meet", "2027-03-14", None), ("Invite", "2027-04-03", None)]),
    ("Mar 14\nLeague Meet\nMead HS\nApr 3\nInvite\nPasco", [("League Meet", "2027-03-14", "Mead HS"), ("Invite", "2027-04-03", "Pasco")]),
    ("League Meet\nMar 14, 2027\nInvite\nApr 3, 2027", [("League Meet", "2027-03-14", None), ("Invite", "2027-04-03", None)]),
    ("MAR\n14\nLeague Meet\nAPR\n3\nInvite", [("League Meet", "2027-03-14", None), ("Invite", "2027-04-03", None)]),
    ("2026 Outdoor Season\nMar 14\tLeague Meet", [("League Meet", "2026-03-14", None)]),
    ("Oct 3\tFall Invite", [("Fall Invite", "2026-10-03", None)]),
    ("4x100 relay 42.10\nno dates here", []),
    ("Feb 30\tNever", []),
])
def test_schedule_layouts(text, expected):
    got = [(r.name, r.date.isoformat(), r.location) for r in I.parse_schedule(text, TODAY)]
    assert got == expected


def test_schedule_ranges_and_summer_years():
    (r,) = I.parse_schedule("May 27-29\tState Meet", TODAY)
    assert (r.date, r.end_date) == (date(2027, 5, 27), date(2027, 5, 29))
    (r,) = I.parse_schedule("Apr 30 - May 1\tInvite", TODAY)
    assert r.end_date == date(2027, 5, 1)
    (r,) = I.parse_schedule("Sep 11\tFall Meet", date(2027, 7, 1))
    assert r.date == date(2027, 9, 11)


# ---------- The link ----------

@pytest.mark.parametrize("url", [
    "https://example.com/a.ics", "https://athletic.net.example.com/a.ics", "https://notathletic.net/a.ics",
    "http://169.254.169.254/latest", "https://localhost/a.ics", "https://user:pw@athletic.net/a.ics",
    "https://athletic.net:8443/a.ics", "file:///etc/passwd", "https://www.athletic.net/team/123/track-and-field-outdoor"])
def test_link_only_from_known_calendars(url):
    with pytest.raises(I.CalendarError):
        I.clean_url(url)


def test_redirect_must_stay_on_known_calendars():
    req = urllib.request.Request("https://www.athletic.net/a.ics")
    with pytest.raises(I.CalendarError):
        I._SafeRedirect().redirect_request(req, io.BytesIO(), 302, "Found", {}, "http://169.254.169.254/")


def test_fetch_says_what_to_do_instead(monkeypatch):
    class Opener:
        answer = None

        def open(self, request, timeout):
            if isinstance(self.answer, Exception):
                raise self.answer
            return io.BytesIO(self.answer)

    monkeypatch.setattr(urllib.request, "build_opener", lambda *_: Opener())
    for answer in (b"<html>Log in</html>", TimeoutError(), urllib.error.HTTPError(LINK, 403, "Forbidden", {}, None)):
        Opener.answer = answer
        with pytest.raises(I.CalendarError, match="Download calendar"):
            I.fetch(LINK)
    Opener.answer = ics(("a", "20270313", "League Meet")).encode()
    assert len(I.parse_ics(I.fetch(LINK))) == 1


def test_link_is_saved_checked_again_and_removed(coach, monkeypatch):
    feed = {"text": ics(("a", "20270313", "League Meet"))}
    asked = []
    monkeypatch.setattr(I, "fetch", lambda url: asked.append(url) or feed["text"])
    assert take(coach, LINK)["added"] == 1
    assert asked == ["https://www.athletic.net/calendar/team.ics?id=1"]
    assert coach.get("/calendar").json()["url"] == asked[0]

    feed["text"] = ics(("a", "20270315", "League Meet"), ("b", "20270403", "Invite"))
    rows = coach.post("/calendar/preview", json={"saved": True}).json()["rows"]
    assert [(r["name"], r["suggested"], r["changes"]) for r in rows] == [
        ("League Meet", "link", {"date": "2027-03-15"}), ("Invite", "add", {})]

    other = TestClient(app)
    signup(other, email="other@example.com", team="Other HS")
    assert other.get("/calendar").json()["url"] is None
    assert coach.delete("/calendar").status_code == 200
    assert coach.post("/calendar/preview", json={"saved": True}).status_code == 404
    assert len(meets(coach)) == 1


# ---------- Importing ----------

def test_importing_again_changes_nothing(coach):
    text = ics(("a", "20270313", "League Meet"), ("b", "20270520", "District Championships", "LOCATION:Mead HS"))
    assert take(coach, text)["added"] == 2
    before = coach.get("/meets").json()
    assert before["meets"][0]["championship"] is True and before["meets"][0]["notes"] == "Mead HS"
    assert take(coach, text) | {"url": None} == {"added": 0, "updated": 0, "url": None, "imported_at": None}
    assert take(coach, "3/13/2027\tLeague Meet\n5/20/2027\tDistrict Championships")["added"] == 0
    assert coach.get("/meets").json() == before
    # The same rows sent twice (a double press) add nothing either.
    row = {"action": "add", "name": "New", "date": "2027-04-01"}
    assert [coach.post("/calendar/commit", json={"rows": [row]}).json()["added"] for _ in range(2)] == [1, 0]


def test_moved_meet_keeps_entries_relays_and_predictions(coach):
    text = ics(("a", "20270313", "League Meet"))
    take(coach, text)
    m = coach.get("/meets").json()["meets"][0]
    a = runner(coach, "Ann", sex="Girls")
    assert coach.post(f"/meets/{m['id']}/entries", json={"event": "400m", "athlete_ids": [a["id"]]}).status_code == 200
    assert coach.post(f"/meets/{m['id']}/relays", json={"relay": "4x400", "sex": "Girls"}).status_code == 200
    r = coach.post(f"/athletes/{a['id']}/picks", json={"event": "400m", "race_date": "2027-03-13", "mark": 60.1})
    assert r.status_code == 200, r.text

    assert take(coach, ics(("a", "20270316", "League Meet #1")))["updated"] == 1
    plan = coach.get(f"/meets/{m['id']}").json()
    assert (plan["date"], plan["name"]) == ("2027-03-16", "League Meet #1")
    assert plan["entries"][0]["pick"]["mark"] == 60.1
    assert len(plan["relay_teams"]) == 1
    assert len(meets(coach)) == 1


def test_coach_edits_stay(coach):
    text = ics(("a", "20270313", "GSL Meet 1"))
    take(coach, text)
    m = coach.get("/meets").json()["meets"][0]
    coach.put(f"/meets/{m['id']}", json={"name": "Home Opener", "date": "2027-03-14", "venue": "outdoor", "notes": "Bus 2pm"})
    assert take(coach, text)["updated"] == 0
    assert meets(coach) == [("2027-03-14", "Home Opener")]
    assert take(coach, ics(("a", "20270320", "GSL Meet 1")))["updated"] == 1
    got = coach.get("/meets").json()["meets"]
    assert [(g["date"], g["name"], g["notes"]) for g in got] == [("2027-03-20", "Home Opener", "Bus 2pm")]


def test_likely_matches_are_the_coachs_choice(coach):
    meet(coach, name="League Meet", date="2027-03-13")
    meet(coach, name="Mead Dual", date="2027-04-01")
    text = "3/13/2027\tLeague Meet @ Mead\n4/8/2027\tMead Dual"
    rows = preview(coach, text)["rows"]
    assert [(r["suggested"], r["sure"], r["changes"]) for r in rows] == [
        ("link", False, {}), ("link", False, {"date": "2027-04-08"})]
    take(coach, text, **{"Mead Dual": "add"})
    assert meets(coach) == [("2027-03-13", "League Meet"), ("2027-04-01", "Mead Dual"), ("2027-04-08", "Mead Dual")]


def test_different_meets_stay_apart(coach):
    meet(coach, name="GSL Meet 1", date="2027-03-13")
    meet(coach, name="Mead Dual", date="2027-04-01")
    text = "3/13/2027\tGSL Meet 2\n3/13/2027\tJV GSL Meet 1\n4/1/2027\tMead Dual\n4/8/2027\tMead Dual"
    assert [r["suggested"] for r in preview(coach, text)["rows"]] == ["add", "add", "link", "add"]


def test_results_hold_the_date(coach, monkeypatch):
    take(coach, ics(("a", "20270313", "League Meet")))
    m = coach.get("/meets").json()["meets"][0]
    a = runner(coach, "Ann", sex="Girls")
    coach.post(f"/meets/{m['id']}/entries", json={"event": "400m", "athlete_ids": [a["id"]]})
    later = TODAY + timedelta(days=30)
    monkeypatch.setattr(C, "today_local", lambda: later)
    monkeypatch.setattr(R, "today_local", lambda: later)
    from coach_api.db import get_db
    from coach_api.models import Mark
    from coach_api.seasons import season_for
    db = next(app.dependency_overrides[get_db]())
    team = db.get(I.Meet, m["id"]).team_id
    db.add(Mark(athlete_id=a["id"], date=date(2027, 3, 13), event="400m", mark=60.0, kind="race", venue="outdoor",
                source="manual", season_id=season_for(db, team, date(2027, 3, 13), "outdoor").id))
    db.commit()
    moved = ics(("a", "20270327", "League Meet"))
    assert "results are logged" in preview(coach, moved)["rows"][0]["note"]
    assert take(coach, moved)["updated"] == 0
    assert meets(coach) == [("2027-03-13", "League Meet")]


def test_what_is_left_out(coach):
    p = preview(coach, ics(("a", "20260912", "Fall Invite"), ("b", "20270210", "Indoor Meet"), ("c", "20270301", "First Practice"),
                           ("d", "20270320", "Off", "STATUS:CANCELLED"), ("e", "20250320", "Old"),
                           ("f", "20270227", "Winter Open"), ("g", "20270313", "Washington State Open"),
                           ("h", "20270313", "Washington State Open")))
    assert p["older"] == 1
    assert [(r["name"], r["suggested"], r["venue"]) for r in p["rows"]] == [
        ("Fall Invite", "skip", "outdoor"), ("Indoor Meet", "skip", "indoor"), ("Winter Open", "add", "indoor"),
        ("First Practice", "skip", "outdoor"), ("Washington State Open", "add", "outdoor"), ("Off", "skip", "outdoor")]
    assert not any(r["championship"] for r in p["rows"])


def test_bad_input_and_other_teams(coach):
    assert coach.post("/calendar/preview", json={"text": "hello"}).status_code == 422
    assert coach.post("/calendar/preview", json={"text": "https://example.com/x.ics"}).status_code == 422
    m = meet(coach, name="Ours", date="2027-03-13")
    other = TestClient(app)
    signup(other, email="other@example.com", team="Other HS")
    r = other.post("/calendar/commit", json={"rows": [
        {"action": "add", "name": "Theirs", "date": "2027-03-13"},
        {"action": "link", "name": "Ours", "date": "2027-03-20", "meet_id": m["id"]}]})
    assert r.status_code == 404
    assert other.get("/meets").json()["meets"] == []
    assert meets(coach) == [("2027-03-13", "Ours")]


def test_imported_meet_can_be_deleted(coach):
    take(coach, ics(("a", "20270313", "League Meet")))
    m = coach.get("/meets").json()["meets"][0]
    assert coach.delete(f"/meets/{m['id']}").status_code == 200
    assert meets(coach) == []
