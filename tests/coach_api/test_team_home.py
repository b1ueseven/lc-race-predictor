"""Team home page: improving / flat / closest to a PR / standards, and banner and logo images."""

import struct
import zlib
from datetime import date

import pytest

from coach_api.routers import team as team_router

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
    race(c, stuck, "2026-03-20", "800m", 125.0)       # SB, then three slower races
    race(c, stuck, "2026-04-05", "800m", 126.0)
    race(c, stuck, "2026-04-19", "800m", 125.8)
    race(c, stuck, "2026-05-03", "800m", 126.4)

    h = c.get("/team/home").json()
    assert h["season"]["label"] == "2026 Outdoor Track"
    assert h["season_note"] is None
    assert [r["name"] for r in h["improving"]] == ["Ava Runner"]
    imp = h["improving"][0]
    assert imp["event"] == "400m" and imp["baseline_label"] == "Pre-Season Best" and imp["baseline"] == 62.0
    assert imp["pct"] < -1.5
    assert [r["name"] for r in h["flat"]] == ["Ben Runner"]
    assert h["flat"][0]["reason"] == "No season best in 3 races"
    assert h["stats"]["athletes"] == 2 and h["stats"]["races"] == 7 and h["stats"]["racing"] == 2
    # Ava's 61.5 and 60.8 both beat her earlier best
    assert [(r["name"], r["mark"]) for r in h["recent_prs"]] == [("Ava Runner", 60.8), ("Ava Runner", 61.5)]
    for row in h["closest_pr"]:
        assert row["pct"] <= 1.5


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

    assert c.delete("/team/images/logo").json()["has_logo"] is False
    assert c.get("/auth/me").json()["team_logo"] is None

    # Another team can't see this team's banner.
    c.post("/auth/logout")
    signup(c, email="other@example.com", team="Other HS")
    assert c.get("/team/images/banner").status_code == 404
    assert c.get("/team/home").json()["team"]["has_banner"] is False
