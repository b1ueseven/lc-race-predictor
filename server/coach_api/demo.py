"""The demo team: made-up athletes a visitor can look around before making an account.

How it stays apart from real teams:

* **Its own database.** The demo is generated from the lists below into a temporary SQLite file on each
  server, never into the app's database, so the model training export, the weekly calendar check and every
  real team's pages have nothing of it to find, and a demo visitor's requests have no connection that could
  reach a real team (db.get_db).
* **Read only.** The file is opened with writes switched off, and the login check refuses anything but
  looking (security.signed_in), with a note that sends the visitor to set up a team.
* **A real login always wins.** The demo cookie counts only when the browser has no coach login (is_demo).

Every server builds exactly the same team: the random numbers start from a fixed seed and ids are fixed.
Ids start at ID_BASE, far above any real one, so a demo link never matches a real athlete.

The demo's "today" is always the most recent DEMO_DAY (demo_today), the middle of outdoor season, so there
are races to look at whatever the time of year. While a demo request runs, coach_inputs.today_local() gives
that day (demo_mode).

The names are invented. Times come from a simple recipe (a base time per athlete, yearly and in-season
improvement, and random good and bad days), not from any real athlete.
"""

from __future__ import annotations

import json
import random
import tempfile
import threading
from contextvars import ContextVar
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from fastapi import Request
from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker

from racepred.models.baseline_400 import SPECIAL_ENDURANCE
from racepred.models.model_100 import FLY30_MULT, FLY30_OFFSET

SESSION_COOKIE = "coach_session"  # the coach login (security.py)
DEMO_COOKIE = "coach_demo"
ID_BASE = 900_000_000
DEMO_DAY = (4, 22)
TEAM_NAME = "Demo High School"
BLOCKED = "This is the demo team, so changes aren't saved. Set up your own team to keep them."

# The demo's date while a demo request is being answered; None for everyone else.
today_override: ContextVar[date | None] = ContextVar("demo_today", default=None)


def is_demo(request: Request) -> bool:
    return (request.cookies.get(DEMO_COOKIE) == "1" and not request.cookies.get(SESSION_COOKIE)
            and not request.headers.get("authorization"))


def demo_today(real: date | None = None) -> date:
    real = real or datetime.now(timezone.utc).date()
    this_year = date(real.year, *DEMO_DAY)
    return this_year if real >= this_year else date(real.year - 1, *DEMO_DAY)


async def demo_mode(request: Request) -> bool:
    """Is this a demo visitor? Also sets the demo's date for the rest of the request.

    Async on purpose: it runs in the request's own task, so the date reaches the endpoint, which a
    dependency run in a worker thread could not do.
    """
    demo = is_demo(request)
    today_override.set(demo_today() if demo else None)
    return demo


# ---- the made-up roster ------------------------------------------------------

# name, years until graduation (0 = senior), kind of runner, base time in their main event as of DEMO_DAY,
# improvement per year (share of the time; about 0 = flat), and events that run off their usual ratio (share).
Runner = tuple[str, int, str, float, float, dict[str, float]]

