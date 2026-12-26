"""Team home page: improving / flat / declining / closest to a PR / standards, and banner and logo images."""

import struct
import zlib
from datetime import date, timedelta

import pytest

from coach_api.routers import team as team_router
from coach_api.team_home import pr_chance

from .conftest import signup
from .test_api import add_athlete

TODAY = date(2026, 5, 20)  # inside the 2026 outdoor season


@pytest.fixture()
def home_coach(coach, monkeypatch):
    monkeypatch.setattr(team_router.C, "today_local", lambda: TODAY)
    return coach


def race(c, aid, day, event, mark, venue="outdoor"):
    r = c.post(f"/athletes/{aid}/marks", json={"date": day, "event": event, "mark": mark, "venue": venue})
    assert r.status_code == 200, r.text


def png(w=2, h=2) -> bytes:
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * w for _ in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def test_improving_flat_and_recent_prs(home_coach):
    c = home_coach
    up = add_athlete(c, first_name="Ava", sex="F")["id"]
    race(c, up, "2025-05-10", "400m", 62.0)          # last season
    race(c, up, "2026-04-01", "400m", 62.4)
    race(c, up, "2026-04-20", "400m", 61.5)
    race(c, up, "2026-05-10", "400m", 60.8)           # new SB, 1.9% under pre-season best

    stuck = add_athlete(c, first_name="Ben")["id"]
    race(c, stuck, "2026-03-20", "800m", 125.0)       # SB, then three a little slower
    race(c, stuck, "2026-04-05", "800m", 125.4)
    race(c, stuck, "2026-04-19", "800m", 125.8)
    race(c, stuck, "2026-05-03", "800m", 126.4)

    h = c.get("/team/home").json()
    assert h["season"]["label"] == "2026 Outdoor Track"
    assert h["season_note"] is None
    assert [r["name"] for r in h["improving"]] == ["Ava Runner"]
    imp = h["improving"][0]
    assert imp["event"] == "400m" and imp["baseline_label"] == "Pre-Season Best" and imp["baseline"] == 62.0
    assert (imp["pct"], imp["trend_pct"]) == (-1.9, -2.6)  # against last season, and against her first race this season
    assert imp["times"] == [62.4, 61.5, 60.8]  # the small line: every race this season, oldest first
    assert [r["name"] for r in h["flat"]] == ["Ben Runner"]
    assert h["flat"][0]["pct"] == 0 and h["flat"][0]["baseline_label"] == "First Race"
    assert h["stats"]["athletes"] == 2 and h["stats"]["races"] == 7 and h["stats"]["racing"] == 2
    # Ava's 61.5 and 60.8 both beat her earlier best
    assert [(r["name"], r["mark"]) for r in h["recent_prs"]] == [("Ava Runner", 60.8), ("Ava Runner", 61.5)]
    for row in h["closest_pr"]:
        assert row["pct"] < 0 and row["chance"] in ("likely", "possible")


def athlete(c, first, before, *season, last="2026-05-17"):
    """An athlete with a pre-season best and weekly 400s this season, the latest on `last`."""
    aid = add_athlete(c, first_name=first)["id"]
    if before:
        race(c, aid, "2025-05-10", "400m", before)
    for i, t in enumerate(season):
        race(c, aid, (date.fromisoformat(last) - timedelta(weeks=len(season) - 1 - i)).isoformat(), "400m", t)
    return aid


