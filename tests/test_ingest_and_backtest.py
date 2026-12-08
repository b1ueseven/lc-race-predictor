from pathlib import Path

import pytest

from racepred.db import connect, delete_source
from racepred.ingest import nrcd
from racepred.validation import backtest

FIXTURE = Path(__file__).parent / "fixtures" / "nrcd_mini"


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "results.db"
    nrcd.load(FIXTURE, path)
    return path


def test_ingest_counts_and_statuses(db):
    conn = connect(db)
    q = lambda sql, *a: conn.execute(sql, a).fetchall()
    assert q("SELECT COUNT(*) FROM result WHERE relay_leg IS NULL")[0][0] == 11
    assert q("SELECT status FROM result WHERE source_result_id = '8'")[0][0] == "dnf"
    assert q("SELECT mark FROM result WHERE source_result_id = '7'")[0][0] == pytest.approx(62.3)
    assert q("SELECT mark FROM result WHERE source_result_id = '10'")[0][0] == pytest.approx(6.45)
    assert q("SELECT event_code FROM result WHERE source_result_id = '11'")[0][0] == "xc:8000m"
    assert q("SELECT commercial_use FROM data_source WHERE source_id = 'nrcd'")[0][0] == "unconfirmed"


def test_multi_day_meet_uses_event_date_for_matching_gender(db):
    conn = connect(db)
    dates = dict(conn.execute(
        "SELECT source_result_id, event_date FROM result WHERE source_result_id IN ('4', '7')"
    ).fetchall())
    assert dates == {"4": "2025-04-13", "7": "2025-04-12"}


def test_relay_splits_with_derived_anchor_leg(db):
    conn = connect(db)
    team = conn.execute("SELECT result_id, athlete_id FROM result WHERE source_result_id = '9'").fetchone()
    assert team["athlete_id"] is None
    legs = conn.execute(
        "SELECT relay_leg, mark FROM result WHERE relay_result_id = ? ORDER BY relay_leg",
        (team["result_id"],),
    ).fetchall()
    assert [(l, pytest.approx(m)) for l, m in legs] == [(1, 52.1), (2, 53.0), (3, 51.9), (4, 53.0)]


def test_reload_is_idempotent_and_source_can_be_removed(db):
    nrcd.load(FIXTURE, db)
    conn = connect(db)
    assert conn.execute("SELECT COUNT(*) FROM result").fetchone()[0] == 15
    delete_source(conn, "nrcd")
    for table in ("result", "meet", "athlete", "team"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_backtest_uses_only_earlier_marks(db):
    cases, text = backtest.run(db)
    by_date = {(c.athlete, c.date): c for c in cases}
    assert len(cases) == 3  # same-day marks never count as history

    conn = connect(db)
    a101 = conn.execute("SELECT athlete_id FROM athlete WHERE source_athlete_id = '101'").fetchone()[0]
    a102 = conn.execute("SELECT athlete_id FROM athlete WHERE source_athlete_id = '102'").fetchone()[0]

    second = by_date[(a101, "2025-04-13")]
    assert (second.pr_400, second.recent_400, second.pr_200, second.pr_100) == (51.5, 51.5, 22.8, 11.2)
    third = by_date[(a101, "2025-05-10")]
    assert (third.pr_400, third.recent_400) == (50.9, 50.9)
    assert third.predictions["last 400"] == 50.9

    speed_only = by_date[(a102, "2025-04-12")]
    assert speed_only.pr_400 is None and speed_only.pr_200 == 27.1
    assert "last 400" not in speed_only.predictions
    assert speed_only.predictions["baseline"] == pytest.approx(27.1 * 2.371 - 2.46)  # girls conversion

    assert "# 400m baseline backtest" in text


def test_lookback_window_excludes_old_marks(db):
    # Every race in the fixture is 27+ days after the previous one.
    cases, _ = backtest.run(db, lookback_days=20)
    assert cases == []
    cases, _ = backtest.run(db, lookback_days=30)
    assert len(cases) == 3


def test_fit_report_runs_on_tiny_data(db):
    from racepred.validation import fit_400

    cases, text, _ = fit_400.run(db)
    # Too little data to fit anything: every race falls back to the baseline.
    assert all(c.predictions["fitted"] == c.predictions["baseline"] for c in cases)
    assert "# 400m fitted model v1" in text


def test_backtest_200_on_team_csv(tmp_path):
    from racepred.validation import backtest_200

    path = tmp_path / "team.csv"
    path.write_text(
        "athlete,sex,date,event,mark,hand\n"
        "A,M,2025-03-20,200,23.50,0\n"
        "A,M,2025-03-27,100,11.40,0\n"
        "A,M,2025-04-03,200,23.10,0\n"
        "A,M,2025-04-10,200,23.00,1\n"   # hand time: input only, not scored
        "A,M,2025-04-17,200,22.90,0\n"
    )
    cases = backtest_200.build_cases(backtest_200.history_from_csv(path))
    assert [c["actual"] for c in cases] == [23.10, 22.90]
    assert cases[1]["pr_200"] == 23.00 and cases[1]["recent_200"] == 23.00
    assert cases[0]["pr_100"] == 11.40


def test_backtest_100_on_team_csv(tmp_path):
    from racepred.validation import backtest_100

    path = tmp_path / "team.csv"
    path.write_text(
        "athlete,sex,date,event,mark,hand\n"
        "A,F,2025-03-20,100,12.80,0\n"
        "A,F,2025-03-27,100,12.40,1\n"   # hand time: +0.24 as an input, not scored
        "A,F,2025-04-03,200,26.00,0\n"
        "A,F,2025-04-10,100,12.70,0\n"
    )
    hist = backtest_100.history_from_csv(path)
    cases = backtest_100.build_cases(hist)
    assert [c["actual"] for c in cases] == [12.70]
    assert cases[0]["pr_100"] == pytest.approx(12.64) and cases[0]["recent_100"] == pytest.approx(12.64)
    assert cases[0]["pr_200"] == 26.00
    assert "# 100m model v1" in backtest_100.report(hist, hist)


def test_backtest_100_on_db(db):
    from racepred.validation import backtest_100

    text = backtest_100.report(backtest_100.history_from_db(connect(db)), None)
    assert "NRCD college club" in text


def test_profile_check_runs(tmp_path):
    from racepred.validation import profile_check

    path = tmp_path / "team.csv"
    path.write_text(
        "athlete,sex,date,event,mark,hand\n"
        "A,M,2024-04-01,200,23.5,0\nA,M,2024-04-08,400,54.0,0\nA,M,2024-04-15,400,53.5,0\n"
        "A,M,2025-04-01,200,23.2,0\nA,M,2025-04-08,400,52.0,0\n"
    )
    rows = profile_check.rows_from_csv(path)
    races, sex = profile_check.season_races(rows)
    bests = profile_check.season_bests(races, sex)
    assert bests[("A", 2024)]["400"] == 53.5
    assert len(profile_check.split_pairs(races, bests)) == 2
    assert "# Event profile v1" in profile_check.report([], rows)
