"""Request and response shapes."""

from __future__ import annotations

from datetime import date as Date

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field, field_validator

from racepred.marks import parse_time

from .events import EVENTS, KINDS, RELAY_LEGS, VENUES
from .race_dates import is_estimated


def _sex(v: str) -> str:
    s = str(v).strip().lower()
    if s in ("m", "male", "boy", "boys", "men"):
        return "M"
    if s in ("f", "female", "girl", "girls", "women", "w"):
        return "F"
    raise ValueError("Use Boys (M) or Girls (F).")


def _email(v: str) -> str:
    v = v.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v) or len(v) > 320:
        raise ValueError("Enter a valid email address.")
    return v


EmailStr = Annotated[str, AfterValidator(_email)]


def _time(v):
    if v is None or isinstance(v, (int, float)):
        return v
    return parse_time(v)


class Signup(BaseModel):
    team_name: str = Field(min_length=2, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    invite_code: str = Field(default="", max_length=200)
    terms_version: str = Field(default="", max_length=40)  # the version ticked, needed while terms.VERSION is set


class FoundingAsk(BaseModel):
    team_name: str = Field(min_length=2, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr


class FoundingLink(BaseModel):
    token: str = Field(min_length=1, max_length=64)


class FoundingSetup(FoundingLink):
    team_name: str = Field(min_length=2, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=10, max_length=200)
    terms_version: str = Field(default="", max_length=40)


class Agree(BaseModel):
    terms_version: str = Field(max_length=40)


class FoundingPatch(BaseModel):
    open: bool | None = None
    spots: int | None = Field(default=None, ge=0, le=1000)
    free_months: int | None = Field(default=None, ge=1, le=120)


class Login(BaseModel):
    email: EmailStr
    password: str


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


class TeamDelete(BaseModel):
    team_name: str = Field(max_length=200)
    password: str = Field(max_length=200)


class PasswordReset(BaseModel):
    password: str = Field(min_length=10, max_length=200)


class ForgotPassword(BaseModel):
    email: EmailStr


class ResetByEmail(BaseModel):
    token: str = Field(min_length=1, max_length=2000)
    password: str = Field(min_length=10, max_length=200)


class CoachIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    role: str = "assistant"

    @field_validator("role")
    @classmethod
    def _role(cls, v):
        if v not in ("head", "assistant"):
            raise ValueError("Role must be head or assistant.")
        return v


class Me(BaseModel):
    coach_id: int
    name: str
    email: str
    team_id: int
    team_name: str
    role: str
    share_for_models: bool = True
    theme: "ThemeIn | None" = None
    # Version of the team's uploaded logo (GET /team/images/logo?v=...), or None for initials.
    team_logo: int | None = None
    # A head coach set this password: the app asks for a new one before anything else.
    temporary_password: bool = False
    # The terms version in use (terms.py), None while they're off, and whether this coach still has to agree to it.
    terms_version: str | None = None
    must_agree: bool = False
    # Runs Gressen (OWNER_EMAIL): gets the Founding Teams page.
    owner: bool = False
    # A founding team, and the day its free time ends (none for the owner's own team).
    founding: bool = False
    founding_until: Date | None = None
    # Set only for someone looking at the demo team (demo.py): the day the demo is set on.
    demo_today: Date | None = None


class ThemeIn(BaseModel):
    # None: no color picked, so the app shows a random one each visit.
    accent: str | None = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    mode: Literal["system", "light", "dark"] = "system"


Me.model_rebuild()


class TeamPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    share_for_models: bool | None = None


class AthleteIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(default="", max_length=100)
    sex: str
    grad_year: int | None = Field(default=None, ge=2000, le=2100)
    event_group: str | None = Field(default=None, max_length=50)  # None: from their races
    event_group_2: Literal["Sprints", "Mid Distance", "Distance", "Hurdles"] | None = None
    code: str | None = Field(default=None, max_length=50)
    active: bool = True
    notes: str | None = None

    _v_sex = field_validator("sex")(classmethod(lambda cls, v: _sex(v)))


class AthletePatch(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    sex: str | None = None
    grad_year: int | None = Field(default=None, ge=2000, le=2100)
    event_group: str | None = Field(default=None, max_length=50)  # None: from their races
    event_group_2: Literal["Sprints", "Mid Distance", "Distance", "Hurdles"] | None = None
    code: str | None = Field(default=None, max_length=50)
    active: bool | None = None
    notes: str | None = None

    @field_validator("first_name", "last_name", "sex", "active", mode="before")
    @classmethod
    def _not_blank(cls, v):
        if v is None:
            raise ValueError("This can't be blank.")
        return v

    @field_validator("sex")
    @classmethod
    def _v_sex(cls, v):
        return _sex(v)


class AthleteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str | None
    first_name: str
    last_name: str
    name: str
    sex: str
    grad_year: int | None
    event_group: str | None  # as shown: the coach's pick, else from their races (groups.py)
    event_group_2: str | None = None
    event_group_picked: bool = False
    event_group_auto: str | None = None  # what their races say
    active: bool
    notes: str | None


class MarkIn(BaseModel):
    date: Date
    event: str
    mark: float  # seconds; "1:04.18" text is accepted too
    kind: str = "race"
    venue: str = "outdoor"
    hand_timed: bool = False
    wind: float | None = Field(default=None, ge=-20, le=20)
    meet: str | None = Field(default=None, max_length=200)
    round: str | None = Field(default=None, max_length=30)
    notes: str | None = None

    _v_mark = field_validator("mark", mode="before")(classmethod(lambda cls, v: _time(v)))

    @field_validator("mark")
    @classmethod
    def _positive(cls, v):
        if v is None or v <= 0:
            raise ValueError("Enter a time, e.g. 52.31 or 2:05.4.")
        return v

    @field_validator("event")
    @classmethod
    def _event(cls, v):
        if v not in EVENTS:
            raise ValueError(f"Unknown event {v!r}.")
        return v

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in KINDS:
            raise ValueError("Kind must be race or relay_split.")
        return v

    @field_validator("venue")
    @classmethod
    def _venue(cls, v):
        if v not in VENUES:
            raise ValueError("Venue must be outdoor, indoor or xc.")
        return v

    def check(self) -> None:
        if self.kind == "relay_split" and self.event not in RELAY_LEGS:
            raise ValueError(f"A relay split must be one of {', '.join(RELAY_LEGS)}.")


class MarkOut(MarkIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    athlete_id: int
    season_id: int
    source: str

    @computed_field  # the date is a guess from race order (race_dates.py)
    @property
    def date_estimated(self) -> bool:
        return is_estimated(self.notes)


class WorkoutIn(BaseModel):
    date: Date
    workout_type: str = Field(min_length=1, max_length=60)
    description: str | None = None
    distance_m: float | None = Field(default=None, gt=0, le=20000)
    rep_times: list[float] = Field(default_factory=list)
    target_time: float | None = Field(default=None, gt=0)
    rest_min: float | None = Field(default=None, ge=0)
    timing: str | None = Field(default=None, max_length=20)
    start: str | None = Field(default=None, max_length=40)
    fatigue: int | None = Field(default=None, ge=1, le=5)
    effort: float | None = Field(default=None, ge=50, le=100)  # percent, 100 = all-out
    conditions: str | None = Field(default=None, max_length=200)
    notes: str | None = None

    @field_validator("rep_times", mode="before")
    @classmethod
    def _reps(cls, v):
        if v is None or v == "":
            return []
        if isinstance(v, str):
            v = [x for x in v.replace(";", ",").split(",") if x.strip()]
        return [_time(x) for x in v]


class WorkoutOut(WorkoutIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    athlete_id: int
    season_id: int


class MileageIn(BaseModel):
    week_start: Date
    miles: float = Field(ge=0, le=300)
    how_measured: str | None = Field(default=None, max_length=60)
    notes: str | None = None


class MileageOut(MileageIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    athlete_id: int


def _signed_time(v):
    """Seconds, accepting '4.5', '-0.3' or '+1:02.0'."""
    if v is None or isinstance(v, (int, float)):
        return v
    s = str(v).strip().replace("−", "-")
    sign = -1 if s.startswith("-") else 1
    return sign * parse_time(s.lstrip("+-").strip())


class FormulaIn(BaseModel):
    name: str = Field(default="", max_length=100)
    target_event: str
    source_event: str
    source_mark: str = "season_best"
    multiplier: float = Field(default=1.0, gt=0, le=20)
    offset: float = Field(default=0.0, ge=-3600, le=3600)
    sex: str | None = None  # None/"both": boys and girls
    active: bool = True
    notes: str | None = Field(default=None, max_length=1000)

    _v_offset = field_validator("offset", mode="before")(classmethod(lambda cls, v: _signed_time(v) if v != "" else 0.0))

    @field_validator("target_event", "source_event")
    @classmethod
    def _event(cls, v):
        if v not in EVENTS:
            raise ValueError(f"Unknown event {v!r}.")
        return v

    @field_validator("source_mark")
    @classmethod
    def _which(cls, v):
        if v not in ("season_best", "pr", "recent"):
            raise ValueError("Choose season best, PR or most recent.")
        return v

    @field_validator("sex", mode="before")
    @classmethod
    def _v_sex(cls, v):
        if v is None or str(v).strip().lower() in ("", "both", "all", "any"):
            return None
        return _sex(v)


class FormulaOut(FormulaIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    formula: str = ""


class PickIn(BaseModel):
    event: str
    race_date: Date
    mark: float  # seconds; "1:04.18" text is accepted too
    meet: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=1000)

    _v_mark = field_validator("mark", mode="before")(classmethod(lambda cls, v: _time(v)))

    @field_validator("mark")
    @classmethod
    def _positive(cls, v):
        if v is None or v <= 0:
            raise ValueError("Enter a time, e.g. 52.31 or 2:05.4.")
        return v

    @field_validator("event")
    @classmethod
    def _event(cls, v):
        if v not in EVENTS:
            raise ValueError(f"Unknown event {v!r}.")
        return v
