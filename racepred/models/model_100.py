"""100m prediction model.

Same shape as the 200m model: each mark the coach enters becomes a 100m
estimate, and the estimates are blended with weights.

* Conversions (200 -> 100, indoor 60 -> 100, 400 -> 100) were fitted by
  least squares, separately for men and women, on NRCD college club
  outdoor 100s run by athletes with no earlier 100 in the past year
  (errors over 1.5 s trimmed).
* Blend weights were chosen on NRCD (2,211 outdoor 100s). Among weightings
  within 0.01 s of the best, the one that also held on high school races
  was kept, because NRCD alone gave the 200 too much weight for teenagers.
* Ranges are the 10th to 90th percentile of errors: on high school races
  (two teams, 2024-2026) when there is an earlier 100, and on NRCD when
  there is not (too few high school races without one).

What the data cannot tell us yet:

* Wind. High school results here carry no wind reading and only 1 in 10
  NRCD 100s does. The optional wind adjustment uses a published estimate
  (about 0.05 s per m/s for a tailwind, see WIND_PER_MPS), not our data.
  On the 146 NRCD races with a wind reading the effect has the same sign
  (about 0.03 s per m/s) but is too noisy to fit.
* Hand times. A hand-timed 100 PR gets the standard +0.24 s conversion.
* Flying 30 (hand-timed, ~30 m run-in). **The conversion is a guess**,
  not fitted, because no results data has workouts.
* 120/150/200/300 workout reps nudge the blend by at most 0.10 s. **Also a
  guess**, see sprint_reps.
* Fatigue and "Championship/Tapered" adjustments. **Also guesses**, at
  about half the 200m values.

validation/backtest_100.py refits the conversions and reproduces the
numbers in reports/model_100_v1.md.
"""

from __future__ import annotations

from racepred.models import model_200, sprint_reps
from racepred.models.baseline_400 import SEXES, InputError
from racepred.models.model_200 import PREDICTION_TYPES

# Fitted on NRCD (see module docstring): 100 = mult * mark + offset.
CONVERSIONS = {
    "M": {"200": (0.357, 3.28), "60": (1.542, 0.34), "400": (0.128, 4.95)},
    "F": {"200": (0.376, 2.92), "60": (1.679, -0.63), "400": (0.089, 7.76)},
}

HAND_TO_FAT = 0.24  # standard conversion for a hand-timed 100

# GUESS, not fitted: there is no workout data to fit on.
FLY30_MULT, FLY30_OFFSET = 3.2, 1.8

WEIGHTS = {
    "100 PR": 0.35,
    "Recent 100": 0.10,
    "200": 0.10,
    "60 (indoor)": 0.35,
    "400": 0.02,
    "Flying 30": 0.05,  # guess
}

FATIGUE_NEUTRAL, FATIGUE_PER_POINT = 3, 0.06  # guess
TAPER_GAIN = 0.07  # guess

# Published estimate (Moinat, Fabius & Emanuel 2018 and earlier work):
# a 1 m/s tailwind is worth about 0.05 s over 100 m, a headwind costs a
# little more. Not fitted on our data. Applied to the race being predicted.
WIND_PER_MPS = {"tail": 0.05, "head": 0.06}
WIND_LIMITS = (-6.0, 6.0)

LEGAL_WIND = 2.0


def wind_effect(wind):
    """Seconds a wind reading took off (tailwind, negative) or added (headwind) to a 100."""
    if not wind:
        return 0.0
    return -wind * (WIND_PER_MPS["tail"] if wind > 0 else WIND_PER_MPS["head"])


def still_air(mark, wind):
    """A 100 mark adjusted to what it would have been with no wind."""
    return mark - wind_effect(wind)


# Measured 80% ranges: (low, high) added to the prediction.
RANGE_COVERAGE = 0.80
RANGE_WITH_100 = {"M": (-0.29, 0.34), "F": (-0.30, 0.40)}
RANGE_WITHOUT_100 = {"M": (-0.37, 0.43), "F": (-0.39, 0.46)}

PLAUSIBLE = {"Flying 30": (2.2, 5.0), "60 (indoor)": (6.4, 10.5)}


