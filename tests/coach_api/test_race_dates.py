"""Real dates for pasted races: season pages, a meet's results, spreadsheets and Fix Dates. All names are made up."""

from datetime import date

import pytest

from coach_api import race_dates as R
from coach_api.athletic import parse_page

from .test_api import add_athlete

SEASON = {"kind": "outdoor", "year": 2026, "sex": "M"}  # "2027 Outdoor"
MEETS = [("3/20", "Icebreaker"), ("4/3", "Pasco Invite"), ("4/8", "Rocky Throwers Meet"), ("4/17", "League Meet 2"),
         ("5/1", "Twilight Relays"), ("5/28", "State Championships")]


@pytest.fixture(autouse=True)
def today(monkeypatch):
    def go(d):
        monkeypatch.setattr("coach_api.coach_inputs.today_local", lambda: d)
        monkeypatch.setattr("coach_api.importer.today_local", lambda: d)
    go(date(2027, 6, 5))
    return go


def page(*athletes, meets=MEETS, columns=5, title="2027 Outdoor Event Progress"):
    """athletes: (name, first meet's column, times), as the page copies: blanks before the first race are tabs."""
    lines = [title, " Mens", " Womens", "100 Meters ", "Age\tGr\tAthlete\tPB\tSB" + "\t" * columns]
    for name, first, times in athletes:
        lines += [f"17\t11\t{name}\t{min(times)}\t{min(times)}" + "\t" * first, *times]
    if meets:
        lines += ["Meets", *(f"{d}\t{n}" for d, n in meets), "Key", "PB Personal (Lifetime) Best"]
    return "\r\n".join(lines) + "\r\n"