BOYS: list[Runner] = [
    ("Deshawn Merriwick", 0, "sprint", 10.98, .021, {"400m": .034}),
    ("Tobin Ashgrove", 1, "sprint", 11.24, .030, {}),
    ("Mateo Villaseca", 1, "sprint", 11.41, .002, {"100m": .012}),
    ("Kellan Brightwater", 2, "sprint", 11.72, .036, {}),
    ("Anders Holmquill", 3, "sprint", 12.20, .030, {}),
    ("Isaiah Thornfield", 0, "long", 49.90, .024, {"800m": .030}),
    ("Rafael Quintorro", 1, "long", 51.60, .031, {}),
    ("Jonah Pellworth", 2, "long", 53.80, .001, {"200m": .024}),
    ("Emeka Oduyale", 2, "long", 52.90, .035, {}),
    ("Silas Wrenhaven", 0, "middle", 118.4, .019, {"400m": .028}),
    ("Theo Lindqvarn", 1, "middle", 121.9, .028, {}),
    ("Marcus Delacorte-Hale", 2, "middle", 126.5, .003, {}),
    ("Owen Fairbrook", 3, "middle", 131.8, .030, {}),
    ("Caleb Stonemere", 0, "distance", 262.0, .022, {"800m": .026}),
    ("Hiro Tanabashi", 1, "distance", 268.5, .030, {}),
    ("Lucas Everdell", 1, "distance", 275.0, .002, {}),
    ("Bennett Rookwood", 2, "distance", 281.0, .034, {}),
    ("Finn Castellaw", 3, "distance", 296.0, .030, {}),
    ("Xavier Longmire-Boyd", 0, "hurdles", 15.35, .024, {}),
    ("Gideon Marsh-Okoro", 2, "hurdles", 16.60, .033, {}),
]
GIRLS: list[Runner] = [
    ("Amara Winterbourne", 0, "sprint", 12.28, .018, {}),
    ("Priya Ravensdale", 1, "sprint", 12.62, .028, {"200m": .022}),
    ("Sofia Bellarosa", 1, "sprint", 12.90, .001, {}),
    ("Tessa Kingsolver-Ray", 2, "sprint", 13.05, .031, {"400m": .036}),
    ("Noelle Hartsong", 3, "sprint", 13.60, .030, {}),
    ("Imani Fosterling", 0, "long", 57.70, .023, {}),
    ("Greta Solheimer", 1, "long", 60.10, .030, {"200m": .026}),
    ("Lucia Montefalco", 2, "long", 62.40, .002, {}),
    ("Hazel Drummondson", 3, "long", 64.90, .031, {}),
    ("Maya Okonvale", 1, "middle", 137.6, .029, {}),
    ("Elise Thackerby", 0, "middle", 140.9, .001, {"400m": .030}),
    ("Rowan Silverlake", 2, "middle", 145.2, .032, {}),
    ("Camila Restrepino", 3, "middle", 151.5, .030, {}),
    ("Annika Bergstrand", 0, "distance", 309.0, .020, {}),
    ("Josie Hawkridge", 1, "distance", 318.5, .030, {"800m": .030}),
    ("Leila Farrokhan", 2, "distance", 326.0, .003, {}),
    ("Wren Applethwaite", 2, "distance", 334.0, .034, {}),
    ("Nadia Volkhart", 3, "distance", 349.0, .030, {}),
    ("Simone Ardenwood", 0, "hurdles", 15.90, .022, {}),
    ("Kaia Moanalani", 2, "hurdles", 17.10, .031, {}),
]

# Two who joined in April, so the demo shows athletes without enough races yet: name, sex, years until graduation, and
# their one race (event, time) at the latest meet, if they've run one.
NEWCOMERS = [("Ottilie Marchbrook", "F", 3, ("400m", 68.42)), ("Cyrus Fennimoor", "M", 2, None)]

# Each kind of runner's events, main event first, as a ratio to the main event's time.
RATIOS: dict[str, dict[str, dict[str, float]]] = {
    "M": {"sprint": {"100m": 1, "200m": 2.05, "400m": 4.66},
          "long": {"400m": 1, "200m": .455, "800m": 2.37},
          "middle": {"800m": 1, "400m": .434, "1600m": 2.24},
          "distance": {"1600m": 1, "3200m": 2.17, "800m": .463, "5000m": 3.63},
          "hurdles": {"110mH": 1, "300mH": 2.68, "200m": 1.53}},
    "F": {"sprint": {"100m": 1, "200m": 2.07, "400m": 4.78},
          "long": {"400m": 1, "200m": .447, "800m": 2.42},
          "middle": {"800m": 1, "400m": .437, "1600m": 2.25},
          "distance": {"1600m": 1, "3200m": 2.17, "800m": .463, "5000m": 3.63},
          "hurdles": {"100mH": 1, "300mH": 2.98, "200m": 1.71}},
}
# How much races vary, set so the app does about as well on the demo as it does on real high school results
# (reports/public_numbers.md: average miss 2.1%, 80% in range). Tidier races would flatter it.
FORM = .008
SPRINT_SPREAD = .012
DISTANCE_SPREAD = .017
OFF_DAYS = .12

