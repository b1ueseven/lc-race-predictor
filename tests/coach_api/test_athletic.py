"""Pasting an Athletic.net season page. All names in the fixture are made up."""

from datetime import date
from pathlib import Path

import pytest

from coach_api.athletic import NameMatcher, parse_page, spread_dates
from coach_api.models import Athlete

from .test_api import add_athlete

PAGE = (Path(__file__).parent.parent / "fixtures" / "athletic_season_synthetic.txt").read_text()
SEASON = {"kind": "outdoor", "year": 2024, "sex": "M"}  # "2025 Outdoor"


def _today(monkeypatch, d: date):
    class FakeDate(date):
        @classmethod
        def today(cls):
            return d
    monkeypatch.setattr("coach_api.routers.imports.date", FakeDate)


@pytest.fixture(autouse=True)
def june_2025(monkeypatch):
    """Just after the 2025 outdoor season: the seniors on the page haven't graduated yet (Jul 31)."""
    _today(monkeypatch, date(2025, 6, 15))


def test_parse_page_keeps_running_events_in_order():
    page = parse_page(PAGE)
    used = {(s.event, s.relay): s for s in page.used}
    assert set(used) == {("100m", False), ("200m", False), ("400m", True), ("1600m", False), ("110mH", False)}
    hundred = used[("100m", False)]
    assert [a.name for a in hundred.athletes] == ["Alex Sample", "Jordan DK Testcase", "Riley Placeholder III",
                                                  "Casey Newname"]
    assert hundred.athletes[0].marks == [(11.90, False), (11.71, False), (11.52, False)]
    assert hundred.athletes[0].grade == 11 and hundred.athletes[1].grade == 10
    assert hundred.athletes[3].marks == [(13.10, False)]  # DNF dropped
    assert used[("400m", True)].athletes[0].marks == [(51.3, True)]  # "h" = hand timed
    assert used[("1600m", False)].athletes[0].marks == [(292.0, False), (280.1, False)]
    reasons = {s.header: s.skip_reason for s in page.sections if s.skip_reason}
    assert reasons["100 Meters Unified"] == "adaptive division"
    assert reasons["4x100 Relay"] == "relay team"
    assert reasons["Shot Put - 12lb"] == "field event"
    assert not page.warnings


def _athlete(first, last, sex="M"):
    return Athlete(id=hash((first, last)) % 10000, team_id=1, first_name=first, last_name=last, sex=sex)


def test_name_matching_rules():
    roster = [_athlete("Alex", "Sample"), _athlete("Jordan", "Testcase"), _athlete("Riley", "Placeholder"),
              _athlete("Matthew", "Exampleton"), _athlete("Sam", "DeMock"), _athlete("Pat", "Twin"),
              _athlete("Pat", "Twin")]
    m = NameMatcher(roster)
    assert m.match("alex  SAMPLE")[0].last_name == "Sample"
    assert m.match("Jordan DK Testcase")[0].last_name == "Testcase"  # nickname in the middle
    assert m.match("Riley Placeholder III")[0].last_name == "Placeholder"  # suffix
    assert m.match("Matt Exampleton")[0].first_name == "Matthew"  # common nickname
    assert m.match("Sam De Mock")[0].last_name == "DeMock"  # spacing
    a, cands = m.match("Pat Twin")
    assert a is None and len(cands) == 2
    assert m.match("Nobody Atall") == (None, [])


def test_spread_dates_keeps_order_inside_window():
    ds = spread_dates(3, date(2025, 3, 15), date(2025, 5, 31))
    assert ds == sorted(ds) and len(set(ds)) == 3
    assert date(2025, 3, 15) < ds[0] and ds[-1] < date(2025, 5, 31)