def test_trend_is_lately_and_standing_is_separate(home_coach):
    c = home_coach
    athlete(c, "Catching", 55.0, 57.0, 56.5, 56.2, 55.8)   # behind last year, and getting faster
    athlete(c, "Slipping", 55.0, 54.0, 54.6, 54.5, 54.9)   # ahead of last year, and slower since the opener
    athlete(c, "Badday", 55.0, 55.0, 54.4, 54.0, 57.5)     # one bad race doesn't make a trend
    athlete(c, "Back", 55.0, 54.0, 55.5, 55.0, 54.6)       # slower than the opener, but coming back
    athlete(c, "Edge", None, 60.0, 59.73, 60.2)            # -0.45%: shows as -0.5%, so it counts
    athlete(c, "Level", None, 60.0, 59.76, 60.2)           # -0.4%
    athlete(c, "Two", 55.0, 54.0, 53.0)                    # two races: the second against the first
    athlete(c, "Slower", 55.0, 54.0, 55.0)                 # the same, and one race can't be "coming back"
    athlete(c, "One", 55.0, 54.0)                          # one race: too early to call
    h = c.get("/team/home").json()
    by = {k: [(r["name"].split()[0], r["trend_pct"], r["pct"]) for r in h[k]] for k in ("improving", "flat", "declining")}
    assert by == {"improving": [("Catching", -2.1, 1.4), ("Two", -1.9, -3.6), ("Badday", -1.8, -1.8), ("Edge", -0.5, -0.5)],
                  "flat": [("Back", 1.1, -1.8), ("Level", -0.4, -0.4)], "declining": [("Slower", 1.9, -1.8), ("Slipping", 0.9, -1.8)]}
    assert h["stats"]["declining"] == 2
    # Only the one who is slower and coming back is marked; "Level" is flat because nothing changed.
    assert [r["name"].split()[0] for k in ("improving", "flat", "declining") for r in h[k] if r["coming_back"]] == ["Back"]
    assert {r["name"].split()[0] for k in ("improving", "flat", "declining") for r in h[k] if r["early"]} == {"Two", "Slower"}


def test_this_week(home_coach):
    c = home_coach
    athlete(c, "Turned", None, 54.0, 54.2, 54.9, 54.6, 54.7)      # flat before this week's race
    athlete(c, "Already", None, 54.0, 55.0, 54.6, 54.9, 54.7)     # declining before it too
    athlete(c, "Prwoman", 55.0, 54.5)
    athlete(c, "Older", 55.0, 54.5, last="2026-05-13")            # a PR the day before the week starts
    athlete(c, "Gone", None, 54.0, 54.0, last="2026-04-28")       # 22 days ago
    athlete(c, "Recent", None, 54.0, 54.0, last="2026-04-29")     # 21 days ago
    athlete(c, "Never", 55.0)                                     # hasn't raced this season at all
    h = c.get("/team/home").json()
    w = h["this_week"]
    first = lambda rows: [r["name"].split()[0] for r in rows]  # noqa: E731
    assert (w["start"], w["end"], w["current"]) == ("2026-05-14", "2026-05-20", True)
    assert first(w["declining"]) == ["Turned"] and set(first(h["declining"])) == {"Turned", "Already"}
    assert first(w["new_prs"]) == ["Prwoman"] and set(first(h["recent_prs"])) == {"Prwoman", "Older"}
    assert first(w["idle"]) == ["Gone"] and w["idle"][0]["days"] == 22
    assert w["unknown_dates"] == 0


def test_this_week_leaves_out_estimated_dates(home_coach):
    c = home_coach
    for first in ("Paste", "Typed"):
        aid = athlete(c, first, 55.0)
        r = c.post(f"/athletes/{aid}/marks", json={
            "date": "2026-05-17", "event": "400m", "mark": 54.0, "venue": "outdoor",
            "notes": "Date estimated: pasted from an Athletic.net season page" if first == "Paste" else None})
        assert r.status_code == 200, r.text
    h = c.get("/team/home").json()
    assert [r["name"] for r in h["this_week"]["new_prs"]] == ["Typed Runner"]
    assert h["this_week"]["unknown_dates"] == 1 and len(h["recent_prs"]) == 2


