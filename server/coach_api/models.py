"""Database tables.

Everything an athlete owns (marks, workouts, mileage, prediction snapshots)
belongs to one team and is deleted with the athlete. Coaches only ever see
their own team's rows: every query in the routers filters by team_id.
Model training uses every contributing team's rows
(live_models.py, training.py); that never goes back to another team's screens.

Results feed readiness: a mark records where it came from (`source`:
"manual", "import", or "feed:<provider>") and the provider's own id for
it (`source_ref`), unique per source, so a licensed results feed can be
re-run without creating duplicates. Athletes carry `external_ids`
({provider: athlete id}) for matching feed results to the roster.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON, BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    # Contribute this team's marks and workouts, without names, to model training (training.py).
    share_for_models: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Coach(Base):
    __tablename__ = "coaches"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str | None] = mapped_column(String(300))  # None in Supabase auth mode
    auth_subject: Mapped[str | None] = mapped_column(String(200), unique=True)  # Supabase user id
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CoachSettings(Base):
    """Per-coach preferences that follow the coach to any device (for now, the app's theme)."""
    __tablename__ = "coach_settings"
    coach_id: Mapped[int] = mapped_column(ForeignKey("coaches.id", ondelete="CASCADE"), primary_key=True)
    theme: Mapped[str | None] = mapped_column(Text)  # JSON: {"accent": "#6366f1", "mode": "system"}
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CoachSecurity(Base):
    """Password state for one coach. No row: never changed, not temporary.

    session_version goes up with every new password; login tokens carry the
    version they were made with, so older ones stop working. Its own table,
    so start-up table creation adds it without changing `coaches`.
    """
    __tablename__ = "coach_security"
    coach_id: Mapped[int] = mapped_column(ForeignKey("coaches.id", ondelete="CASCADE"), primary_key=True)
    session_version: Mapped[int] = mapped_column(Integer, default=0)
    # Set by a head coach: the coach has to choose their own before using the app.
    temporary: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LoginTry(Base):
    """Password tries in the current window (login_limit.py). Kept in the database
    because the server runs as many short-lived instances that share no memory."""
    __tablename__ = "login_tries"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)  # keyed hash, never the email itself
    tries: Mapped[int] = mapped_column(Integer)
    started: Mapped[int] = mapped_column(BigInteger, index=True)  # Unix seconds


class TeamProfile(Base):
    """The team home page's look: banner photo, logo, and a short line under the team name.

    Images are kept in the database (Vercel has no lasting disk), already
    resized by the browser, and loaded only when an image is requested
    (deferred), never with the home page data. Its own table, so the
    start-up table creation adds it without changing `teams`.
    """
    __tablename__ = "team_profiles"
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    tagline: Mapped[str | None] = mapped_column(String(120))
    location: Mapped[str | None] = mapped_column(String(120))
    banner: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    banner_type: Mapped[str | None] = mapped_column(String(30))
    banner_position: Mapped[int] = mapped_column(Integer, default=50)  # 0 top - 100 bottom: which part of the photo shows
    logo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    logo_type: Mapped[str | None] = mapped_column(String(30))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TeamBannerView(Base):
    """How the banner photo sits in its frame: a focal point and a zoom.

    x and y (0-100) are the point of the photo that stays in view at every
    screen width; zoom 1 fills the banner, up to 3 is closer in. y mirrors
    team_profiles.banner_position. Its own table so the start-up table
    creation adds it without changing team_profiles.
    """
    __tablename__ = "team_banner_view"
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    x: Mapped[float] = mapped_column(Float, default=50.0)
    y: Mapped[float] = mapped_column(Float, default=50.0)
    zoom: Mapped[float] = mapped_column(Float, default=1.0)


