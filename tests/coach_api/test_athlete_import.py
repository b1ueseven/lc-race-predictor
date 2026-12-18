"""Importing one athlete's race history, and team seasons. All names and meets are made up."""

from datetime import date
from pathlib import Path

from coach_api.athlete_import import parse

from .test_api import add_athlete

TODAY = date(2026, 12, 17)
HISTORY = (Path(__file__).parent.parent / "fixtures" / "athlete_history_synthetic.txt").read_text()
TEAM_PAGE = (Path(__file__).parent.parent / "fixtures" / "athletic_season_synthetic.txt").read_text()


def test_parse_reads_headings_dates_and_inline_events():
    races, warnings = parse(HISTORY, TODAY)
    got = [(r.event, r.relay, r.mark, r.hand, r.venue, r.when.isoformat(), r.estimated, r.meet) for r in races]
    assert got == [
        ("100m", False, 11.52, False, "outdoor", "2025-04-05", False, "Example Invitational"),
        ("100m", False, 11.71, False, "outdoor", "2025-03-22", False, "Spring Opener"),  # wind ignored
        ("200m", False, 23.40, True, "outdoor", "2025-04-12", False, "League Meet"),
        ("400m", True, 51.8, False, "outdoor", "2025-05-03", False, "Sample Relays"),
        ("60m", False, 7.45, False, "indoor", "2025-01-18", False, "Indoor Classic"),
        ("60m", False, 7.50, False, "indoor", "2024-12-14", False, "Holiday Meet"),
        ("5000m", False, 1022.5, False, "xc", "2024-10-12", False, "District Championship"),
        ("400m", False, 52.31, False, "outdoor", "2025-05-10", False, "Late Meet"),
        ("800m", False, 125.41, False, "outdoor", "2025-04-26", False, "Twilight"),
        ("1600m", False, 271.2, False, "outdoor", "2026-04-10", True, None),
        ("1600m", False, 268.9, False, "outdoor", "2026-05-05", True, None),
    ]
    assert warnings == []


def test_skips_field_relay_teams_converted_and_dnf():
    text = "2025 Outdoor\nShot Put\n40-02.5  Apr 5  Meet\n4x400 Relay\n3:30.1  Apr 5  Meet\n" \
           "400 Meters\n52.0c  Apr 5  Meet\nDNF  Apr 6  Meet\n53.1  Apr 12  Meet\n"
    races, _ = parse(text, TODAY)
    assert [(r.event, r.mark) for r in races] == [("400m", 53.1)]


def test_undated_line_without_season_is_reported():
    races, warnings = parse("400m 52.31\n", TODAY)
    assert races == [] and "no date and no season" in warnings[0]


def test_preview_then_commit_and_no_double_count(coach):
    a = add_athlete(coach, first_name="Alex", last_name="Sample")
    coach.post(f"/athletes/{a['id']}/marks", json={"date": "2025-04-05", "event": "100m", "mark": 11.52,
                                                   "venue": "outdoor"})
    pv = coach.post(f"/athletes/{a['id']}/import/preview", json={"text": HISTORY})
    assert pv.status_code == 200, pv.text
    pv = pv.json()
    assert (pv["new"], pv["already"], pv["adds_date"]) == (10, 1, 0)
    assert pv["races"][0]["status"] == "already" and pv["races"][0]["season"] == "2025 Outdoor Track"
    assert len(coach.get(f"/athletes/{a['id']}/history").json()["marks"]) == 1  # preview saves nothing

    skip = [r["line"] for r in pv["races"] if r["event"] == "800m"]
    res = coach.post(f"/athletes/{a['id']}/import/commit", json={"text": HISTORY, "skip_lines": skip}).json()
    assert (res["created"], res["already_entered"], res["skipped"]) == (9, 1, 1)
    assert res["predictions"]["predictions"]
    again = coach.post(f"/athletes/{a['id']}/import/commit", json={"text": HISTORY}).json()
    assert (again["created"], again["already_entered"]) == (1, 10)  # only the 800 unticked before

    info = coach.get(f"/athletes/{a['id']}").json()
    by_name = {s["name"]: s["races"] for s in info["seasons"]}
    assert by_name["2025 Outdoor"] == 6 and by_name["2024-25 Indoor"] == 2 and by_name["2024 Cross Country"] == 1