def test_paste_preview_and_import(coach):
    add_athlete(coach, first_name="Alex", last_name="Sample")
    add_athlete(coach, first_name="Jordan", last_name="Testcase")
    add_athlete(coach, first_name="Riley", last_name="Placeholder")
    add_athlete(coach, first_name="Matthew", last_name="Exampleton")
    add_athlete(coach, first_name="Sam", last_name="DeMock", event_group="1600")
    add_athlete(coach, first_name="Alex", last_name="Sample", sex="Girls")  # other sex: never matched

    seasons = coach.get("/imports/athletic/seasons").json()
    assert seasons[0]["default"] is True

    pv = coach.post("/imports/athletic/preview", json={"text": PAGE, **SEASON})
    assert pv.status_code == 200, pv.text
    pv = pv.json()
    assert pv["season"] == "2025 Outdoor Track" and pv["mark_count"] == 15
    status = {p["name"]: p["status"] for p in pv["athletes"]}
    assert status.pop("Casey Newname") == "new"
    assert set(status.values()) == {"matched"}
    assert [s["header"] for s in pv["skipped"]] == ["100 Meters Unified", "4x100 Relay", "Shot Put - 12lb"]
    assert coach.get("/athletes").json().__len__() == 6  # preview saves nothing

    res = coach.post("/imports/athletic/commit", json={"text": PAGE, **SEASON}).json()
    assert res["created"] == 15 and res["athletes_added"] == 1 and res["replaced"] == 0
    roster = {(a["name"], a["sex"]): a for a in coach.get("/athletes").json()}
    casey = roster[("Casey Newname", "M")]
    assert casey["grad_year"] == 2025
    alex = roster[("Alex Sample", "M")]
    hist = coach.get(f"/athletes/{alex['id']}/history").json()
    hundreds = sorted((m for m in hist["marks"] if m["event"] == "100m"), key=lambda m: m["date"])
    assert [m["mark"] for m in hundreds] == [11.90, 11.71, 11.52]  # order kept
    split = next(m for m in hist["marks"] if m["kind"] == "relay_split")
    assert split["hand_timed"] is True and split["mark"] == 51.3

    # Pasting again later in the season (one more 100) replaces instead of doubling.
    again = coach.post("/imports/athletic/commit", json={"text": PAGE.replace(
        "\n11.52\n", "\n11.52\n11.48\n"), **SEASON}).json()
    assert again["created"] == 16 and again["replaced"] == 15 and again["athletes_added"] == 0
    hist = coach.get(f"/athletes/{alex['id']}/history").json()
    assert sorted(m["mark"] for m in hist["marks"] if m["event"] == "100m") == [11.48, 11.52, 11.71, 11.90]


def test_paste_skips_results_entered_another_way(coach):
    a = add_athlete(coach, first_name="Alex", last_name="Sample")
    r = coach.post(f"/athletes/{a['id']}/marks", json={"date": "2025-04-12", "event": "200m", "mark": 23.10,
                                                       "venue": "outdoor"})
    assert r.status_code == 200, r.text
    res = coach.post("/imports/athletic/commit", json={"text": PAGE, **SEASON,
                                                      "choices": {"Casey Newname": "skip"}}).json()
    assert res["already_entered"] == 1 and "Casey Newname" in res["skipped_names"]


def test_ambiguous_names_need_a_choice(coach):
    one = add_athlete(coach, first_name="Jordan", last_name="Testcase")
    add_athlete(coach, first_name="Jordan", last_name="Lee Testcase")
    pv = coach.post("/imports/athletic/preview", json={"text": PAGE, **SEASON}).json()
    jordan = next(p for p in pv["athletes"] if p["name"] == "Jordan DK Testcase")
    assert jordan["status"] == "ambiguous" and len(jordan["candidates"]) == 2
    r = coach.post("/imports/athletic/commit", json={"text": PAGE, **SEASON})
    assert r.status_code == 422 and "Jordan DK Testcase" in r.json()["detail"]
    r = coach.post("/imports/athletic/commit", json={"text": PAGE, **SEASON,
                                                    "choices": {"Jordan DK Testcase": one["id"]}})
    assert r.status_code == 200, r.text


