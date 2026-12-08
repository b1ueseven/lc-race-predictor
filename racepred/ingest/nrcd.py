"""Load the National Running Club Database (NRCD) export into the results DB.

NRCD is collegiate club running, 2003-2026, anonymised (no names).
Source: https://zenodo.org/records/17917357

Licence: the datasheet says CC BY 4.0, but the README says "provided for
research and analysis purposes only". Until the authors confirm commercial
use is fine, it is loaded with commercial_use = 'unconfirmed' and should be
used for model research and validation only, not shipped in the product.

Usage:
    python -m racepred.ingest.nrcd --src /path/to/nrcd --db data/results.db
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
from pathlib import Path

from racepred.db import EVENTS, connect, delete_source, ensure_event, init_db, venue_event_code
from racepred.marks import NON_MARK_STATUSES, parse_distance, parse_time

SOURCE_ID = "nrcd"
SOURCE = {
    "source_id": SOURCE_ID,
    "name": "National Running Club Database v2.1.0",
    "licence": "CC BY 4.0 (datasheet); README says research purposes only",
    "commercial_use": "unconfirmed",
    "url": "https://zenodo.org/records/17917357",
    "notes": (
        "Cite: Karr et al., NRCD: An Open Database of Collegiate Running with "
        "Unified Performance Standardization, arXiv:2608.14776. Collegiate club "
        "athletes, not high school. Timing method not recorded."
    ),
}

VENUE_BY_SPORT = {"1": "xc", "2": "indoor", "3": "outdoor", "4": "road"}

# NRCD event_name -> canonical base event code.
EVENT_MAP = {
    "55m": "55m", "60m": "60m", "100m": "100m", "200m": "200m", "300m": "300m",
    "400m": "400m", "500m": "500m", "600m": "600m", "800m": "800m",
    "1000m": "1000m", "1500m": "1500m", "1600m": "1600m", "Mile": "mile",
    "3000m": "3000m", "3200m": "3200m", "2 Mile": "2mile", "5000m": "5000m",
    "10000m": "10000m", "2000m Steeplechase": "2000mSC",
    "3000m Steeplechase": "3000mSC", "4x100m": "4x100m", "4x200m": "4x200m",
    "4x220yd": "4x220y", "4x400m": "4x400m", "4x440yd": "4x440y",
    "4x800m": "4x800m", "4x1600m": "4x1600m", "SMR": "SMR", "DMR": "DMR",
    "Swedish Relay": "swedish", "55m Hurdles": "55mH", "60m Hurdles": "60mH",
    "100m Hurdles": "100mH", "110m Hurdles": "110mH", "300m Hurdles": "300mH",
    "400m Hurdles": "400mH", "Long Jump": "LJ", "Triple Jump": "TJ",
    "High Jump": "HJ", "Shot Put": "SP", "Discus": "DT", "Hammer Throw": "HT",
    "Weight Throw": "WT", "Javelin Throw": "JT", "Pole Vault": "PV",
    "6000m": "6000m", "8000m": "8000m", "4 Mile": "4mile", "5 Mile": "5mile",
    "Half Marathon": "half", "Marathon": "marathon", "10 Mile": "10mile",
    "4000m": "4000m", "7000m": "7000m", "14 Mile": "14mile", "4200m": "4200m",
}

FIELD_EVENTS = {"LJ", "TJ", "HJ", "PV", "SP", "DT", "HT", "WT", "JT"}


def _read(src: Path, name: str):
    with open(src / name, newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def _float(text: str | None) -> float | None:
    try:
        return float(text) if text not in (None, "") else None
    except ValueError:
        return None


def _parse_mark(raw: str, base_code: str) -> tuple[float | None, str]:
    """Return (mark, status) for a raw NRCD result string."""
    text = (raw or "").strip()
    if text.upper() in NON_MARK_STATUSES:
        status = text.lower()
        return None, status if status in ("dnf", "dns", "dq", "nm") else "invalid"
    try:
        mark = parse_distance(text) if base_code in FIELD_EVENTS else parse_time(text)
    except ValueError:
        return None, "invalid"
    return (mark, "ok") if mark is not None else (None, "invalid")


def load(src: Path, db_path: Path) -> dict[str, int]:
    """Replace all NRCD rows in the database with the export in `src`."""
    conn = connect(db_path)
    init_db(conn)
    delete_source(conn, SOURCE_ID)
    conn.execute(
        "INSERT INTO data_source (source_id, name, licence, commercial_use, url, notes, loaded_at) "
        "VALUES (:source_id, :name, :licence, :commercial_use, :url, :notes, :loaded_at) "
        "ON CONFLICT (source_id) DO UPDATE SET name = excluded.name, licence = excluded.licence, "
        "commercial_use = excluded.commercial_use, url = excluded.url, notes = excluded.notes, "
        "loaded_at = excluded.loaded_at",
        {**SOURCE, "loaded_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")},
    )

    events = {r["running_event_id"]: EVENT_MAP[r["event_name"]] for r in _read(src, "running_event.csv")}

    team_ids = {}
    for r in _read(src, "team.csv"):
        cur = conn.execute(
            "INSERT INTO team (source_id, source_team_id, name, level, city, state) "
            "VALUES (?, ?, ?, 'club', ?, ?)",
            (SOURCE_ID, r["team_id"], r["team_name"], r["city"] or None, r["state"] or None),
        )
        team_ids[r["team_id"]] = cur.lastrowid

    athlete_ids, athlete_sex = {}, {}
    for r in _read(src, "athlete.csv"):
        sex = r["gender"] if r["gender"] in ("M", "F") else None
        cur = conn.execute(
            "INSERT INTO athlete (source_id, source_athlete_id, sex) VALUES (?, ?, ?)",
            (SOURCE_ID, r["athlete_id"], sex),
        )
        athlete_ids[r["athlete_id"]] = cur.lastrowid
        athlete_sex[r["athlete_id"]] = r["gender"]

    meets = {}
    for r in _read(src, "meet.csv"):
        venue = VENUE_BY_SPORT[r["sport_id"]]
        cur = conn.execute(
            "INSERT INTO meet (source_id, source_meet_id, name, start_date, end_date, "
            "venue_type, city, state, altitude_m) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (SOURCE_ID, r["meet_id"], r["meet_name"], r["start_date"], r["end_date"] or None,
             venue, r["meet_city"] or None, r["meet_state"] or None, _float(r["altitude"])),
        )
        meets[r["meet_id"]] = (cur.lastrowid, venue, r["start_date"])

    # Day of the event within multi-day meets, where NRCD records it.
    # Men's and women's races can be on different days, so key by gender too.
    event_dates = {}
    for r in _read(src, "course_details.csv"):
        if r["date_of_event"]:
            event_dates[(r["meet_id"], r["running_event_id"], r["gender"])] = r["date_of_event"]

    counts = {"results": 0, "relay_splits": 0, "invalid": 0}
    for r in _read(src, "result.csv"):
        meet_id, venue, start_date = meets[r["meet_id"]]
        base = events[r["running_event_id"]]
        code = venue_event_code(base, venue)
        ensure_event(conn, code)
        mark, status = _parse_mark(r["result_time"], base)
        if status == "invalid":
            counts["invalid"] += 1
        is_relay = EVENTS[base][1] == "relay"
        team_id = team_ids.get(r["team_id"])
        gender = athlete_sex.get(r["athlete_id"], "")
        event_date = event_dates.get((r["meet_id"], r["running_event_id"], gender), start_date)
        cur = conn.execute(
            "INSERT INTO result (source_id, source_result_id, athlete_id, team_id, meet_id, "
            "event_code, event_date, round, mark, raw_mark, status, wind_mps, grade) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (SOURCE_ID, r["result_id"], None if is_relay else athlete_ids.get(r["athlete_id"]),
             team_id, meet_id, code, event_date, r["event_type"] or None, mark,
             r["result_time"], status, _float(r["wind"]), None if is_relay else (r["grade"] or None)),
        )
        counts["results"] += 1
        if is_relay:
            counts["relay_splits"] += _load_relay_splits(conn, r, cur.lastrowid, athlete_ids,
                                                         team_id, meet_id, code, event_date, mark)

    conn.commit()
    conn.close()
    return counts


def _load_relay_splits(conn, r, team_row_id, athlete_ids, team_id, meet_id, code,
                       event_date, team_mark) -> int:
    """Store known leg splits. NRCD gives legs 1-3; leg 4 is derived if all are known."""
    legs = [
        (1, r["athlete_id"], r["relay_split"]),
        (2, r["athlete_id_2"], r["relay_split_2"]),
        (3, r["athlete_id_3"], r["relay_split_3"]),
    ]
    splits = {}
    for leg, aid, raw in legs:
        try:
            splits[leg] = (aid, parse_time(raw), raw)
        except ValueError:
            continue
    if len(splits) == 3 and all(v[1] for v in splits.values()) and team_mark and r["athlete_id_4"]:
        leg4 = team_mark - sum(v[1] for v in splits.values())
        if leg4 > 0:
            splits[4] = (r["athlete_id_4"], round(leg4, 2), None)
    n = 0
    for leg, (aid, mark, raw) in splits.items():
        if mark is None:
            continue
        conn.execute(
            "INSERT INTO result (source_id, source_result_id, athlete_id, team_id, meet_id, "
            "event_code, event_date, mark, raw_mark, status, relay_leg, relay_result_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'ok', ?, ?)",
            (SOURCE_ID, f"{r['result_id']}:leg{leg}", athlete_ids.get(aid), team_id, meet_id,
             code, event_date, mark, raw, leg, team_row_id),
        )
        n += 1
    return n


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--src", type=Path, required=True, help="Folder with the NRCD CSVs")
    parser.add_argument("--db", type=Path, default=Path("data/results.db"))
    args = parser.parse_args(argv)
    args.db.parent.mkdir(parents=True, exist_ok=True)
    counts = load(args.src, args.db)
    print(f"Loaded NRCD into {args.db}: {counts}")


if __name__ == "__main__":
    main()