def test_real_dates_replace_estimated_ones_from_a_team_page(coach):
    a = add_athlete(coach, first_name="Alex", last_name="Sample")
    coach.post("/imports/athletic/commit", json={"text": TEAM_PAGE, "kind": "outdoor", "year": 2024, "sex": "M",
                                                 "choices": {"Casey Newname": "skip"}})
    text = "2025 Outdoor\n100 Meters\n11.90  Mar 20  Opener\n11.71  Apr 10  Dual Meet\n"
    pv = coach.post(f"/athletes/{a['id']}/import/preview", json={"text": text}).json()
    assert pv["adds_date"] == 2 and pv["new"] == 0
    coach.post(f"/athletes/{a['id']}/import/commit", json={"text": text})
    marks = {m["mark"]: m for m in coach.get(f"/athletes/{a['id']}/history").json()["marks"] if m["event"] == "100m"}
    assert marks[11.90]["date"] == "2025-03-20" and marks[11.90]["meet"] == "Opener"
    assert marks[11.52]["source"] == "athletic_season"
    # Re-pasting the team page later doesn't add the dated races again.
    res = coach.post("/imports/athletic/commit", json={"text": TEAM_PAGE, "kind": "outdoor", "year": 2024,
                                                       "sex": "M", "choices": {"Casey Newname": "skip"}}).json()
    assert res["already_entered"] == 2
    hundreds = [m for m in coach.get(f"/athletes/{a['id']}/history").json()["marks"] if m["event"] == "100m"]
    assert len(hundreds) == 3


def test_other_teams_athletes_are_off_limits(client):
    from .conftest import signup
    signup(client, email="a@example.com", team="Team A")
    a = add_athlete(client)
    client.post("/auth/logout")
    signup(client, email="b@example.com", team="Team B")
    assert client.post(f"/athletes/{a['id']}/import/preview", json={"text": HISTORY}).status_code == 404


def test_add_season_and_pick_current(coach):
    s = coach.get("/seasons").json()
    assert s["automatic"] is True and s["current_season_id"] == s["automatic_season_id"]
    assert not any(x["label"].endswith(" Season") for x in s["seasons"] + s["can_add"])
    assert all(x["label"].endswith(("Cross Country", "Indoor Track", "Outdoor Track")) for x in s["seasons"] + s["can_add"])
    nxt = next(c for c in s["can_add"] if c["kind"] == "outdoor" and c["name"] == "2027 Outdoor")
    made = coach.post("/seasons", json={"kind": "outdoor", "year": nxt["year"], "make_current": True}).json()
    assert made["label"] == "2027 Outdoor Track"
    s = coach.get("/seasons").json()
    assert s["automatic"] is False and s["current_season_id"] == made["id"]
    assert "2027 Outdoor" not in [c["name"] for c in s["can_add"]]

    # The chosen season is what athlete pages, the roster and formulas open on.
    a = add_athlete(coach)
    coach.post(f"/athletes/{a['id']}/marks", json={"date": "2025-04-05", "event": "400m", "mark": 52.0,
                                                   "venue": "outdoor"})
    assert coach.get(f"/athletes/{a['id']}").json()["current_season_id"] == made["id"]
    assert coach.get(f"/athletes/{a['id']}/coach").json()["season"] == "2027 Outdoor Track"
    past = next(x for x in coach.get("/seasons").json()["seasons"] if x["name"] == "2025 Outdoor")
    roster = coach.get(f"/athletes?season_id={past['id']}").json()
    assert roster[0]["season_bests"] == {"400m": 52.0}
    assert coach.get("/athletes").json()[0]["season_bests"] == {}

    # Back to automatic; an empty season can be removed, one with races can't.
    s = coach.put("/seasons/current", json={"season_id": None}).json()
    assert s["automatic"] is True
    assert coach.get(f"/athletes/{a['id']}").json()["current_season_id"] == past["id"]  # latest race's season
    assert coach.delete(f"/seasons/{past['id']}").status_code == 409
    assert coach.delete(f"/seasons/{made['id']}").status_code == 200


XC_PROFILE = (Path(__file__).parent.parent / "fixtures" / "athletic_athlete_xc_synthetic.txt").read_text()