def test_other_teams_athletes_cannot_be_chosen(client):
    from .conftest import signup
    signup(client, email="other@example.com", team="Other HS")
    theirs = add_athlete(client, first_name="Jordan", last_name="Testcase")
    client.post("/auth/logout")
    signup(client, email="me@example.com", team="My HS")
    r = client.post("/imports/athletic/commit", json={"text": PAGE, **SEASON,
                                                     "choices": {"Jordan DK Testcase": theirs["id"]}})
    assert r.status_code == 422


def test_season_title_is_detected():
    from coach_api.athletic import detect_season, looks_like_season_page
    assert detect_season(PAGE) == ("outdoor", 2024)  # "2025 Event Progress" = spring 2025
    assert detect_season("2026 Outdoor Event Progress\n") == ("outdoor", 2025)
    assert detect_season("2026 Indoor Event Progress\n") == ("indoor", 2025)
    assert detect_season("2025 Cross Country Event Progress\n") == ("xc", 2025)
    assert detect_season("100 Meters\n") is None
    assert looks_like_season_page(PAGE) and not looks_like_season_page("Name,Date,Event,Time\n")


def test_likely_matches_are_suggested_not_assumed():
    m = NameMatcher([_athlete("Jacob", "Gerring"), _athlete("Elijah", "Nelsen"), _athlete("Jackson", "Oletzke")])
    assert m.match("Jacob Gering") == (None, [])
    assert [a.last_name for a in m.likely("Jacob Gering")] == ["Gerring"]
    assert [a.last_name for a in m.likely("Elijah Nelson")] == ["Nelsen"]
    assert [a.first_name for a in m.likely("J Oletzke")] == ["Jackson"]
    assert m.likely("Totally Different") == []


def test_preview_flags_likely_matches_other_sex_and_season(coach):
    add_athlete(coach, first_name="Alex", last_name="Sampel")  # typo on the roster
    add_athlete(coach, first_name="Riley", last_name="Placeholder", sex="Girls")  # roster has the wrong sex
    pv = coach.post("/imports/athletic/preview", json={"text": PAGE, "kind": "outdoor", "year": 2023, "sex": "M"}).json()
    people = {p["name"]: p for p in pv["athletes"]}
    assert people["Alex Sample"]["status"] == "likely"
    assert people["Alex Sample"]["candidates"][0]["name"] == "Alex Sampel"
    assert people["Riley Placeholder III"]["status"] == "matched" and people["Riley Placeholder III"]["other_sex"]
    assert pv["page_season"]["name"] == "2025 Outdoor"
    assert "The page says 2025 Outdoor" in pv["warnings"][0]
    # A likely match needs the coach's confirmation.
    r = coach.post("/imports/athletic/commit", json={"text": PAGE, **SEASON})
    assert r.status_code == 422 and "Alex Sample" in r.json()["detail"]


def test_spreadsheet_upload_points_season_pages_to_the_paste_import(coach):
    r = coach.post("/imports/preview", data={"kind": "results"}, files={"file": ("boys.txt", PAGE.encode())})
    assert r.status_code == 422 and "Athletic.net season page" in r.json()["detail"]


def test_graduated_athletes_are_skipped_by_default(coach, monkeypatch):
    _today(monkeypatch, date(2026, 12, 17))  # the 2025 page's seniors (class of 2025) and juniors (2026) are gone
    add_athlete(coach, first_name="Alex", last_name="Sample", grad_year=2026)  # already on the roster: still imported
    pv = coach.post("/imports/athletic/preview", json={"text": PAGE, **SEASON}).json()
    people = {p["name"]: p for p in pv["athletes"]}
    assert people["Casey Newname"]["graduated"] and people["Casey Newname"]["grad_year"] == 2025
    assert not people["Riley Placeholder III"]["graduated"]  # grade 9 in 2025: class of 2028
    assert pv["counts"]["graduated_new"] == 2  # Casey and Sam De Mock (grade 12)
    res = coach.post("/imports/athletic/commit", json={"text": PAGE, **SEASON}).json()
    assert "Casey Newname" in res["skipped_names"]
    names = {a["name"] for a in coach.get("/athletes").json()}
    assert "Casey Newname" not in names and "Alex Sample" in names
    # The coach can still add a graduate (for the history and the models); they're added as inactive.
    coach.post("/imports/athletic/commit", json={"text": PAGE, **SEASON, "choices": {"Casey Newname": "new"}})
    casey = next(a for a in coach.get("/athletes?include_inactive=true").json() if a["name"] == "Casey Newname")
    assert casey["active"] is False


