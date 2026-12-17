import datetime as dt
import shutil
import sqlite3
from pathlib import Path

import pytest

from racepred.ingest import athletic_season as at

FIX = Path(__file__).parent / "fixtures" / "athletic_seasons"


def test_label_line_and_file_name():
    assert at.parse_label("Team: Mead | Season: 2025 | Girls") == ("Mead", 2025, "F")
    assert at.parse_label("2025 Event Progress", "Mead_2024_Boys") == ("Mead", 2024, "M")
    assert at.parse_label("2025 Event Progress", "Boys Lake Stevens Event Progress") == ("Lake Stevens", None, "M")
    assert at.parse_label("x", "Lake Stevens Girls") == ("Lake Stevens", None, "F")
    assert at.parse_label("Team: Mead | Girls") == ("Mead", None, "F")
    with pytest.raises(at.LabelError):
        at.parse_label("100 Meters", "notes")


def test_parse_page_keeps_running_events_only():
    page = at.parse_page((FIX / "a.txt").read_text())
    assert (page.team, page.year, page.sex) == ("Example Valley HS", 2025, "M")
    used = {s.event: s for s in page.used}
    assert set(used) == {"100m", "200m", "1600m"}
    hundred = {a.name: a for a in used["100m"].athletes}
    assert [m for m, _ in hundred["Alex Sample"].marks] == [11.90, 11.71, 11.52]
    assert hundred["Alex Sample"].grade == 11
    assert hundred["Jordan DK Testcase"].marks[1] == (11.80, "h")
    assert [m for m, _ in hundred["Casey Newname"].marks] == [13.10]  # DNF dropped
    assert used["1600m"].athletes[0].marks[-1] == (280.10, "")
    reasons = {s.header: s.skip_reason for s in page.sections if s.skip_reason}
    assert reasons["100 Meters Unified"] == "adaptive division"
    assert reasons["400 Meters Relay Split"] == "relay split"
    assert reasons["4x100 Relay"] == "relay team"
    assert reasons["Shot Put - 12lb"] == "field event"
    assert not page.warnings


def test_dates_keep_order_inside_season():
    days = at.estimated_dates(2025, 3)
    assert days == sorted(days) and days[0].month == 3 and days[-1].month == 5


def test_names_normalise_and_hash_links_across_seasons():
    salt = b"x" * 32
    assert at.normalise_name("Alex  Sample Jr.") == at.normalise_name("alex sample")
    assert at.normalise_team("Example Valley HS") == at.normalise_team("Example Valley")
    k1 = at.athlete_key(salt, "Example Valley HS", "Alex Sample")
    assert k1 == at.athlete_key(salt, "Example Valley", "Alex  Sample Jr.")
    assert k1 != at.athlete_key(b"y" * 32, "Example Valley", "Alex Sample")
    assert "alex" not in k1


def test_load_is_deidentified_tagged_and_rebuildable(tmp_path):
    raw = tmp_path / "raw"
    shutil.copytree(FIX, raw)
    db = tmp_path / "hs.db"
    out = at.load(raw, db)
    assert (tmp_path / "salt.txt").exists()
    out = at.load(raw, db)  # second run replaces, never doubles
    conn = sqlite3.connect(db)
    n = conn.execute("SELECT count(*) FROM result").fetchone()[0]
    assert n == len(out["rows"]) == 3 + 2 + 1 + 2 + 2 + 2 + 2
    assert conn.execute("SELECT commercial_use FROM data_source").fetchone()[0] == "unconfirmed"
    assert conn.execute("SELECT count(DISTINCT source_id) FROM result").fetchone()[0] == 1
    dump = "\n".join(conn.iterdump()).lower()
    for name in ("sample", "testcase", "newname", "mock", "example valley"):
        assert name not in dump
    # Alex is one athlete across both seasons, 2026 races dated after 2025
    seasons = conn.execute(
        "SELECT a.athlete_id, count(DISTINCT substr(r.event_date,1,4)) FROM result r "
        "JOIN athlete a USING (athlete_id) GROUP BY a.athlete_id HAVING count(DISTINCT substr(r.event_date,1,4)) > 1"
    ).fetchall()
    assert len(seasons) == 1
    assert conn.execute("SELECT count(*) FROM result WHERE timing = 'hand'").fetchone()[0] == 1
    assert at.grade_conflicts(out["rows"]) == 0


def test_multi_season_file_splits_on_headers():
    text = ("2025 Event Progress\n Mens\n100 Meters\nAge\tGr\tAthlete\tPB\tSB\n"
            "2\t12\tAlex Sample\t11.20\t11.20\n11.40\n12.04c\n"
            "2024 Event Progress\n100 Meters\nAge\tGr\tAthlete\tPB\tSB\n"
            "1\t11\tAlex Sample\t11.50\t11.50\n11.50\n")
    pages = at.parse_file(text, "Boys Example Valley Event Progress")
    assert [(p.team, p.year, p.sex) for p in pages] == [("Example Valley", 2025, "M"), ("Example Valley", 2024, "M")]
    a = pages[0].used[0].athletes[0]
    assert a.grade == 12 and a.marks == [(11.40, ""), (12.04, "c")]