def test_athletic_profile_with_several_seasons():
    """An Athletic.net athlete profile: "2026  Team" season headings, the sport from the page,
    PB/SB markers on marks, and summary blocks (Rankings, Training Log, Season Records) ignored."""
    races, warnings = parse(XC_PROFILE, TODAY)
    got = [(r.when.isoformat(), r.mark, r.venue) for r in races]
    assert got == [
        ("2026-12-05", 929.7, "xc"),  # 15:29.7PB, unattached
        ("2026-09-12", 996.4, "xc"), ("2026-09-23", 1032.5, "xc"), ("2026-10-31", 909.8, "xc"),
        ("2026-11-07", 947.9, "xc"),
        ("2025-09-06", 1087.7, "xc"), ("2025-11-15", 959.6, "xc"),  # 15:59.6 SB
        ("2024-09-07", 1159.4, "xc"), ("2024-10-16", 1112.4, "xc"),
    ]
    assert all(r.event == "5000m" and not r.estimated for r in races)
    assert races[2].meet == "League #1 North & South @ Example (Varsity)"  # &amp; unescaped
    assert warnings == []


def test_track_profile_year_headings_use_the_date_for_the_season():
    text = ("Track & Field Bio\n2026  Example High HS\n10th Grade\n400 Meters\n"
            "3 \t\t52.31PB\tApr 12\tLeague Meet\n1 \t\t53.80\tJan 10\tWinter Opener\n"
            "60 Meters\n2 \t\t7.41 SB\tDec 13\tHoliday Classic\n")
    races, _ = parse(text, TODAY)
    assert [(r.event, r.when.isoformat(), r.venue, r.mark) for r in races] == [
        ("400m", "2026-04-12", "outdoor", 52.31), ("400m", "2026-01-10", "indoor", 53.80),
        ("60m", "2025-12-13", "indoor", 7.41)]


def test_profile_import_saves_every_season(coach):
    a = add_athlete(coach, first_name="Jamie", last_name="Placeholder", event_group="Distance")
    res = coach.post(f"/athletes/{a['id']}/import/commit", json={"text": XC_PROFILE}).json()
    assert res["created"] == 9
    seasons = {s["name"]: s["races"] for s in coach.get(f"/athletes/{a['id']}").json()["seasons"]}
    assert seasons["2026 Cross Country"] == 5 and seasons["2025 Cross Country"] == 2
    assert seasons["2024 Cross Country"] == 2


def test_club_results_with_time_and_date_on_separate_lines():
    # Athletic.net athlete page (club/USATF): place, time alone, then "date<TAB>meet<TAB>division". Synthetic names.
    text = ("800 Meters\n2 \t\t\n2:25.53\nJun 27, 2026\tInland Junior Olympics\t17-18 F\n"
            "3 \t\t\n2:19.41\nPB\tJul 12, 2026\tRegion Junior Olympics\t17-18 F\n"
            "4x800 Relay\n11 \t\t\n9:52.25\nJun 20, 2026\tOutdoor Nationals &amp; U20\n"
            "Alex Doe, Sam Roe, Pat Poe, Lee Loe\tClub F\n")
    races, warnings = parse(text, date(2026, 12, 18))
    assert [(r.event, r.mark, r.when, r.meet) for r in races] == [
        ("800m", 145.53, date(2026, 6, 27), "Inland Junior Olympics · 17-18 Final"),
        ("800m", 139.41, date(2026, 7, 12), "Region Junior Olympics · 17-18 Final"),
    ]
    assert not any(r.estimated for r in races)


def test_club_results_with_wind_and_round_codes():
    # Wind after the time ("10.99 (1.4)"); the division/round cell is kept, round spelled out. Synthetic names.
    text = ("2027 Indoor  EXAMPLE SPEED Club\n60 Meter\n4 \t\t\n7.00\nDec 13, 2026\tExample Speed Games\t1 P\n"
            "2026 Outdoor  EXAMPLE SPEED Club\n100 Meters\n52 \t\t\n10.99 (1.4)\n"
            "PB\tJun 19, 2026\tOutdoor Nationals\tEE P\n200 Meters\n1 \t\t\n22.72 (-2.5)\n"
            "Jun 26, 2026\tInland Junior Olympics\t17-18 F\n400 Meters\n31 \t\t\n49.70\n"
            "Jul 31, 2026\tNational Junior Olympics\t17-18 P\n")
    races, _ = parse(text, date(2026, 12, 18))
    assert [(r.event, r.mark, r.when, r.venue, r.meet) for r in races] == [
        ("60m", 7.00, date(2026, 12, 13), "indoor", "Example Speed Games · 1 Prelim"),
        ("100m", 10.99, date(2026, 6, 19), "outdoor", "Outdoor Nationals · EE Prelim"),
        ("200m", 22.72, date(2026, 6, 26), "outdoor", "Inland Junior Olympics · 17-18 Final"),
        ("400m", 49.70, date(2026, 7, 31), "outdoor", "National Junior Olympics · 17-18 Prelim"),
    ]