INDOOR = {"100m": ("60m", {"M": .643, "F": .642})}  # indoors the 100 is a 60
# Each is moved to the nearest Saturday, so the next meet always falls after DEMO_DAY.
OUTDOOR_MEETS = [(3, 14, "Season Opener Invite"), (3, 21, "League Meet 1"), (3, 28, "Spring Relays"),
                 (4, 4, "League Meet 2"), (4, 11, "River City Classic"), (4, 18, "League Meet 3"),
                 (4, 28, "Twilight Invite"), (5, 5, "League Finals"), (5, 16, "District Championships"),
                 (5, 23, "State Championships")]
INDOOR_MEETS = [(1, 10, "Winter Opener"), (1, 24, "Indoor Invite"), (2, 14, "Indoor Championships")]
XC_MEETS = [(9, 5, "Early Bird 5K"), (9, 19, "League XC 1"), (10, 3, "Runners Invite"), (10, 17, "League XC Finals"),
            (10, 31, "District XC")]
NEXT_MEET = "Twilight Invite"
# Tuesday practices from the second week of March, taking turns: (type, distance, reps, rest in minutes, start).
PRACTICES = {
    "sprint": [("Flying 30 test", 30, 3, 5, "Flying"), ("Special endurance", 150, 3, 8, "Standing")],
    "long": [("Special endurance", 300, 2, 12, "Standing"), ("Special endurance", 150, 3, 8, "Standing")],
    "middle": [("Goal-pace reps (300/400/600)", 400, 5, 3, "Standing"), ("Repeat 800s", 800, 3, 5, "Standing")],
}
STANDARDS = [("District Qualifier", "400m", "M", 51.80), ("District Qualifier", "1600m", "F", 321.0),
             ("State Qualifier", "100m", "F", 12.45), ("State Qualifier", "800m", "M", 118.0)]


def _saturday(year: int, month: int, day: int) -> date:
    d = date(year, month, day)
    return d + timedelta(days=(5 - d.weekday() + 3) % 7 - 3)


def _shape(d: date, end: date) -> float:
    """Where in the season a race falls: about 2.2% slower at the start, 0.8% faster by late May."""
    return -.008 + .030 * min(1.0, max(0.0, (end - d).days / 75))


def _rep_time(sex: str, r: Runner, dist: int) -> float:
    """A good hand-timed rep for this runner, in seconds: the time the sprint models expect beside their races.

    30s and 150-300s run the models' own conversions backwards (model_100, baseline_400), so a demo workout
    agrees with the races on average and moves a prediction only by how that day went.
    """
    _, _, runner, base, _, off = r
    race = lambda ev: base * RATIOS[sex][runner][ev] * (1 + off.get(ev, 0))  # noqa: E731
    if dist == 30:
        return (race("100m") - FLY30_OFFSET) / FLY30_MULT
    if dist in SPECIAL_ENDURANCE:
        mult, offset, *_ = SPECIAL_ENDURANCE[dist]
        return (race("400m") - offset) / mult
    return race("800m") * dist / 800 * (1.02 if dist == 400 else 1.10)  # race pace or a little slower


