"""The original Lewis & Clark 400m model, kept as the baseline.

This is the hand-tuned model from the first version of the app. Every
fitted model has to beat it on the backtest before it replaces it, so its
arithmetic is deliberately unchanged. The changes from the original
predictor.py are input validation and the range:

* A special endurance time with no distance chosen is now an error.
  Before, the app's dropdown defaulted to 150, so a 300 rep entered
  without touching the dropdown was silently converted as a 150.
* A special endurance distance other than 150/200/300 is now a clear
  error. Before, it crashed with UnboundLocalError.
* Non-positive marks and fatigue outside 1-5 are rejected.
* The fixed +/-0.35 s range is replaced by a measured range that contains
  about 8 in 10 real races, and the "confidence" (20% per input entered)
  is dropped, because it wasn't a measure of anything.

tests/test_baseline_400.py checks that, for every valid input, the
prediction matches the original function exactly.

Known weaknesses (to be fixed in fitted models, not here): the constants
and weights are hand-set; marks have no dates;
the relay conversion adds 0.40 s to a running-start split.
"""

from __future__ import annotations

PREDICTION_TYPES = (
    "Current Fitness",
    "Championship/Tapered",
    "Next Season Potential",
)

# (multiplier, offset, weight, label) for each special endurance distance.
SPECIAL_ENDURANCE = {
    150: (2.75, 4.5, 0.08, "150m Special Endurance Conversion"),
    200: (2.0, 5.8, 0.12, "200m Special Endurance Conversion"),
    300: (1.0, 12.5, 0.18, "300m Special Endurance Conversion"),
}

# Rough plausible time windows (seconds) for each special endurance rep,
# wide enough to cover slow developmental athletes and world-class ones.
# Used only to warn about a likely wrong distance, never to reject.
SPECIAL_PLAUSIBLE = {
    150: (14.0, 30.0),
    200: (19.5, 42.0),
    300: (30.0, 65.0),
}

PR_400_WEIGHT = 0.35
RECENT_400_WEIGHT = 0.40
RELAY_OFFSET = 0.40
RELAY_WEIGHT = 0.25
SPEED_200_MULT, SPEED_200_OFFSET, SPEED_200_WEIGHT = 2.0, 5.8, 0.10
SPEED_100_MULT, SPEED_100_OFFSET, SPEED_100_WEIGHT = 4.0, 7.2, 0.05

# 100/200 -> 400 speed conversions by sex: (multiplier, offset).
# Boys ("M") keep the original constants. The original constants predicted
# girls 1.8 s too fast from their 200 (65 high school girls' races), so girls
# ("F") use a 200 conversion fitted on NRCD women's outdoor 400s with no
# earlier 400 (least squares on 58 races, trimming errors over 4 s). On the
# high school girls it cut the 200-only error from 2.08 s to 1.62 s. The
# NRCD women's 100 fit made high school girls 4 s too slow, so girls keep
# the original 100 conversion. Refit on high school data when there is
# enough of it.
SEXES = ("M", "F")
SPEED_CONVERSIONS = {
    "M": {200: (SPEED_200_MULT, SPEED_200_OFFSET), 100: (SPEED_100_MULT, SPEED_100_OFFSET)},
    "F": {200: (2.371, -2.46), 100: (SPEED_100_MULT, SPEED_100_OFFSET)},
}
FATIGUE_NEUTRAL, FATIGUE_PER_POINT = 3, 0.25
TAPER_GAIN = 0.30
NEXT_SEASON_GAIN = {
    "Speed Endurance": 1.10,
    "Top-End Speed/Max Velocity": 0.75,
    "Balanced": 0.90,
}
# Measured ranges: the 10th to 90th percentile of (actual - predicted), so
# about 8 in 10 races land inside. With a 400 mark: measured on the coach's
# own team, 2024-2026 (110 races, 30 athletes, each athlete scored by a model
# setting that didn't use them). Without a 400 mark (100/200 only): measured on
# 276 NRCD college club races, because the team had only 10 such races
# (girls: 61 NRCD women's outdoor races, with the girls' conversion below).
# These replace the original fixed +/-0.35 s, which contained about 1 in 4 races.
RANGE_COVERAGE = 0.80
RANGE_WITH_400 = (-1.70, 2.00)
RANGE_SPEED_ONLY = {"M": (-1.70, 6.20), "F": (-2.27, 6.49)}
LEGACY_RANGE_HALF_WIDTH = 0.35