class TeamStandard(Base):
    """A qualifying or goal mark the team tracks on its home page, e.g. "District Qualifier" 800m 2:02.00 boys."""
    __tablename__ = "team_standards"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    event: Mapped[str] = mapped_column(String(20))
    sex: Mapped[str | None] = mapped_column(String(1))  # None: boys and girls
    mark: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FoundingSettings(Base):
    """The founding team offer: one row (id 1), edited on the Founding Teams page."""
    __tablename__ = "founding_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    # Off: new teams need the invite code. On: coaches request a spot instead, and the code stops working.
    open: Mapped[bool] = mapped_column(Boolean, default=False)
    spots: Mapped[int] = mapped_column(Integer, default=10)
    free_months: Mapped[int] = mapped_column(Integer, default=24)


class FoundingRequest(Base):
    """A coach asking for a founding team spot. Deleted when declined, or when their team is set up.

    Approving sets the token, which makes their set-up link and holds a spot. free_months is
    what they were promised then, whatever the offer changes to later.
    """
    __tablename__ = "founding_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_name: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    token: Mapped[str | None] = mapped_column(String(64), unique=True)
    free_months: Mapped[int | None] = mapped_column(Integer)
    emailed: Mapped[bool] = mapped_column(Boolean, default=False)  # the set-up link went out by email


class FoundingTeam(Base):
    """A team that took a founding spot, and how long it's free. Nothing charges yet: a payment system reads this later."""
    __tablename__ = "founding_teams"
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    started_on: Mapped[date] = mapped_column(Date)
    free_until: Mapped[date] = mapped_column(Date)


class Membership(Base):
    """A coach's access to a team. role: "head" (can manage coaches) or "assistant"."""
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("team_id", "coach_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    coach_id: Mapped[int] = mapped_column(ForeignKey("coaches.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20), default="assistant")
    team: Mapped[Team] = relationship()
    coach: Mapped[Coach] = relationship()


class Season(Base):
    """A cross country, indoor or outdoor season in one school year (see seasons.py)."""
    __tablename__ = "seasons"
    __table_args__ = (UniqueConstraint("team_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(50))
    kind: Mapped[str] = mapped_column(String(10), default="outdoor")  # xc, indoor, outdoor
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)


class SeasonPage(Base):
    """What the last Athletic.net season page pasted for one team side said about its meets (athletic.py).

    The next paste compares its meets with these: a new race was at a meet that wasn't listed last time.
    """
    __tablename__ = "season_pages"
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id", ondelete="CASCADE"), primary_key=True)
    sex: Mapped[str] = mapped_column(String(1), primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    pasted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    pasted_on: Mapped[date] = mapped_column(Date)  # the team's own day, which can be the day before in UTC
    meets: Mapped[list] = mapped_column(JSON, default=list)  # [["2027-04-18", "Pasco Invite"], ...]


class TeamSeasonChoice(Base):
    """The season a team works in by default (roster, athlete pages, formulas).

    No row, or current_season_id None, means automatic: the season today's
    date falls in. Kept in its own table so adding it needs no change to
    existing tables (the app creates missing tables at start-up).
    """
    __tablename__ = "team_season_choice"
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    current_season_id: Mapped[int | None] = mapped_column(ForeignKey("seasons.id", ondelete="SET NULL"))


class Athlete(Base):
    __tablename__ = "athletes"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    code: Mapped[str | None] = mapped_column(String(50))  # team's own athlete ID, e.g. from the workout log
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100), default="")
    sex: Mapped[str] = mapped_column(String(1))  # "M" (boys) or "F" (girls): the models are fitted by sex
    grad_year: Mapped[int | None] = mapped_column(Integer)
    event_group: Mapped[str | None] = mapped_column(String(50))  # the coach's pick; None: automatic (groups.py)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(Text)
    external_ids: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    @property
    def name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()


class AthleteSecondGroup(Base):
    """A second event group a coach added (groups.py). Its own table, so start-up table creation adds it."""
    __tablename__ = "athlete_second_groups"
    athlete_id: Mapped[int] = mapped_column(ForeignKey("athletes.id", ondelete="CASCADE"), primary_key=True)
    event_group: Mapped[str] = mapped_column(String(50))