def build(db: Session, today: date) -> None:
    """Write the whole demo team as of `today` into an empty database."""
    from . import meets as M
    from . import predictions as P
    from .models import (
        Athlete, Coach, CoachFormula, CoachPick, Mark, Meet, MeetEntry, MeetRelay, Membership,
        PredictionSnapshot, Team, TeamProfile, TeamStandard, Workout,
    )
    from .seasons import school_year, season_for
    from .services import _slim

    rng = random.Random(1609)
    at = lambda d, hour=20: datetime.combine(d, time(hour), timezone.utc)  # noqa: E731
    team = Team(id=ID_BASE + 1, name=TEAM_NAME, share_for_models=False, created_at=at(today))
    coach = Coach(id=ID_BASE + 1, email="demo@example.com", name="Demo Coach", created_at=at(today))
    db.add_all([team, coach])
    db.flush()
    db.add_all([
        Membership(id=ID_BASE + 1, team_id=team.id, coach_id=coach.id, role="head"),
        TeamProfile(team_id=team.id, tagline="Made-up athletes, real predictions", updated_at=at(today)),
        *(TeamStandard(team_id=team.id, name=n, event=e, sex=s, mark=t) for n, e, s, t in STANDARDS),
        CoachFormula(team_id=team.id, name="400 From 200", target_event="400m", source_event="200m",
                     multiplier=2.0, offset=5.5, created_by=coach.id),
        CoachFormula(team_id=team.id, name="1600 From 800", target_event="1600m", source_event="800m",
                     multiplier=2.0, offset=32.0, created_by=coach.id),
    ])

    year = today.year
    planned: dict[str, Meet] = {}
    for n, (mo, day, name) in enumerate(OUTDOOR_MEETS):
        planned[name] = Meet(id=ID_BASE + 1 + n, team_id=team.id, name=name, date=_saturday(year, mo, day),
                             venue="outdoor", championship="Championships" in name, created_by=coach.id,
                             created_at=at(today))
    db.add_all(planned.values())
    db.flush()

    athletes: list[tuple[Athlete, Runner]] = []
    for sex, runners in (("M", BOYS), ("F", GIRLS)):
        for r in runners:
            first, last = r[0].split(" ", 1)
            a = Athlete(id=ID_BASE + 1 + len(athletes), team_id=team.id, first_name=first, last_name=last, sex=sex,
                        grad_year=year + r[1], external_ids={}, created_at=at(today))
            athletes.append((a, r))
    db.add_all([a for a, _ in athletes])
    db.flush()

    form: dict[tuple[int, str, int], float] = {}  # how an athlete's year in an event compares with the plan
    rows: dict[int, list[Mark]] = {a.id: [] for a, _ in athletes}

    def race(a: Athlete, r: Runner, ev: str, d: date, venue: str, meet: str, end: date, kind: str = "race") -> Mark:
        _, _, runner, base, gain, off = r
        t = base * RATIOS[a.sex][runner][ev] * (1 + off.get(ev, 0))
        years = school_year(today) - school_year(d)
        t *= (1 + gain) ** years * (1 + _shape(d, end) * (1 if gain > .01 else .45))
        t *= 1 + form.setdefault((a.id, ev, d.year), rng.gauss(0, FORM))
        t *= 1 + rng.gauss(0, SPRINT_SPREAD if t < 70 else DISTANCE_SPREAD)
        if rng.random() < OFF_DAYS:
            t *= 1 + rng.uniform(.01, .06)
        code = ev
        if venue == "indoor" and ev in INDOOR:
            code, ratio = INDOOR[ev]
            t *= ratio[a.sex]
        if venue == "indoor" and ev in ("200m", "400m"):
            t *= 1.012  # tighter turns
        if kind == "relay_split":
            t -= .7
        wind = round(rng.gauss(.4, .9), 1) if venue == "outdoor" and ev in ("100m", "200m", "100mH", "110mH") else None
        m = Mark(athlete_id=a.id, season_id=season_for(db, team.id, d, venue).id, date=d, event=code, mark=round(t, 2),
                 kind=kind, venue=venue, wind=wind if kind == "race" else None, meet=meet, source="manual",
                 entered_by=coach.id, created_at=at(d))
        rows[a.id].append(m)
        return m

    # Freshmen have only this school year, sophomores one more, and so on; two past years are plenty.
    for back in (2, 1, 0):
        y = year - back
        xc_end, in_end, out_end = date(y - 1, 11, 1), date(y, 2, 20), date(y, 5, 23)
        for a, r in athletes:
            if r[1] + back > 3:
                continue
            runner, events = r[2], [e for e in RATIOS[a.sex][r[2]] if e != "5000m"]
            if runner == "distance" or (runner == "middle" and a.id % 2):
                base = r if runner == "distance" else (r[0], r[1], "distance", r[3] * RATIOS[a.sex]["middle"]["1600m"] * 1.02, r[4], {})
                for mo, day, name in XC_MEETS:
                    if rng.random() < .9:
                        race(a, base, "5000m", _saturday(y - 1, mo, day), "xc", name, xc_end)
            if back < 2 and runner != "hurdles" and a.id % 3:
                for mo, day, name in INDOOR_MEETS:
                    if rng.random() < .85:
                        race(a, r, events[0], _saturday(y, mo, day), "indoor", name, in_end)
            for n, (mo, day, name) in enumerate(OUTDOOR_MEETS):
                d = _saturday(y, mo, day)
                if d > today or name == "State Championships" and r[1] > 0 or rng.random() < .1:
                    continue
                # The main event most weeks, with the others taking turns beside it.
                todays = [events[0]] if n % 4 != 3 else []
                todays.append(events[1 + n % (len(events) - 1)] if runner != "distance" or n == 5 else events[1])
                for ev in todays:
                    race(a, r, ev, d, "outdoor", name, out_end)
                    if back == 0:
                        db.add(MeetEntry(meet_id=planned[name].id, athlete_id=a.id, event=ev))
                if runner == "long" and n % 2 == 0:
                    race(a, r, "400m", d, "outdoor", name, out_end, "relay_split")
    db.add_all([m for a, _ in athletes for m in rows[a.id]])

    # This spring's workouts. Their own random numbers, so the races above don't depend on them.
    practice = random.Random(1610)
    logged: dict[int, list[Workout]] = {a.id: [] for a, _ in athletes}
    tuesday = date(year, 3, 9) + timedelta(days=(1 - date(year, 3, 9).weekday()) % 7)
    for week, d in enumerate(tuesday + timedelta(weeks=n) for n in range(7)):
        if d >= today:
            break
        for a, r in athletes:
            if r[2] not in PRACTICES or practice.random() < .12:
                continue
            kind, dist, reps, rest, start = PRACTICES[r[2]][week % 2]
            best = _rep_time(a.sex, r, dist) * (1 + _shape(d, date(year, 5, 23))) * (1 + practice.gauss(0, .008))
            places = 2 if dist < 400 else 1
            times = [round(best * (1 + abs(practice.gauss(0, .012)) * (n > 0)), places) for n in range(reps)]
            logged[a.id].append(Workout(
                athlete_id=a.id, season_id=season_for(db, team.id, d, "outdoor").id, date=d, workout_type=kind,
                distance_m=dist, rep_times=times, rest_min=rest, timing="Hand", start=start, source="manual",
                entered_by=coach.id, created_at=at(d)))
    db.add_all([w for a, _ in athletes for w in logged[a.id]])

    # The next meet: everyone in their main event, plus relays.
    nxt = planned[NEXT_MEET]
    for a, r in athletes:
        db.add(MeetEntry(meet_id=nxt.id, athlete_id=a.id, event=next(iter(RATIOS[a.sex][r[2]]))))
    for sex in ("F", "M"):
        for relay, runner in (("4x100", "sprint"), ("4x400", "long")):
            legs = [a.id for a, r in athletes if a.sex == sex and r[2] == runner][:4]
            db.add(MeetRelay(meet_id=nxt.id, relay=relay, sex=sex, squad="A", legs=legs,
                             running_start=M.RUNNING_START[relay]))

    # The newcomers come last and use no random numbers, so nothing above depends on them.
    latest = max((m for m in planned.values() if m.date <= today), key=lambda m: m.date)
    for n, (name, sex, years, ran) in enumerate(NEWCOMERS):
        first, last = name.split(" ", 1)
        a = Athlete(id=ID_BASE + 1 + len(athletes) + n, team_id=team.id, first_name=first, last_name=last, sex=sex,
                    grad_year=year + years, external_ids={}, created_at=at(today))
        db.add(a)
        db.flush()
        if ran:
            ev, t = ran
            db.add_all([MeetEntry(meet_id=latest.id, athlete_id=a.id, event=ev),
                        Mark(athlete_id=a.id, season_id=season_for(db, team.id, latest.date, "outdoor").id,
                             date=latest.date, event=ev, mark=t, kind="race", venue="outdoor", meet=latest.name,
                             source="manual", entered_by=coach.id, created_at=at(latest.date))])

    # What the app said after each meet this season, saved then, so the next races can be checked against it.
    past = sorted({m.date for m in planned.values() if m.date <= today})
    for a, r in athletes:
        marks = [P.MarkIn(m.date, m.event, m.mark, m.kind, m.venue, m.hand_timed, m.wind, m.season_id)
                 for m in rows[a.id]]
        workouts = [P.WorkoutIn(w.date, w.workout_type, w.distance_m, w.rep_times) for w in logged[a.id]]
        said: dict = {}
        for d in past:
            before = [m for m in marks if m.date <= d]
            if not any(m.date == d for m in before):
                continue
            said = _slim(P.predict_all(before, [w for w in workouts if w.date <= d], a.sex, d))
            db.add(PredictionSnapshot(athlete_id=a.id, season_id=season_for(db, team.id, d).id, as_of=d,
                                      created_at=at(d, 21), trigger="race", model_version=P.model_version(), payload=said))
        # A few of the coach's own predictions, for the last meet and the next one.
        main = next(iter(RATIOS[a.sex][r[2]]))
        if r[1] <= 1 and main in said.get("predictions", {}):
            guess = said["predictions"][main][0]
            for d, name in ((past[-1], None), (nxt.date, nxt.name)):
                meet = name or next(m.name for m in planned.values() if m.date == d)
                db.add(CoachPick(athlete_id=a.id, event=main, race_date=d, meet=meet, entered_by=coach.id,
                                 mark=round(guess * (1 + rng.uniform(-.012, .008)), 1),
                                 created_at=at(d - timedelta(days=3)), updated_at=at(d - timedelta(days=3))))
    # Every season a page might look for has to exist already: the demo can't add one later.
    season_for(db, team.id, today)
    db.commit()


