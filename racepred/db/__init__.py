"""Results database helpers (SQLite for now)."""

from __future__ import annotations

import re
import sqlite3
from importlib import resources
from pathlib import Path

# Canonical events: code -> (name, discipline, distance_m, unit)
EVENTS = {
    "55m": ("55m", "sprint", 55, "s"),
    "60m": ("60m", "sprint", 60, "s"),
    "100m": ("100m", "sprint", 100, "s"),
    "150m": ("150m", "sprint", 150, "s"),
    "200m": ("200m", "sprint", 200, "s"),
    "300m": ("300m", "sprint", 300, "s"),
    "400m": ("400m", "sprint", 400, "s"),
    "500m": ("500m", "middle", 500, "s"),
    "600m": ("600m", "middle", 600, "s"),
    "800m": ("800m", "middle", 800, "s"),
    "1000m": ("1000m", "middle", 1000, "s"),
    "1500m": ("1500m", "middle", 1500, "s"),
    "1600m": ("1600m", "middle", 1600, "s"),
    "mile": ("Mile", "middle", 1609.344, "s"),
    "3000m": ("3000m", "distance", 3000, "s"),
    "3200m": ("3200m", "distance", 3200, "s"),
    "2mile": ("2 Mile", "distance", 3218.688, "s"),
    "5000m": ("5000m", "distance", 5000, "s"),
    "10000m": ("10000m", "distance", 10000, "s"),
    "2000mSC": ("2000m Steeplechase", "steeple", 2000, "s"),
    "3000mSC": ("3000m Steeplechase", "steeple", 3000, "s"),
    "55mH": ("55m Hurdles", "hurdles", 55, "s"),
    "60mH": ("60m Hurdles", "hurdles", 60, "s"),
    "100mH": ("100m Hurdles", "hurdles", 100, "s"),
    "110mH": ("110m Hurdles", "hurdles", 110, "s"),
    "300mH": ("300m Hurdles", "hurdles", 300, "s"),
    "400mH": ("400m Hurdles", "hurdles", 400, "s"),
    "4x100m": ("4x100m", "relay", 400, "s"),
    "4x200m": ("4x200m", "relay", 800, "s"),
    "4x220y": ("4x220yd", "relay", 804.672, "s"),
    "4x400m": ("4x400m", "relay", 1600, "s"),
    "4x440y": ("4x440yd", "relay", 1609.344, "s"),
    "4x800m": ("4x800m", "relay", 3200, "s"),
    "4x1600m": ("4x1600m", "relay", 6400, "s"),
    "SMR": ("Sprint Medley Relay", "relay", None, "s"),
    "DMR": ("Distance Medley Relay", "relay", 4000, "s"),
    "swedish": ("Swedish Relay", "relay", 1000, "s"),
    "LJ": ("Long Jump", "jump", None, "m"),
    "TJ": ("Triple Jump", "jump", None, "m"),
    "HJ": ("High Jump", "jump", None, "m"),
    "PV": ("Pole Vault", "jump", None, "m"),
    "SP": ("Shot Put", "throw", None, "m"),
    "DT": ("Discus", "throw", None, "m"),
    "HT": ("Hammer Throw", "throw", None, "m"),
    "WT": ("Weight Throw", "throw", None, "m"),
    "JT": ("Javelin Throw", "throw", None, "m"),
    "6000m": ("6000m", "distance", 6000, "s"),
    "7000m": ("7000m", "distance", 7000, "s"),
    "8000m": ("8000m", "distance", 8000, "s"),
    "4000m": ("4000m", "distance", 4000, "s"),
    "4200m": ("4200m", "distance", 4200, "s"),
    "4mile": ("4 Mile", "distance", 6437.376, "s"),
    "5mile": ("5 Mile", "distance", 8046.72, "s"),
    "10mile": ("10 Mile", "distance", 16093.44, "s"),
    "14mile": ("14 Mile", "distance", 22530.816, "s"),
    "half": ("Half Marathon", "distance", 21097.5, "s"),
    "marathon": ("Marathon", "distance", 42195, "s"),
}


def venue_event_code(base_code: str, venue_type: str) -> str:
    """Event code for a race at a venue type.

    Track events keep their code. Cross country and road races get a
    prefix ("xc:8000m", "road:5000m") because an 8k on grass is not
    comparable with 8000m on a track.
    """
    if venue_type in ("xc", "road"):
        return f"{venue_type}:{base_code}"
    return base_code


def ensure_event(conn: sqlite3.Connection, code: str) -> None:
    """Make sure an event code (including xc:/road: variants) exists."""
    venue, _, base = code.rpartition(":")
    if base in EVENTS:
        name, discipline, distance, unit = EVENTS[base]
    else:  # cross country courses come in any length: "2.5mile", "4500m"
        m = re.fullmatch(r"(\d+(?:\.\d+)?)(mile|m)", base)
        if not m:
            raise KeyError(base)
        x = float(m[1])
        distance = x * 1609.344 if m[2] == "mile" else x
        name = f"{m[1]} Mile" if m[2] == "mile" else f"{m[1]}m"
        discipline, unit = "distance", "s"
    if venue == "xc":
        name, discipline = f"{name} XC", "xc"
    elif venue == "road":
        name, discipline = f"{name} Road", "road"
    conn.execute(
        "INSERT INTO event (event_code, name, discipline, distance_m, unit) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT (event_code) DO NOTHING",
        (code, name, discipline, distance, unit),
    )


def connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create tables if missing and load the event catalogue."""
    schema = resources.files(__package__).joinpath("schema.sql").read_text()
    conn.executescript(schema)
    conn.executemany(
        "INSERT INTO event (event_code, name, discipline, distance_m, unit) "
        "VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT (event_code) DO UPDATE SET name = excluded.name, "
        "discipline = excluded.discipline, distance_m = excluded.distance_m, "
        "unit = excluded.unit",
        [(code, *spec) for code, spec in EVENTS.items()],
    )
    conn.commit()


def delete_source(conn: sqlite3.Connection, source_id: str) -> None:
    """Remove every row that came from one data source."""
    # Splits reference team rows, so clear them first.
    conn.execute(
        "DELETE FROM result WHERE source_id = ? AND relay_result_id IS NOT NULL", (source_id,)
    )
    for table in ("result", "meet", "athlete", "team"):
        conn.execute(f"DELETE FROM {table} WHERE source_id = ?", (source_id,))
    conn.commit()
