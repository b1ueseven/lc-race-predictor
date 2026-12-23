"""200m prediction model.

Same shape as the 400m baseline: each mark the coach enters becomes a
200m estimate, and the estimates are blended with weights. Unlike the
original 400m model, the numbers here come from data:

* Conversions (100 -> 200 and 400 -> 200) were fitted by least squares,
  separately for boys and girls, on NRCD college club outdoor 200s run by
  athletes with no earlier 200 in the past year (errors over 3 s trimmed).
* Blend weights were chosen to minimise average error on all 2,178 NRCD
  outdoor 200s (grid search).
* Ranges are the 10th to 90th percentile of errors on high school races
  (two teams, 2024-2026), so about 8 in 10 races land inside.
* Tested on 317 high school 200s (two teams, 2024-2026) the model had not
  been fitted on: 0.53 s average error with an earlier 200, vs 0.57 s for
  "repeat the last 200" and 0.56 s for "repeat the 200 PR".

Coach-entered extras (all optional, never required):

* Flying 30 (hand-timed, ~30 m run-in), the way the coach records it.
  **This conversion is a guess**, not fitted, because no results data has
  workouts. Refit it once the team logs flying 30s alongside races.
* 120/150/200/300 workout reps nudge the blend by at most 0.20 s. **Also a
  guess**, see sprint_reps. The coach's 150s are often run at about 95% of
  400 PR pace, which says little about 200 speed, so training reps only
  count when they are faster than the other marks suggest.
* Fatigue and "Championship/Tapered" adjustments. **Also guesses**, kept
  at about half the 400m values.

validation/backtest_200.py refits the conversions and reproduces the
numbers above.
"""

from __future__ import annotations

from racepred.models import sprint_reps
from racepred.models.baseline_400 import PREDICTION_TYPES as _ALL_TYPES
from racepred.models.baseline_400 import SEXES, InputError

PREDICTION_TYPES = tuple(t for t in _ALL_TYPES if t != "Next Season Potential")

# Fitted on NRCD (see module docstring): 200 = mult * mark + offset.
CONVERSIONS = {
    "M": {"100": (2.023, 0.14), "400": (0.364, 4.66)},
    "F": {"100": (2.296, -2.69), "400": (0.376, 4.44)},
}

# GUESSES, not fitted: there is no workout data to fit on.
# Hand-timed flying 30 reads about 0.1 s faster than electronic, so the
# electronic guess (7.0 x t + 1.5) becomes 7.0 x (t + 0.1) + 1.5.
FLY30_MULT, FLY30_OFFSET = 7.0, 2.2

WEIGHTS = {
    "200 PR": 0.35,
    "Recent 200": 0.10,
    "100": 0.10,
    "400": 0.05,
    "Flying 30": 0.05,  # guess
}

FATIGUE_NEUTRAL, FATIGUE_PER_POINT = 3, 0.12  # guess
TAPER_GAIN = 0.15  # guess

# Measured 80% ranges on high school races: (low, high) added to the prediction.
RANGE_COVERAGE = 0.80
RANGE_WITH_200 = {"M": (-0.66, 0.60), "F": (-0.85, 1.02)}
RANGE_WITHOUT_200 = (-1.04, 0.96)

PLAUSIBLE = {"Flying 30": (2.2, 5.0)}


def predict_200(
    pr_100=None,
    pr_200=None,
    recent_200=None,
    pr_400=None,
    fly_30=None,
    fatigue=3,
    prediction_type="Current Fitness",
    sex="M",
    reps=(),
):
    """Predict a 200m time in seconds. Returns None when nothing is entered.

    reps are workout reps (sprint_reps.Rep); they need another mark to nudge.
    """
    for name, value in (("100m PR", pr_100), ("200m PR", pr_200), ("Recent 200m", recent_200),
                        ("400m PR", pr_400), ("Flying 30", fly_30)):
        if value is not None and value <= 0:
            raise InputError(f"{name} must be a positive time in seconds.")
    if sex not in SEXES:
        raise InputError(f"Sex must be one of {', '.join(SEXES)}.")
    if not 1 <= fatigue <= 5:
        raise InputError("Fatigue must be between 1 and 5.")
    if prediction_type not in PREDICTION_TYPES:
        raise InputError(f"Unknown prediction type for 200m: {prediction_type!r}")

    conv = CONVERSIONS[sex]
    estimates, warnings = [], []
    if pr_200 is not None:
        estimates.append(("200 PR", pr_200, WEIGHTS["200 PR"]))
    if recent_200 is not None:
        estimates.append(("Recent 200", recent_200, WEIGHTS["Recent 200"]))
    if pr_100 is not None:
        mult, offset = conv["100"]
        estimates.append(("100 Speed Conversion", pr_100 * mult + offset, WEIGHTS["100"]))
    if pr_400 is not None:
        mult, offset = conv["400"]
        estimates.append(("400 Conversion", pr_400 * mult + offset, WEIGHTS["400"]))
    if fly_30 is not None:
        estimates.append(("Flying 30 Conversion (guess)", fly_30 * FLY30_MULT + FLY30_OFFSET,
                          WEIGHTS["Flying 30"]))
    for name, value in (("Flying 30", fly_30),):
        lo, hi = PLAUSIBLE[name]
        if value is not None and not lo <= value <= hi:
            warnings.append(f"{value:.2f} is an unusual {name} time (expected {lo:g}-{hi:g} s).")

    if not estimates:
        return None

    prediction = sum(v * w for _, v, w in estimates) / sum(w for _, _, w in estimates)
    mult, offset = conv["100"]
    nudge = sprint_reps.nudge("200m", sex, (prediction - offset) / mult, prediction, reps)
    prediction += nudge["shift"]
    warnings += nudge["warnings"]
    prediction += (fatigue - FATIGUE_NEUTRAL) * FATIGUE_PER_POINT
    if prediction_type == "Championship/Tapered":
        prediction -= TAPER_GAIN

    has_200 = pr_200 is not None or recent_200 is not None
    low, high = RANGE_WITH_200[sex] if has_200 else RANGE_WITHOUT_200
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