# ---- the demo's own database ---------------------------------------------------

_lock = threading.Lock()
_sessions: dict[date, sessionmaker] = {}


def _make(today: date) -> sessionmaker:
    from .db import init_db, make_engine
    path = Path(tempfile.mkdtemp(prefix="coach-demo-")) / "demo.db"
    writer = make_engine(f"sqlite:///{path}")
    init_db(writer)
    with sessionmaker(bind=writer, autoflush=False, expire_on_commit=False)() as db:
        build(db, today)
    writer.dispose()
    reader = make_engine(f"sqlite:///{path}")

    @event.listens_for(reader, "connect")
    def _read_only(conn, _):
        conn.execute("PRAGMA query_only=ON")

    return sessionmaker(bind=reader, autoflush=False, expire_on_commit=False)


def open_session() -> Session:
    """A read-only session on the demo database, built the first time this server needs it."""
    today = demo_today()
    if today not in _sessions:
        with _lock:
            if today not in _sessions:
                _sessions[today] = _make(today)
    return _sessions[today]()


# ---- the front page's examples ---------------------------------------------------

SAMPLE_CHART = ("Maya Okonvale", "800m")
SAMPLE_GAP = "Tessa Kingsolver-Ray"
SAMPLE_ENTRIES = ("800m", "M")