class InputError(ValueError):
    """Raised when the inputs can't produce a meaningful prediction."""


def _check_mark(name: str, value: float | None) -> None:
    if value is not None and value <= 0:
        raise InputError(f"{name} must be a positive time in seconds.")


def special_endurance_warning(distance: int | None, time: float | None) -> str | None:
    """Return a warning if a special endurance time looks wrong for its distance.

    This is what catches a 300 rep entered under the 150 setting.
    """
    if time is None or distance not in SPECIAL_PLAUSIBLE:
        return None
    low, high = SPECIAL_PLAUSIBLE[distance]
    if low <= time <= high:
        return None
    likely = [d for d, (lo, hi) in SPECIAL_PLAUSIBLE.items() if lo <= time <= hi]
    hint = f" It looks more like a {' or '.join(f'{d}m' for d in likely)} time." if likely else ""
    return (
        f"{time:.2f} is an unusual time for {distance}m "
        f"(expected {low:.0f}-{high:.0f} s).{hint} Check the distance."
    )


def predict_400(
    pr_100,
    pr_200,
    pr_400,
    recent_400,
    relay_400_split,
    special_distance,
    special_time,
    fatigue,
    prediction_type,
    sex: str = "M",
    next_season_gain: float | None = None,
    special_controlled: bool = False,
):
    """Predict a 400m time. Same inputs and outputs as the original model,
    plus sex ("M" by default, which reproduces the original numbers).

    next_season_gain overrides the Next Season Potential gain that the
    original limiter would pick (the app passes the event profile's).

    special_controlled marks the special endurance rep as a training rep of
    unknown effort. It then only counts when it converts to something faster
    than the other marks, because a controlled rep says nothing about how fast
    the athlete can run, and it can't make a prediction on its own. False (the
    default) always counts it, as the original model did.

    Returns None when no marks are given. Raises InputError for invalid
    input. The result dict has the original keys plus "warnings".
    """
    for name, value in (
        ("100m PR", pr_100),
        ("200m PR", pr_200),
        ("400m PR", pr_400),
        ("Recent 400m", recent_400),
        ("Relay split", relay_400_split),
        ("Special endurance time", special_time),
    ):
        _check_mark(name, value)
    if not 1 <= fatigue <= 5:
        raise InputError("Fatigue must be between 1 and 5.")
    if sex not in SEXES:
        raise InputError(f"Sex must be one of {', '.join(SEXES)}.")
    conv = SPEED_CONVERSIONS[sex]
    if prediction_type not in PREDICTION_TYPES:
        raise InputError(f"Unknown prediction type: {prediction_type!r}")

    warnings = []
    estimates = []
    special_counted = False

    if pr_400 is not None:
        estimates.append(("400 PR", pr_400, PR_400_WEIGHT))

    if recent_400 is not None:
        estimates.append(("Recent 400", recent_400, RECENT_400_WEIGHT))

    if relay_400_split is not None:
        estimates.append(
            ("4x400 Relay Split Conversion", relay_400_split + RELAY_OFFSET, RELAY_WEIGHT)
        )

    if pr_200 is not None:
        estimates.append(
            ("200 Speed Conversion", pr_200 * conv[200][0] + conv[200][1], SPEED_200_WEIGHT)
        )

    if pr_100 is not None:
        estimates.append(
            ("100 Speed Conversion", pr_100 * conv[100][0] + conv[100][1], SPEED_100_WEIGHT)
        )

    if special_time is not None:
        if special_distance is None:
            raise InputError("Choose the special endurance distance for the time entered.")
        if special_distance not in SPECIAL_ENDURANCE:
            supported = ", ".join(f"{d}m" for d in SPECIAL_ENDURANCE)
            raise InputError(
                f"Special endurance distance {special_distance}m isn't supported yet "
                f"(supported: {supported})."
            )
        mult, offset, weight, label = SPECIAL_ENDURANCE[special_distance]
        converted = special_time * mult + offset
        others = sum(w for _, _, w in estimates)
        special_counted = not special_controlled or (
            others > 0 and converted < sum(v * w for _, v, w in estimates) / others)
        if special_counted:
            estimates.append((label, converted, weight))
        warning = special_endurance_warning(special_distance, special_time)
        if warning:
            warnings.append(warning)

    if not estimates:
        return None

    weighted_total = sum(value * weight for _, value, weight in estimates)
    weight_total = sum(weight for _, _, weight in estimates)
    prediction = weighted_total / weight_total

    prediction += (fatigue - FATIGUE_NEUTRAL) * FATIGUE_PER_POINT

    if prediction_type == "Championship/Tapered":
        prediction -= TAPER_GAIN

    limiter = classify_limiter(pr_200, pr_400, sex)

    if prediction_type == "Next Season Potential":
        prediction -= NEXT_SEASON_GAIN[limiter] if next_season_gain is None else next_season_gain

    has_400 = any(v is not None for v in (pr_400, recent_400, relay_400_split))
    low, high = RANGE_WITH_400 if has_400 else RANGE_SPEED_ONLY[sex]

    return {
        "prediction": prediction,
        "estimates": estimates,
        "range_low": prediction + low,
        "range_high": prediction + high,
        "range_coverage": RANGE_COVERAGE,
        "limiter": limiter,
        "warnings": warnings,
        "special_counted": special_counted,
    }


