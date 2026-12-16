"""Request and response shapes."""

from __future__ import annotations

from datetime import date as Date

import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from racepred.marks import parse_time

from .events import EVENTS, KINDS, RELAY_LEGS, VENUES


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


class Login(BaseModel):
    email: EmailStr
    password: str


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


class TeamPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    share_for_models: bool | None = None


class AthleteIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(default="", max_length=100)
    sex: str
    grad_year: int | None = Field(default=None, ge=2000, le=2100)
    event_group: str | None = Field(default=None, max_length=50)
    code: str | None = Field(default=None, max_length=50)
    active: bool = True
    notes: str | None = None

    _v_sex = field_validator("sex")(classmethod(lambda cls, v: _sex(v)))


class AthletePatch(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    sex: str | None = None
    grad_year: int | None = Field(default=None, ge=2000, le=2100)
    event_group: str | None = Field(default=None, max_length=50)
    code: str | None = Field(default=None, max_length=50)
    active: bool | None = None
    notes: str | None = None

    @field_validator("sex")
    @classmethod
    def _v_sex(cls, v):
        return None if v is None else _sex(v)


class AthleteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str | None
    first_name: str
    last_name: str
    name: str
    sex: str
    grad_year: int | None
    event_group: str | None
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