def sample(today: date) -> dict:
    """The demo team's numbers shown on the public front page, exactly as the app works them out."""
    from . import meets as M
    from . import progress as PG
    from . import team_home as H
    from .models import Athlete, Meet, Season, Mark
    from .seasons import label
    from .services import engine_inputs, predict_athlete

    today_override.set(today)
    with _make(today)() as db:
        team_id = ID_BASE + 1
        by_name = {a.name: a for a in db.scalars(select(Athlete)).all()}
        home = H.home(db, team_id, today)
        a = by_name[SAMPLE_CHART[0]]
        marks, workouts = engine_inputs(db, a.id)
        own = db.scalars(select(Mark).where(Mark.athlete_id == a.id)).all()
        seasons = {s.id: (label(s), s.kind, s.start_date) for s in db.scalars(select(Season)).all()}
        chart = PG.build(own, marks, workouts, a.sex, seasons, today)
        meet = db.scalar(select(Meet).where(Meet.name == NEXT_MEET))
        plan = M.Planner(db, meet, list(by_name.values()), today)
        keep = ("name", "predicted", "range_low", "range_high", "season_best")
        return {
            "chart": {"name": a.name, "event": next(e for e in chart["events"] if e["event"] == SAMPLE_CHART[1])},
            "improving": home["improving"][1:5], "flat": home["flat"][:3], "declining": home["declining"][:3],
            "gap": {"name": SAMPLE_GAP, "profile": predict_athlete(db, by_name[SAMPLE_GAP], today)["profile"]},
            "entries": {"meet": meet.name, "date": meet.date, "event": SAMPLE_ENTRIES[0], "sex": SAMPLE_ENTRIES[1],
                        "rows": [{k: r[k] for k in keep} for r in M.candidates(plan, *SAMPLE_ENTRIES)[:5]]},
        }


if __name__ == "__main__":  # from server/: PYTHONPATH=..:. python -m coach_api.demo > ../web/lib/front-sample.json
    from coach_api.demo import demo_today as day, sample as numbers  # the module the rest of the app imports
    print(json.dumps(numbers(day()), default=str, indent=1))