def classify_limiter(pr_200: float | None, pr_400: float | None, sex: str = "M") -> str:
    """Compare a 400 PR with what the 200 PR implies."""
    if pr_200 is None or pr_400 is None:
        return "Balanced"
    mult, offset = SPEED_CONVERSIONS[sex][200]
    difference = pr_400 - (pr_200 * mult + offset)
    if difference > 1.0:
        return "Speed Endurance"
    if difference < -0.5:
        return "Top-End Speed/Max Velocity"
    return "Balanced"


def goal_targets(prediction, goal_400, pr_200, special_distance, special_time, sex="M"):
    """Supporting marks for a 400m goal. Same logic as the original app.

    Returns gap, suggested_200, suggested_300 and a status of
    "within", "close", "aggressive" or "long_term".
    """
    gap = prediction - goal_400

    if pr_200 is not None:
        if gap <= 0.75:
            suggested_200 = pr_200 - 0.10
        elif gap <= 1.5:
            suggested_200 = pr_200 - 0.20
        else:
            suggested_200 = pr_200 - 0.35
    else:
        mult, offset = SPEED_CONVERSIONS[sex][200]
        suggested_200 = (goal_400 - offset) / mult

    if special_distance == 300 and special_time is not None:
        if gap <= 0.75:
            suggested_300 = special_time - 0.40
        elif gap <= 1.5:
            suggested_300 = special_time - 0.80
        else:
            suggested_300 = special_time - 1.20
    else:
        suggested_300 = goal_400 - 12.5

    if gap <= 0:
        status = "within"
    elif gap <= 0.75:
        status = "close"
    elif gap <= 1.5:
        status = "aggressive"
    else:
        status = "long_term"

    return {
        "gap": gap,
        "suggested_200": suggested_200,
        "suggested_300": suggested_300,
        "status": status,
    }