def test_week_off_shows_the_last_week_of_racing_then_nothing(home_coach, monkeypatch):
    c = home_coach
    athlete(c, "Ava", 55.0, 54.5, last="2026-05-02")
    w = c.get("/team/home").json()["this_week"]
    assert (w["start"], w["end"], w["current"]) == ("2026-04-26", "2026-05-02", False)
    assert len(w["new_prs"]) == 1 and w["idle"] == []  # a bye week doesn't make everyone idle
    monkeypatch.setattr(team_router.C, "today_local", lambda: date(2026, 6, 10))
    h = c.get("/team/home").json()
    assert h["this_week"] is None and h["last_race"] == "2026-05-02"


def test_pr_label_needs_more_than_the_usual_miss():
    # Predicted 23.10 with a range up to 23.70: the usual miss is 0.30.
    assert pr_chance(23.10, 23.70, 23.12) is None         # 0.02 under the PR is a coin flip
    assert pr_chance(23.10, 23.70, 23.30) == "possible"
    assert pr_chance(23.10, 23.70, 23.45) == "likely"
    assert pr_chance(23.10, 23.70, 23.05) is None         # predicted slower


def test_falls_back_to_latest_season_with_races(coach, monkeypatch):
    monkeypatch.setattr(team_router.C, "today_local", lambda: date(2026, 12, 18))
    aid = add_athlete(coach)["id"]
    race(coach, aid, "2026-04-01", "400m", 55.0)
    h = coach.get("/team/home").json()
    assert h["season"]["label"] == "2026 Outdoor Track"
    assert "latest season with races" in h["season_note"]


def test_standards(home_coach):
    c = home_coach
    a = add_athlete(c, first_name="Cal")["id"]
    race(c, a, "2026-04-01", "400m", 51.8)
    b = add_athlete(c, first_name="Dee")["id"]
    race(c, b, "2026-04-01", "400m", 53.0)
    g = add_athlete(c, first_name="Eve", sex="F")["id"]
    race(c, g, "2026-04-01", "400m", 52.0)
    r = c.post("/team/standards", json={"name": "District Qualifier", "event": "400m", "sex": "M", "mark": 52.0})
    assert r.status_code == 200, r.text
    assert c.post("/team/standards", json={"name": "X", "event": "nope", "mark": 50}).status_code == 422
    std = c.get("/team/home").json()["standards"][0]
    assert std["event_name"] == "400m"
    assert [m["name"] for m in std["met"]] == ["Cal Runner"]
    assert [m["name"] for m in std["close"]] == ["Dee Runner"]   # girls not compared to a boys standard
    assert c.delete(f"/team/standards/{std['id']}").status_code == 200
    assert c.get("/team/standards").json() == []


def test_banner_and_logo_upload(home_coach, client):
    c = home_coach
    h = c.get("/team/home").json()["team"]
    assert h["has_banner"] is False and h["name"] == "Test HS"
    assert c.get("/team/images/banner").status_code == 404

    img = png()
    r = c.put("/team/images/banner", content=img, headers={"Content-Type": "image/png"})
    assert r.status_code == 200, r.text
    assert r.json()["has_banner"] is True
    got = c.get("/team/images/banner")
    assert got.status_code == 200 and got.content == img and got.headers["content-type"] == "image/png"
    assert "private" in got.headers["cache-control"]

    # Type comes from the bytes: an SVG or HTML file is refused whatever it claims to be.
    bad = c.put("/team/images/logo", content=b"<svg onload=alert(1)>", headers={"Content-Type": "image/png"})
    assert bad.status_code == 415
    too_big = c.put("/team/images/logo", content=img + b"\0" * team_router.MAX_IMAGE_BYTES)
    assert too_big.status_code == 413
    assert c.put("/team/images/logo", content=img).status_code == 200
    assert c.get("/auth/me").json()["team_logo"]

    p = c.patch("/team/profile", json={"tagline": "Tigers Track & Field", "location": "Spokane, WA", "banner_position": 30})
    assert p.json()["tagline"] == "Tigers Track & Field" and p.json()["banner_position"] == 30

    # Zoom and drag: focal point and zoom are kept, and a partial update leaves the rest alone.
    v = c.patch("/team/profile", json={"banner_x": 22.5, "banner_zoom": 1.8}).json()
    assert (v["banner_x"], v["banner_position"], v["banner_zoom"]) == (22.5, 30, 1.8)
    assert v["tagline"] == "Tigers Track & Field"
    h = c.get("/team/home").json()["team"]
    assert (h["banner_x"], h["banner_position"], h["banner_zoom"]) == (22.5, 30, 1.8)
    assert c.patch("/team/profile", json={"banner_zoom": 5}).status_code == 422
    assert c.patch("/team/profile", json={"banner_x": -1}).status_code == 422
    # A new photo starts centred and unzoomed.
    r = c.put("/team/images/banner", content=img).json()
    assert (r["banner_x"], r["banner_position"], r["banner_zoom"]) == (50, 50, 1)

    assert c.delete("/team/images/logo").json()["has_logo"] is False
    assert c.get("/auth/me").json()["team_logo"] is None

    # Another team can't see this team's banner.
    c.post("/auth/logout")
    signup(c, email="other@example.com", team="Other HS")
    assert c.get("/team/images/banner").status_code == 404
    assert c.get("/team/home").json()["team"]["has_banner"] is False