def test_duplicate_season_and_page_noise(tmp_path):
    season = ("2024 Event Progress\n Mens\n Womens\n100 Meters\nAge\tGr\tAthlete\tPB\tSB\n"
              "10\tAlex Sample\t11.50\t11.50\n11.60\n11.50\n")
    noise = ("Athletic.net\n-\nSearch\n+Post\nTrack & Field\n4A\nDistrict 1\nExample Valley\n"
             "938 Followers\nHome\nTraining Log\nHeptathlon\nMeets\nKey\nSB Season Best\n"
             "Live Webcast - Example Invite 2026\n")
    (tmp_path / "Boys Example Valley event progress.txt").write_text(season + noise + season + noise)
    pages, problems = at.read_raw(tmp_path)
    assert len(pages) == 1 and pages[0].year == 2024
    assert pages[0].used[0].athletes[0].marks == [(11.60, ""), (11.50, "")]
    assert any("appears twice" in p for p in problems)


def test_meet_list_sets_the_season_window():
    text = ("Athletic.net\nSearch\n2025 Event Progress\n100 Meters\nAge\tGr\tAthlete\tPB\tSB\n"
            "10\tAlex Sample\t11.50\t11.50\n11.60\n11.50\n2 Miles\nAge\tGr\tAthlete\tPB\tSB\n"
            "10\tAlex Sample\t10:01.00\t10:01.00\n10:01.00\n"
            "Meets\n3/19\tExample @ Somewhere\n4/4\tSome Invite\n5/30\tState\nKey\nSB Season Best\n")
    page = at.parse_page(text, "Boys Example Valley event progress")
    assert page.window == (dt.date(2025, 3, 19), dt.date(2025, 5, 30))
    assert {s.event for s in page.used} == {"100m", "2mile"}
    days = at.estimated_dates(2025, 2, page.window)
    assert days[0] > dt.date(2025, 3, 19) and days[-1] < dt.date(2025, 5, 30)


def test_outdoor_headers_indoor_dropped_and_short_file_names():
    assert at.parse_label("x", "girls kamiakin progress") == ("kamiakin", None, "F")
    text = (" 2026 Outdoor Event Progress\n100 Meters\nAge\tGr\tAthlete\tPB\tSB\n"
            "5\t10\tAlex Sample\t12.50\t12.50\n12.50\n"
            " 2026 Indoor Event Progress\n60 Meters\nAge\tGr\tAthlete\tPB\tSB\n"
            "10\tAlex Sample\t8.00\t8.00\n8.00\n")
    pages = at.parse_file(text, "girls example progress")
    assert [(p.year, p.team) for p in pages] == [(2026, "example")]
    assert pages[0].used[0].athletes[0].grade == 10


def test_xc_results_grid(tmp_path):
    import datetime as dt
    from racepred.ingest.athletic_xc import parse_grid_file
    from racepred.ingest.athletic_season import load

    src = Path(__file__).parent / "fixtures" / "athletic_xc" / "Boys Example Valley XC.txt"
    (page,) = parse_grid_file(src.read_text(), "Example Valley", "M")
    assert page.year == 2025 and len(page.meets) == 3 and page.warnings == []
    a, b = page.runners
    assert a.grade == 11 and a.cells == [(0, 1045.5, "5000m"), (2, 1052.9, "5000m")]
    # wrapped row: the cell at the wrap is repeated on the next line and counted once
    assert b.grade == 10 and b.cells == [(1, 1201.0, "2.5mile"), (2, 1180.2, "5000m")]

    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / src.name).write_text(src.read_text())
    res = load(raw, tmp_path / "x.db", tmp_path / "salt.txt")
    xc = [r for r in res["rows"] if r.venue == "xc"]
    assert len(xc) == 4 and xc[0].date == dt.date(2025, 9, 6) and xc[0].event == "xc:5000m"
    assert not any("Testrunner" in r.athlete for r in xc)


def test_xc_season_bests_both_sexes():
    from racepred.ingest.athletic_xc import parse_bests_file

    src = Path(__file__).parent / "fixtures" / "athletic_xc" / "Example Valley XC.txt"
    pages = {(p.year, p.sex): p for p in parse_bests_file(src.read_text(), "Example Valley")}
    assert set(pages) == {(2025, "M"), (2025, "F")}
    (boy,) = pages[(2025, "M")].runners
    assert boy.grade == 12 and sorted(e for *_, e in boy.cells) == ["2mile", "5000m"]
    (girl,) = pages[(2025, "F")].runners
    assert girl.grade == 10 and girl.cells[0][1:] == (1142.4, "5000m")
    assert pages[(2025, "F")].meets[0][0].isoformat() == "2025-09-12"