def paste(coach, text, **extra):
    r = coach.post("/imports/athletic/commit", json={"text": text, **SEASON, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def look(coach, text, **extra):
    r = coach.post("/imports/athletic/preview", json={"text": text, **SEASON, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def races(coach, athlete, event="100m"):
    seasons = coach.get(f"/athletes/{athlete['id']}/races").json()["seasons"]
    rows = [m for s in seasons for m in s["marks"] if m["event"] == event]
    return [(m["date"], m["mark"], (m["notes"] or "").startswith("Date estimated"), m["meet"])
            for m in sorted(rows, key=lambda m: (m["date"], m["id"]))]


# ---- reading the page ---------------------------------------------------------

def test_page_gives_meets_and_first_columns():
    got = parse_page(page(("Alex Sample", 3, ["11.40", "11.31"]), ("Bo Late", 5, ["12.00"])))
    assert got.meets[1] == (4, 3, "Pasco Invite") and len(got.meets) == 6
    (sec,) = got.used
    assert sec.columns == 5
    assert [(a.name, a.first_column) for a in sec.athletes] == [("Alex Sample", 3), ("Bo Late", 5)]
    assert not got.warnings


def test_races_land_on_meet_days_in_order():
    meets = R.with_races([R.PageMeet(date(2027, *map(int, d.split("/"))), n) for d, n in MEETS], date(2027, 6, 5))
    assert [m.name for m in meets] == ["Icebreaker", "Pasco Invite", "League Meet 2", "Twilight Relays",
                                       "State Championships"]  # no running events at a throwers meet
    window = (date(2027, 3, 15), date(2027, 5, 31))
    got = R.place(3, meets, window, first_column=2, columns=5)
    assert got[0].day == date(2027, 4, 3)  # the event was run at every meet, so its second column is the second meet
    assert [p.day for p in got] == sorted({p.day for p in got}) and not any(p.sure for p in got)
    assert {p.day for p in R.place(5, meets, window)} == {m.day for m in meets}
    # Fewer than the real number of meets left: still in order, and never past the last meet.
    many = R.place(9, meets, window, first_column=4, columns=5)
    assert [p.day for p in many] == sorted(p.day for p in many) and many[-1].day <= meets[-1].day


def test_only_one_possible_day_is_a_real_date():
    window = (date(2027, 3, 15), date(2027, 5, 31))
    one = [R.PageMeet(date(2027, 3, 20), "Icebreaker")]
    assert R.place(1, one, window) == [R.Placed(date(2027, 3, 20), True, "Icebreaker")]
    two = [*one, R.PageMeet(date(2027, 3, 20), "JV Meet")]
    assert R.place(1, two, window) == [R.Placed(date(2027, 3, 20), True, None)]  # the day is known, the meet isn't


# ---- pasting a season ---------------------------------------------------------

def test_first_paste_uses_the_pages_meet_days(coach):
    alex = add_athlete(coach, first_name="Alex", last_name="Sample")
    text = page(("Alex Sample", 2, ["11.40", "11.31"]))
    pv = look(coach, text)
    assert (pv["new_races"], pv["real_dates"], pv["estimated_dates"], pv["meets_on_page"]) == (2, 0, 2, 5)
    paste(coach, text)
    got = races(coach, alex)
    assert got[0][:3] == ("2027-04-03", 11.40, True)
    assert got[1][0] in ("2027-04-17", "2027-05-01") and got[1][2]


def test_weekly_paste_gives_new_races_their_real_date(coach, today):
    alex, bo = (add_athlete(coach, first_name=n, last_name="Sample") for n in ("Alex", "Bo"))
    today(date(2027, 4, 5))
    paste(coach, page(("Alex Sample", 1, ["11.60", "11.40"]), meets=MEETS[:2], columns=2))
    before = races(coach, alex)
    today(date(2027, 4, 19))
    text = page(("Alex Sample", 1, ["11.60", "11.40", "11.31"]), ("Bo Sample", 3, ["12.10"]), meets=MEETS[:4], columns=3)
    pv = look(coach, text)
    assert (pv["new_races"], pv["real_dates"], pv["saved_before"]) == (2, 2, 2)
    assert pv["new_meets"] == [{"date": "2027-04-17", "name": "League Meet 2"}]
    assert coach.get("/athletes").json().__len__() == 2 and races(coach, alex) == before  # a preview saves nothing
    res = paste(coach, text)
    assert res["created"] == 2 and res["unchanged"] == 2
    assert races(coach, alex) == [*before, ("2027-04-17", 11.31, False, "League Meet 2")]
    assert races(coach, bo) == [("2027-04-17", 12.10, False, "League Meet 2")]
    again = paste(coach, text)  # nothing new
    assert again["created"] == again["removed"] == 0 and again["athletes_changed"] == []


def test_two_new_meets_stay_estimates_between_them(coach, today):
    alex = add_athlete(coach, first_name="Alex", last_name="Sample")
    today(date(2027, 4, 5))
    paste(coach, page(("Alex Sample", 1, ["11.60"]), meets=MEETS[:2], columns=2))
    today(date(2027, 5, 3))
    paste(coach, page(("Alex Sample", 1, ["11.60", "11.31"]), meets=MEETS[:5], columns=4))
    day, _, estimated, meet = races(coach, alex)[-1]
    assert day in ("2027-04-17", "2027-05-01") and estimated and meet is None


def test_results_posted_after_a_paste_on_meet_day(coach, today):
    alex = add_athlete(coach, first_name="Alex", last_name="Sample")
    today(date(2027, 4, 17))
    paste(coach, page(("Alex Sample", 1, ["11.60"]), meets=MEETS[:4], columns=3))
    today(date(2027, 4, 18))
    paste(coach, page(("Alex Sample", 1, ["11.60", "11.31"]), meets=MEETS[:4], columns=3))
    assert races(coach, alex)[-1] == ("2027-04-17", 11.31, False, "League Meet 2")


def test_athlete_added_since_the_last_paste_isnt_taken_as_all_new(coach, today):
    today(date(2027, 4, 5))
    add_athlete(coach, first_name="Alex", last_name="Sample")
    paste(coach, page(("Alex Sample", 1, ["11.60"]), ("Bo Sample", 1, ["12.4"]), meets=MEETS[:2], columns=2),
          choices={"Bo Sample": "skip"})
    today(date(2027, 4, 19))
    bo = add_athlete(coach, first_name="Bo", last_name="Sample")
    paste(coach, page(("Alex Sample", 1, ["11.60"]), ("Bo Sample", 1, ["12.4", "12.2"]), meets=MEETS[:4], columns=3))
    got = races(coach, bo)
    assert got[0][0] == "2027-03-20" and all(estimated for _, _, estimated, _ in got)


def test_athlete_skipped_last_time_isnt_taken_as_all_new(coach, today):
    today(date(2027, 4, 5))
    bo = add_athlete(coach, first_name="Bo", last_name="Sample")
    early = page(("Bo Sample", 1, ["12.4"]), meets=MEETS[:2], columns=2)
    paste(coach, early, choices={"Bo Sample": "skip"})
    assert races(coach, bo) == []
    today(date(2027, 4, 19))
    paste(coach, page(("Bo Sample", 1, ["12.4"]), meets=MEETS[:4], columns=3))
    assert races(coach, bo) == [("2027-03-20", 12.4, True, None)]


def test_corrected_dates_and_times_survive_the_next_paste(coach):
    alex = add_athlete(coach, first_name="Alex", last_name="Sample")
    text = page(("Alex Sample", 1, ["11.60", "11.40", "11.31"]))
    paste(coach, text)
    rows = coach.get("/imports/dates").json()["races"]
    second = next(r for r in rows if r["mark"] == 11.40)
    r = coach.post("/imports/dates", json={"mark_ids": [second["id"]], "date": "2027-05-01", "meet": "Twilight Relays"})
    assert r.status_code == 200, r.text
    fixed = races(coach, alex)
    assert fixed[1] == ("2027-05-01", 11.40, False, "Twilight Relays")
    assert fixed[2][0] == "2027-05-28"  # still after the race before it
    assert paste(coach, text)["athletes_changed"] == [] and races(coach, alex) == fixed
    # Athletic.net corrects a time: the same race, so it keeps its date.
    res = paste(coach, text.replace("\r\n11.40\r\n", "\r\n11.42\r\n"))
    assert res["corrected"] == 1 and res["created"] == res["removed"] == 0
    assert races(coach, alex)[1] == ("2027-05-01", 11.42, False, "Twilight Relays")


def test_old_evenly_spread_dates_improve_on_the_next_paste(coach):
    alex = add_athlete(coach, first_name="Alex", last_name="Sample")
    paste(coach, page(("Alex Sample", 2, ["11.40", "11.31"]), meets=[]))  # no Meets list, as before this was read
    assert races(coach, alex)[0][0] not in ("2027-04-03", "2027-03-20")
    pv = look(coach, page(("Alex Sample", 2, ["11.40", "11.31"])))
    assert pv["new_races"] == 0 and pv["better_dates"] >= 1
    paste(coach, page(("Alex Sample", 2, ["11.40", "11.31"])))
    assert races(coach, alex)[0][0] == "2027-04-03"


def test_a_paste_without_the_meets_list_uses_the_teams_meets(coach):
    alex = add_athlete(coach, first_name="Alex", last_name="Sample")
    for d, name in (("2027-04-03", "Pasco Invite"), ("2027-05-01", "Twilight Relays")):
        coach.post("/meets", json={"name": name, "date": d})
    paste(coach, page(("Alex Sample", 1, ["11.40", "11.31"]), meets=[]))
    assert [(d, est) for d, _, est, _ in races(coach, alex)] == [("2027-04-03", True), ("2027-05-01", True)]


def test_boys_or_girls_comes_from_the_roster(coach):
    text = page(("Alex Sample", 1, ["12.40"]), ("Bo Sample", 1, ["12.60"]))
    assert look(coach, text, sex="auto")["sex_found"] is False
    add_athlete(coach, first_name="Alex", last_name="Sample", sex="Girls")
    pv = look(coach, text, sex="auto")
    assert pv["sex"] == "F" and pv["sex_found"] and pv["counts"]["matched"] == 1
    assert coach.post("/imports/athletic/commit", json={"text": text, **SEASON, "sex": "auto"}).status_code == 422


# ---- fixing dates ---------------------------------------------------------------

def test_fix_dates_lists_and_checks(coach, client):
    add_athlete(coach, first_name="Alex", last_name="Sample")
    paste(coach, page(("Alex Sample", 1, ["11.60", "11.40"])))
    got = coach.get("/imports/dates").json()
    assert got["total"] == 2 and got["seasons"][0]["label"] == "2027 Outdoor Track"
    assert got["meets"][0] == {"date": "2027-05-28", "name": "State Championships"}
    ids = [r["id"] for r in got["races"]]
    bad = [{"mark_ids": ids, "date": "2027-07-01"}, {"mark_ids": ids, "date": "2026-04-03"},
           {"mark_ids": [*ids, 99999], "date": "2027-04-03"}, {"mark_ids": [], "date": "2027-04-03"}]
    assert [coach.post("/imports/dates", json=b).status_code for b in bad] == [422] * 4
    assert coach.post("/imports/dates", json={"mark_ids": ids, "date": "2027-04-03"}).json()["fixed"] == 2
    assert coach.get("/imports/dates").json()["total"] == 0


def test_fix_dates_is_only_for_your_own_team(client):
    from .conftest import signup
    signup(client, email="other@example.com", team="Other HS")
    add_athlete(client, first_name="Alex", last_name="Sample")
    paste(client, page(("Alex Sample", 1, ["11.60"])))
    theirs = client.get("/imports/dates").json()["races"][0]["id"]
    client.post("/auth/logout")
    signup(client, email="me@example.com", team="My HS")
    assert client.get("/imports/dates").json()["total"] == 0
    assert client.post("/imports/dates", json={"mark_ids": [theirs], "date": "2027-04-03"}).status_code == 422


# ---- one meet's results -----------------------------------------------------------

TABBED = ("Mens Results\n100 Meters Varsity - Finals\n1.\t12\tOther Runner\t11.02a PR\tMead\n"
          "2.\t11\tAlex Sample\t11.40a PR\tLewis\n3.\t10\tSam Else\t11.50a\tFerris\n"
          "400 Meters\n1.\t12\tAlex Sample\nLewis\n52.10 SB\nDNF\tBo Sample\n"
          "4x100 Relay\n1.\tAlex Sample\t43.90\nShot Put\n1.\tAlex Sample\t11.20m\n"
          "Womens Results\n100 Meters Varsity\n1.\t11\tCasey Twin\t12.80\tLewis\n")
HYTEK = ("Event 1  Girls 1600 Meter Run Varsity\n"
         "    Name                    Year School                  Seed     Finals Points\n"
         "  1 Twin, Casey               11 Lewis                5:30.00    5:21.44  10\n"
         "Event 2  Boys 100 Meter Dash\n"
         "    Name                    Year School               Prelims     Finals Wind Points\n"
         "  1 Sample, Alex              11 Lewis                  11.52      11.40  1.4  10\n")


def test_meet_results_from_two_layouts(coach):
    alex = add_athlete(coach, first_name="Alex", last_name="Sample")
    add_athlete(coach, first_name="Bo", last_name="Sample")
    add_athlete(coach, first_name="Casey", last_name="Twin")  # a boy with the same name as a girl
    girl = add_athlete(coach, first_name="Casey", last_name="Twin", sex="Girls")
    body = {"date": "2027-04-03", "meet": "Pasco Invite", "venue": "outdoor"}
    got = coach.post("/imports/meet/preview", json={"text": TABBED, **body}).json()
    assert [(r["name"], r["sex"], r["event"], r["mark"], r["round"]) for r in got["races"]] == [
        ("Alex Sample", "M", "100m", 11.40, "Final"), ("Alex Sample", "M", "400m", 52.10, None),
        ("Casey Twin", "F", "100m", 12.80, None)]
    got = coach.post("/imports/meet/preview", json={"text": HYTEK, **body}).json()
    assert [(r["athlete_id"], r["event"], r["mark"], r["round"]) for r in got["races"]] == [
        (girl["id"], "1600m", 321.44, None), (alex["id"], "100m", 11.52, "Prelim"), (alex["id"], "100m", 11.40, "Final")]


def test_meet_results_date_the_estimated_race_and_add_the_rest(coach):
    alex = add_athlete(coach, first_name="Alex", last_name="Sample")
    paste(coach, page(("Alex Sample", 1, ["11.60", "11.40", "11.31"])))
    body = {"text": TABBED, "date": "2027-05-01", "meet": "Twilight Relays", "venue": "outdoor"}
    pv = coach.post("/imports/meet/preview", json=body).json()
    assert (pv["new"], pv["adds_date"], pv["already"]) == (1, 1, 0)
    res = coach.post("/imports/meet/commit", json=body).json()
    assert (res["created"], res["dates_added"]) == (1, 1)
    got = races(coach, alex)
    assert len(got) == 3 and got[1] == ("2027-05-01", 11.40, False, "Twilight Relays")
    assert races(coach, alex, "400m") == [("2027-05-01", 52.10, False, "Twilight Relays")]
    again = coach.post("/imports/meet/commit", json=body).json()
    assert (again["created"], again["dates_added"], again["already_entered"]) == (0, 0, 2)
    # Unticked races aren't saved, and the season page doesn't add the meet's races again.
    text = page(("Alex Sample", 1, ["11.60", "11.40", "11.31"]))
    assert paste(coach, text)["created"] == 0


def test_meet_results_problems_are_said_plainly(coach):
    body = {"text": TABBED, "date": "2027-04-03", "venue": "outdoor"}
    r = coach.post("/imports/meet/preview", json=body)
    assert r.status_code == 422 and "roster is empty" in r.json()["detail"]
    add_athlete(coach, first_name="No", last_name="Body")
    assert "No one on your roster" in coach.post("/imports/meet/preview", json=body).json()["warnings"][0]
    assert "No event headings" in coach.post("/imports/meet/preview", json={**body, "text": "hello"}).json()["warnings"][0]
    assert coach.post("/imports/meet/preview", json={**body, "date": "2027-07-03"}).status_code == 422


# ---- other ways in -----------------------------------------------------------------

def test_one_athletes_page_replaces_an_estimate_even_on_the_right_day(coach):
    alex = add_athlete(coach, first_name="Alex", last_name="Sample")
    paste(coach, page(("Alex Sample", 2, ["11.40"])))
    assert races(coach, alex) == [("2027-04-03", 11.40, True, None)]
    r = coach.post(f"/athletes/{alex['id']}/import/commit", json={"text": "4/3/2027, 100m, 11.40, Pasco Invite"}).json()
    assert r["dates_added"] == 1
    assert races(coach, alex) == [("2027-04-03", 11.40, False, "Pasco Invite")]


def test_editing_a_races_date_makes_it_real(coach):
    alex = add_athlete(coach, first_name="Alex", last_name="Sample")
    paste(coach, page(("Alex Sample", 1, ["11.40"])))
    m = coach.get(f"/athletes/{alex['id']}/races").json()["seasons"][0]["marks"][0]
    body = {k: m[k] for k in ("event", "mark", "kind", "venue", "hand_timed", "notes")}
    assert coach.put(f"/marks/{m['id']}", json={**body, "date": "2027-04-17"}).status_code == 200
    assert races(coach, alex) == [("2027-04-17", 11.40, False, None)]


def sheet(coach, text, dry=False, name="results.csv"):
    files = {"file": (name, text.encode())}
    pv = coach.post("/imports/preview", data={"kind": "results"}, files=files)
    assert pv.status_code == 200, pv.text
    import json
    r = coach.post("/imports/commit", data={"kind": "results", "mapping": json.dumps(pv.json()["suggested"]),
                                            "dry_run": str(dry).lower()}, files=files)
    assert r.status_code == 200, r.text
    return r.json()


def test_results_sheet_brings_its_athletes_and_dates(coach):
    alex = add_athlete(coach, first_name="Alexander", last_name="Sample")
    paste(coach, page(("Alex Sample", 1, ["11.60", "11.40"])))
    text = ("Name\tBoys/Girls\tGrad Year\tDate\tMeet\tEvent\tTime\n"
            "Alex Sample\tBoys\t2028\t4/17/2027\tLeague Meet 2\t100m\t11.40\n"
            "Robin Fresh\tGirls\t2030\t4/17/2027\tLeague Meet 2\t800m\t2:31.20\n"
            "Robin Fresh\tGirls\t2030\t4/3/2027\tPasco Invite\t800m\t2:35.00\n"
            "Robyn Fresh\tGirls\t2030\t4/3/2027\tPasco Invite\t400m\t65.00\n"
            "Bad Row\tGirls\t2030\t4/3/2027\tPasco Invite\t400m\t6.00\n")
    dry = sheet(coach, text, dry=True)
    assert (dry["created"], dry["updated"], dry["new_athletes"], dry["error_count"]) == (2, 1, ["Robin Fresh"], 2)
    assert "Robin Fresh" in dry["errors"][0]["message"]  # a likely typo is asked about, not added
    assert len(coach.get("/athletes").json()) == 1
    sheet(coach, text)
    names = {a["name"]: a for a in coach.get("/athletes").json()}
    assert set(names) == {"Alexander Sample", "Robin Fresh"} and names["Robin Fresh"]["grad_year"] == 2030
    assert ("2027-04-17", 11.40, False, "League Meet 2") in races(coach, alex) and len(races(coach, alex)) == 2


def test_the_templates_example_rows_are_skipped(coach):
    got = sheet(coach, "Name,Boys/Girls,Date,Event,Time\nExample Athlete,Girls,4/17/2027,800m,2:31.20\n")
    assert (got["created"], got["skipped"], got["athletes_added"]) == (0, 1, 0)


def test_results_sheet_without_a_sex_column_doesnt_add_athletes(coach):
    got = sheet(coach, "Name,Date,Event,Time\nRobin Fresh,4/17/2027,800m,2:31.20\n")
    assert got["created"] == 0 and "Boys/Girls column" in got["errors"][0]["message"]