class Mark(Base):
    """A race result (or a relay split). Times in seconds."""
    __tablename__ = "marks"
    __table_args__ = (UniqueConstraint("source", "source_ref"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("athletes.id", ondelete="CASCADE"), index=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id", ondelete="RESTRICT"), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    event: Mapped[str] = mapped_column(String(20))  # event code, e.g. "400m", "1600m", "mile"
    mark: Mapped[float] = mapped_column(Float)
    kind: Mapped[str] = mapped_column(String(20), default="race")  # "race" or "relay_split"
    venue: Mapped[str] = mapped_column(String(10), default="outdoor")  # outdoor, indoor, xc
    hand_timed: Mapped[bool] = mapped_column(Boolean, default=False)
    wind: Mapped[float | None] = mapped_column(Float)
    meet: Mapped[str | None] = mapped_column(String(200))
    round: Mapped[str | None] = mapped_column(String(30))  # prelim, final, ...
    notes: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(50), default="manual")
    source_ref: Mapped[str | None] = mapped_column(String(200))
    entered_by: Mapped[int | None] = mapped_column(ForeignKey("coaches.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Workout(Base):
    """One set of a logged workout (same shape as the 2027 workout log sheet).

    Optional: coaches log only what they choose. Only a few types feed the
    models today (flying 30s, 120/150/200/300 sprint reps); the rest
    are kept so they can be tested against race results later.
    """
    __tablename__ = "workouts"
    id: Mapped[int] = mapped_column(primary_key=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("athletes.id", ondelete="CASCADE"), index=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id", ondelete="RESTRICT"), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    workout_type: Mapped[str] = mapped_column(String(60))
    description: Mapped[str | None] = mapped_column(Text)
    distance_m: Mapped[float | None] = mapped_column(Float)
    rep_times: Mapped[list] = mapped_column(JSON, default=list)  # seconds, in order
    target_time: Mapped[float | None] = mapped_column(Float)
    rest_min: Mapped[float | None] = mapped_column(Float)
    timing: Mapped[str | None] = mapped_column(String(20))  # Hand, FAT, GPS watch
    start: Mapped[str | None] = mapped_column(String(40))  # Flying, Standing, Blocks, ...
    fatigue: Mapped[int | None] = mapped_column(Integer)  # 1 fresh - 5 exhausted
    conditions: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(50), default="manual")
    entered_by: Mapped[int | None] = mapped_column(ForeignKey("coaches.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    effort_row: Mapped[WorkoutEffort | None] = relationship(lazy="joined", cascade="all, delete-orphan",
                                                            passive_deletes=True)

    @property
    def effort(self) -> float | None:
        """Percent of top speed for the distance, 100 = all-out."""
        return self.effort_row.percent if self.effort_row else None

    @effort.setter
    def effort(self, percent: float | None) -> None:
        self.effort_row = WorkoutEffort(percent=percent) if percent is not None else None


class WorkoutEffort(Base):
    """How hard a workout set was, when the coach says. Its own table, because tables made
    before it existed don't gain columns on start (see init_db)."""
    __tablename__ = "workout_efforts"
    workout_id: Mapped[int] = mapped_column(ForeignKey("workouts.id", ondelete="CASCADE"), primary_key=True)
    percent: Mapped[float] = mapped_column(Float)


class Mileage(Base):
    __tablename__ = "mileage"
    __table_args__ = (UniqueConstraint("athlete_id", "week_start"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("athletes.id", ondelete="CASCADE"), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    miles: Mapped[float] = mapped_column(Float)
    how_measured: Mapped[str | None] = mapped_column(String(60))
    notes: Mapped[str | None] = mapped_column(Text)


class PredictionSnapshot(Base):
    """What the app showed after each change to an athlete's marks.

    Kept per season so coaches can review how predictions moved, and so a
    later model version can be compared with what earlier ones said.
    """
    __tablename__ = "prediction_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("athletes.id", ondelete="CASCADE"), index=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id", ondelete="RESTRICT"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    as_of: Mapped[date] = mapped_column(Date)
    trigger: Mapped[str] = mapped_column(String(100))
    model_version: Mapped[str] = mapped_column(String(50))
    payload: Mapped[dict] = mapped_column(JSON)


class CoachFormula(Base):
    """A coach's own conversion between events: target = multiplier x source mark + offset.

    Team-level, shown beside the app's model and never fed into it. Example:
    400 = 200 season best x 2 + 4.5. `source_mark` picks which of the
    athlete's marks in the source event is used (see coach_inputs.py).
    """
    __tablename__ = "coach_formulas"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    target_event: Mapped[str] = mapped_column(String(20))
    source_event: Mapped[str] = mapped_column(String(20))
    source_mark: Mapped[str] = mapped_column(String(20), default="season_best")  # season_best, pr, recent
    multiplier: Mapped[float] = mapped_column(Float, default=1.0)
    offset: Mapped[float] = mapped_column(Float, default=0.0)  # seconds, may be negative
    sex: Mapped[str | None] = mapped_column(String(1))  # None: boys and girls, else "M" or "F"
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("coaches.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CoachPick(Base):
    """A coach's own predicted mark for one athlete, event and race day, entered before the race.

    Timestamped when saved. It can be changed or removed only until it
    locks: when the race day has passed, or a result in that event on that
    day has been logged (coach_inputs.pick_locked).
    """
    __tablename__ = "coach_picks"
    __table_args__ = (UniqueConstraint("athlete_id", "event", "race_date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("athletes.id", ondelete="CASCADE"), index=True)
    event: Mapped[str] = mapped_column(String(20))
    race_date: Mapped[date] = mapped_column(Date, index=True)
    mark: Mapped[float] = mapped_column(Float)
    meet: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    entered_by: Mapped[int | None] = mapped_column(ForeignKey("coaches.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Meet(Base):
    """An upcoming (or past) meet a team plans entries and relays for (meets.py).

    championship: use Championship/Tapered predictions where the model has them.
    """
    __tablename__ = "meets"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    date: Mapped[date] = mapped_column(Date, index=True)
    venue: Mapped[str] = mapped_column(String(10), default="outdoor")  # outdoor or indoor
    championship: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("coaches.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MeetCalendarRef(Base):
    """What the calendar a meet was imported from said about it (calendar_import.py).

    uid is the calendar's own id for the event (None from a pasted schedule).
    name and date are the calendar's values at the last import, so the next one
    can tell a change there from a coach's own edit.
    """
    __tablename__ = "meet_calendar_refs"
    meet_id: Mapped[int] = mapped_column(ForeignKey("meets.id", ondelete="CASCADE"), primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    uid: Mapped[str | None] = mapped_column(String(300))
    name: Mapped[str] = mapped_column(String(200))
    date: Mapped[date] = mapped_column(Date)


class TeamCalendar(Base):
    """The calendar link a team imports its meets from. Fetched when a coach asks and by the weekly check."""
    __tablename__ = "team_calendars"
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    url: Mapped[str] = mapped_column(String(2000))
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CalendarCheck(Base):
    """The last look at a team's saved calendar and what it found for a coach to review (calendar_check.py).

    news: changes nobody has reviewed, [{"key", "kind", "name", "date", "from"}].
    seen: keys of calendar rows a coach has reviewed or dismissed, so they aren't raised again.
    """
    __tablename__ = "calendar_checks"
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    news: Mapped[list] = mapped_column(JSON, default=list)
    seen: Mapped[list] = mapped_column(JSON, default=list)


class ModelUpdate(Base):
    """Weights learned from every included team's results (live_models.py). Totals only, no athlete or team."""
    __tablename__ = "model_updates"
    id: Mapped[int] = mapped_column(primary_key=True)
    base: Mapped[str] = mapped_column(String(40))  # the season pages and method it was made with
    data: Mapped[str] = mapped_column(String(64))  # hash of the results it learned from
    weights: Mapped[dict] = mapped_column(JSON)    # only what passed the accuracy check
    report: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TermsAgreement(Base):
    """One coach agreeing to one version of the Terms of Use and Privacy Policy (terms.py).

    The name is kept as it was, so the team still has its record after that coach is removed.
    """
    __tablename__ = "terms_agreements"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    coach_id: Mapped[int | None] = mapped_column(ForeignKey("coaches.id", ondelete="SET NULL"), index=True)
    coach_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    version: Mapped[str] = mapped_column(String(40))
    digest: Mapped[str] = mapped_column(String(64))  # of the exact wording
    agreed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class KeptTotals(Base):
    """The influence of every deleted team on the models, as one set of totals (learning.keep). No rows, names or teams."""
    __tablename__ = "kept_totals"
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # learning.KEPT_VERSION
    totals: Mapped[dict] = mapped_column(JSON)


class MeetRules(Base):
    """A team's meet rules. Its own table, so start-up table creation adds it without changing `teams`.

    event_limit: most events one athlete may run at a meet, individual and
    relays together; None for no limit. No row means the default (meets.EVENT_LIMIT).
    """
    __tablename__ = "meet_rules"
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    event_limit: Mapped[int | None] = mapped_column(Integer)


class MeetEntry(Base):
    """One athlete entered in one individual event at a meet."""
    __tablename__ = "meet_entries"
    __table_args__ = (UniqueConstraint("meet_id", "athlete_id", "event"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    meet_id: Mapped[int] = mapped_column(ForeignKey("meets.id", ondelete="CASCADE"), index=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("athletes.id", ondelete="CASCADE"), index=True)
    event: Mapped[str] = mapped_column(String(20))


class MeetRelay(Base):
    """A relay team at a meet: four legs in running order (athlete ids, None for an open leg).

    running_start: seconds taken off legs 2-4 for the flying start, so the
    estimate isn't just the sum of open-race predictions (negative adds time,
    as HS 4x800s run slower than open 800s). Coach-editable.
    """
    __tablename__ = "meet_relays"
    id: Mapped[int] = mapped_column(primary_key=True)
    meet_id: Mapped[int] = mapped_column(ForeignKey("meets.id", ondelete="CASCADE"), index=True)
    relay: Mapped[str] = mapped_column(String(10))  # 4x100, 4x200, 4x400, 4x800
    sex: Mapped[str] = mapped_column(String(1))
    squad: Mapped[str] = mapped_column(String(10), default="A")
    legs: Mapped[list] = mapped_column(JSON, default=list)
    running_start: Mapped[float] = mapped_column(Float, default=0.0)
class ShareLink(Base):
    """A read-only link to one athlete's report, for the athlete, family or a college coach.

    Anyone with the link can open the report without logging in, so it shows
    only what the coach chose (`options`) and stops working when a coach turns
    it off, when it expires, or when the athlete is made inactive or deleted.
    The token is long and random (secrets.token_urlsafe) and is never listed
    anywhere a search engine could find it.
    """
    __tablename__ = "share_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("athletes.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    label: Mapped[str | None] = mapped_column(String(100))  # who it's for, e.g. "Family" or "College coaches"
    options: Mapped[dict] = mapped_column(JSON, default=dict)  # what the report shows (report.OPTIONS)
    note: Mapped[str | None] = mapped_column(Text)  # coach's note printed on the report
    created_by: Mapped[int | None] = mapped_column(ForeignKey("coaches.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    views: Mapped[int] = mapped_column(Integer, default=0)
    last_viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