def test_pb_and_sb_markers_dont_hide_marks():
    page = parse_page("100 Meters\nAge Gr Athlete PB SB\n17 11 Alex Sample 11.52PB 11.52SB\n"
                      "11.90\n11.71 SB\n11.52PB *\n")
    (sec,) = page.used
    assert sec.athletes[0].name == "Alex Sample"
    assert sec.athletes[0].marks == [(11.90, False), (11.71, False), (11.52, False)]


XC_BESTS = (
    "5,000 Meters  |\n Mens\nGr\tAge\tAthlete\tMark\tDate\tMeet\n"
    "1.\t12\t\t\nAB\nAlex Brook\t\t15:07.8 PB\tOct 31\tDistrict Championship...\n"
    "2.\t11\t16\t\nCD\nCasey Dunn\t\t15:59.1 SB\tSep 12\tOpener Invite\n"
    " Womens\n1.\t10\t\t\nGH\nGale Hart\t\t18:30.1 PB\tNov 7\tState\n"
    "3,200 Meters  |\n Mens\n1.\t11\t\t\nCD\nCasey Dunn\t\t10:01.0\tSep 5\tTime Trial\n"
)


def test_xc_season_bests_paste_keeps_real_dates(coach, monkeypatch):
    """Britt's paste: the Season Bests page from the first distance, no title, both sexes."""
    _today(monkeypatch, date(2026, 12, 17))
    add_athlete(coach, first_name="Gale", last_name="Hart", sex="Girls")
    season = {"kind": "xc", "year": 2026, "sex": "M"}
    pv = coach.post("/imports/athletic/preview", json={"text": XC_BESTS, **season}).json()
    assert pv["season"] == "2026 Cross Country" and pv["dated"] is True
    # Boys and girls come in together, each matched against their own side of the roster.
    assert pv["mark_count"] == 3
    assert {p["name"]: p["sex"] for p in pv["athletes"]} == {"Alex Brook": "M", "Casey Dunn": "M", "Gale Hart": "F"}
    assert {p["name"]: p["status"] for p in pv["athletes"]}["Gale Hart"] == "matched"
    assert [s["reason"] for s in pv["skipped"]] == ["cross country distance the app doesn't use yet"]
    res = coach.post("/imports/athletic/commit", json={"text": XC_BESTS, **season}).json()
    assert res["created"] == 3 and res["athletes_added"] == 2
    roster = {a["name"]: a for a in coach.get("/athletes").json()}
    hist = coach.get(f"/athletes/{roster['Alex Brook']['id']}/history").json()
    (m,) = hist["marks"]
    assert (m["date"], m["event"], m["mark"], m["venue"]) == ("2026-10-31", "5000m", 907.8, "xc")
    assert roster["Alex Brook"]["sex"] == "M" and len(roster) == 3  # Gale matched, not added again
    gale = coach.get(f"/athletes/{roster['Gale Hart']['id']}/history").json()
    assert [(m["date"], m["mark"]) for m in gale["marks"]] == [("2026-11-07", 1110.1)]


def test_xc_pages_are_recognised():
    from coach_api.athletic import detect_season, looks_like_season_page
    assert looks_like_season_page(XC_BESTS)
    assert detect_season("2025 Season Bests\n" + XC_BESTS) == ("xc", 2025)
    assert detect_season(" 2024 Outdoor Results Grid\n") == ("xc", 2024)