def test_next_meet_is_the_soonest_from_today(home_coach):
    c = home_coach
    a = add_athlete(c)["id"]
    assert c.get("/team/home").json()["next_meet"] is None
    ids = {}
    for name, day in (("Past", "2026-05-19"), ("Later", "2026-05-30"), ("Soon", "2026-05-22")):
        ids[name] = c.post("/meets", json={"name": name, "date": day}).json()["id"]
    assert c.post(f"/meets/{ids['Soon']}/entries", json={"event": "400m", "athlete_ids": [a]}).status_code == 200
    m = c.get("/team/home").json()["next_meet"]
    assert (m["name"], m["days"], m["entries"], m["relays"]) == ("Soon", 2, 1, 0)


def test_lists_are_not_cut_short(home_coach):
    c = home_coach
    for i in range(10):
        aid = add_athlete(c, first_name=f"A{i}")["id"]
        race(c, aid, "2026-04-01", "400m", 60.0)
        race(c, aid, "2026-04-20", "400m", 58.0)
        race(c, aid, "2026-05-01", "400m", 57.0)
    h = c.get("/team/home").json()
    assert len(h["improving"]) == h["stats"]["improving"] == 10
    assert len(h["recent_prs"]) == h["stats"]["recent_prs"]


def test_not_enough_races_yet(home_coach):
    c = home_coach

    def add(name, *races, **extra):
        aid = add_athlete(c, first_name=name, **extra)["id"]
        for r in races:
            race(c, aid, *r)
        return aid
    add("Enough", ("2026-04-01", "400m", 60.0), ("2026-05-01", "400m", 59.0))
    add("Milers", ("2026-04-01", "1500m", 270.0), ("2026-05-01", "1600m", 285.0))   # one event to the model
    add("Hurdler", ("2026-04-01", "110mH", 16.0), ("2026-05-01", "110mH", 15.8))  # no prediction, but not for lack of races
    add("Thrower", event_group="Throws")
    add("Once", ("2026-05-01", "100m", 11.9))
    add("Each", ("2026-04-01", "100m", 11.9), ("2026-05-02", "200m", 24.0))
    add("Old", ("2025-04-01", "400m", 60.0), ("2025-05-01", "400m", 59.0))
    add("Harrier", ("2025-09-20", "5000m", 1100.0, "xc"), ("2025-10-20", "5000m", 1080.0, "xc"))
    add("New")
    rows = c.get("/team/home").json()["need_races"]
    assert [r["name"].split()[0] for r in rows] == ["Each", "Once", "Harrier", "New", "Old"]
    assert rows[0]["events"] == ["200m", "100m"] and rows[0]["races"] == 2
    assert (rows[2]["races"], rows[2]["xc_races"]) == (0, 2)
    assert [r["raced_before"] for r in rows[3:]] == [False, True]