def predict_100(
    pr_100=None,
    recent_100=None,
    pr_200=None,
    pr_60=None,
    pr_400=None,
    fly_30=None,
    pr_100_hand=False,
    wind=None,
    pr_100_wind=None,
    recent_100_wind=None,
    fatigue=3,
    prediction_type="Current Fitness",
    sex="M",
    reps=(),
):
    """Predict a 100m time (electronic) in seconds. None when nothing is entered.

    pr_100_hand marks the 100 PR as hand-timed. wind is the expected wind
    for the race in m/s (+ tailwind, - headwind); None means no adjustment.
    pr_100_wind and recent_100_wind are the wind readings for those marks,
    if known: the marks are converted to still air before blending, so a
    wind-aided mark still counts but isn't taken at face value.
    reps are workout reps (sprint_reps.Rep); they need another mark to nudge.
    """
    for name, value in (("100m PR", pr_100), ("Recent 100m", recent_100), ("200m PR", pr_200),
                        ("60m PR", pr_60), ("400m PR", pr_400), ("Flying 30", fly_30)):
        if value is not None and value <= 0:
            raise InputError(f"{name} must be a positive time in seconds.")
    if sex not in SEXES:
        raise InputError(f"Sex must be one of {', '.join(SEXES)}.")
    if not 1 <= fatigue <= 5:
        raise InputError("Fatigue must be between 1 and 5.")
    if prediction_type not in PREDICTION_TYPES:
        raise InputError(f"Unknown prediction type for 100m: {prediction_type!r}")
    for value in (wind, pr_100_wind, recent_100_wind):
        if value is not None and not WIND_LIMITS[0] <= value <= WIND_LIMITS[1]:
            raise InputError(f"Wind must be between {WIND_LIMITS[0]:g} and {WIND_LIMITS[1]:g} m/s.")

    conv = CONVERSIONS[sex]
    estimates, warnings = [], []
    if pr_100 is not None:
        label, value = "100 PR", pr_100
        if pr_100_hand:
            label, value = "100 PR (hand +0.24)", value + HAND_TO_FAT
        if pr_100_wind:
            label, value = f"{label} (wind {pr_100_wind:+.1f}, still-air)", still_air(value, pr_100_wind)
        estimates.append((label, value, WEIGHTS["100 PR"]))
    if recent_100 is not None:
        label, value = "Recent 100", recent_100
        if recent_100_wind:
            label, value = f"{label} (wind {recent_100_wind:+.1f}, still-air)", still_air(value, recent_100_wind)
        estimates.append((label, value, WEIGHTS["Recent 100"]))
    for name, w in (("100 PR", pr_100_wind), ("Recent 100", recent_100_wind)):
        if w is not None and w > LEGAL_WIND:
            warnings.append(f"{name} was wind-aided ({w:+.1f} m/s). It's counted after adjusting to still air.")
    for label, key, value in (("200 Conversion", "200", pr_200), ("60 Conversion", "60", pr_60),
                              ("400 Conversion", "400", pr_400)):
        if value is not None:
            mult, offset = conv[key]
            weight = WEIGHTS["60 (indoor)" if key == "60" else key]
            estimates.append((label, value * mult + offset, weight))
    if fly_30 is not None:
        estimates.append(("Flying 30 Conversion (guess)", fly_30 * FLY30_MULT + FLY30_OFFSET,
                          WEIGHTS["Flying 30"]))
    for name, value in (("Flying 30", fly_30), ("60 (indoor)", pr_60)):
        lo, hi = PLAUSIBLE[name]
        if value is not None and not lo <= value <= hi:
            warnings.append(f"{value:.2f} is an unusual {name} time (expected {lo:g}-{hi:g} s).")

    if not estimates:
        return None

    prediction = sum(v * w for _, v, w in estimates) / sum(w for _, _, w in estimates)
    mult, offset = model_200.CONVERSIONS[sex]["100"]
    nudge = sprint_reps.nudge("100m", sex, prediction, prediction * mult + offset, reps)
    prediction += nudge["shift"]
    warnings += nudge["warnings"]
    prediction += (fatigue - FATIGUE_NEUTRAL) * FATIGUE_PER_POINT
    if prediction_type == "Championship/Tapered":
        prediction -= TAPER_GAIN
    prediction += wind_effect(wind)

    has_100 = pr_100 is not None or recent_100 is not None
    low, high = (RANGE_WITH_100 if has_100 else RANGE_WITHOUT_100)[sex]
    return {
        "prediction": prediction,
        "estimates": estimates,
        "range_low": prediction + low,
        "range_high": prediction + high,
        "range_coverage": RANGE_COVERAGE,
        "warnings": warnings,
        "rep_notes": nudge["notes"],
        "reps_counted": nudge["counted"],
    }
