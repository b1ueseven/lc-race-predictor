import streamlit as st
from racepred.marks import format_time, parse_time
from racepred.models import model_100, model_200, model_middle
from racepred.insight.profile import EVENT_LABELS, NEXT_SEASON_GAIN_400, event_profile
from racepred.models.baseline_400 import InputError, goal_targets, predict_400

st.title("Lewis & Clark Race Predictor")

name = st.text_input("Athlete Name")

sex_label = st.radio("Event group", ["Boys", "Girls"], horizontal=True)
sex = "F" if sex_label == "Girls" else "M"

event = st.radio("Event", ["400m", "200m", "100m", "800m", "1600m"], horizontal=True)


def profile_for(marks):
    try:
        prof = event_profile(marks, sex)
    except InputError:
        return None
    return prof if len(prof["events"]) >= 2 else None


def render_profile(prof):
    """Biggest improvement opportunity (primary limiter) from the event profile, and how each event compares with the others."""
    if prof is None:
        return
    biggest = prof["biggest_gap"]
    if biggest:
        row = next(r for r in prof["events"] if r["event"] == biggest)
        others = ", ".join(EVENT_LABELS[r["event"]] for r in prof["events"] if r["event"] != biggest)
        st.metric("Biggest Improvement Opportunity", prof["limiter"], f"{EVENT_LABELS[biggest]} {row['gap']:+.2f} s vs other events",
                  delta_color="inverse")
        st.write(f"The {EVENT_LABELS[biggest]} is **{row['gap']:.2f} s** slower than the athlete's {others} "
                 f"suggest. If it matched them, it would be about **{row['expected']:.2f}**.")
    else:
        st.metric("Biggest Improvement Opportunity", prof["limiter"])
    for note in prof["notes"]:
        st.caption(note)
    st.subheader("Event Profile")
    for r in prof["events"]:
        st.write(f"{EVENT_LABELS[r['event']]}: {r['mark']:.2f}, expected from other events "
                 f"{r['expected']:.2f} ({r['gap']:+.2f} s)")
    st.caption(
        "Compares each event with what athletes with the same other marks typically run. On past high "
        "school results, the event with the biggest gap tended to improve most the next season (a small "
        "sample of 29 athletes); on college athletes it didn't. A place to look, not a diagnosis."
    )


def time_input(label):
    return st.number_input(label, min_value=0.0, step=0.01, value=None, placeholder="Enter time")


def render_200():
    pr_100 = time_input("100m PR")
    pr_200 = time_input("200m PR")
    recent_200 = time_input("Most Recent 200m")
    pr_400 = time_input("400m PR")
    st.caption("Optional workout mark. It refines the prediction when entered; leave blank otherwise.")
    fly_30 = time_input("Flying 30m (hand time, ~30m run-in)")
    fatigue = st.slider("Fatigue Level", 1, 5, 3)
    prediction_type = st.selectbox("Prediction Type", list(model_200.PREDICTION_TYPES))

    if not st.button("Predict 200m"):
        return
    try:
        result = model_200.predict_200(pr_100, pr_200, recent_200, pr_400, fly_30,
                                       fatigue, prediction_type, sex)
    except InputError as err:
        st.error(str(err))
        return
    if result is None:
        st.warning("Enter at least one mark to predict.")
        return
    for warning in result["warnings"]:
        st.warning(warning)
    st.subheader(f"Prediction for {name}")
    st.metric("Most Likely Race Time for 200m", f"{result['prediction']:.2f}")
    st.write(f"Likely range: **{result['range_low']:.2f} - {result['range_high']:.2f}**")
    st.caption(
        f"About {result['range_coverage']:.0%} of real races land in this range, measured on "
        "high school results. The range is wider when there's no 200 mark."
    )
    st.caption("This is an estimate based on available marks, not a guarantee. Use it as a coaching reference point.")
    st.subheader("Inputs Used")
    for label, value, weight in result["estimates"]:
        st.write(f"{label}: {value:.2f} (weight {weight:.0%})")
    if fly_30 is not None:
        st.caption("The flying 30 conversion is an early estimate until it can be checked against your team's results.")
    render_profile(profile_for({"100": pr_100, "200": pr_200, "400": pr_400}))


def wind_input(label):
    return st.number_input(f"{label} (m/s, + tailwind, - headwind)", min_value=-6.0, max_value=6.0,
                           step=0.1, value=None, placeholder="Leave blank if unknown")


def render_100():
    pr_100 = time_input("100m PR")
    pr_100_hand = st.checkbox("100m PR is hand-timed")
    pr_100_wind = wind_input("100m PR wind")
    recent_100 = time_input("Most Recent 100m")
    recent_100_wind = wind_input("Most Recent 100m wind")
    pr_200 = time_input("200m PR")
    pr_60 = time_input("Indoor 60m PR")
    pr_400 = time_input("400m PR")
    st.caption("Optional workout mark. It refines the prediction when entered; leave blank otherwise.")
    fly_30 = time_input("Flying 30m (hand time, ~30m run-in)")
    wind = wind_input("Expected wind")
    fatigue = st.slider("Fatigue Level", 1, 5, 3)
    prediction_type = st.selectbox("Prediction Type", list(model_100.PREDICTION_TYPES))

    if not st.button("Predict 100m"):
        return
    try:
        result = model_100.predict_100(pr_100, recent_100, pr_200, pr_60, pr_400, fly_30, pr_100_hand,
                                       wind, pr_100_wind, recent_100_wind, fatigue, prediction_type, sex)
    except InputError as err:
        st.error(str(err))
        return
    if result is None:
        st.warning("Enter at least one mark to predict.")
        return
    for warning in result["warnings"]:
        st.warning(warning)
    st.subheader(f"Prediction for {name}")
    st.metric("Most Likely Race Time for 100m", f"{result['prediction']:.2f}")
    st.write(f"Likely range: **{result['range_low']:.2f} - {result['range_high']:.2f}**")
    st.caption(
        f"About {result['range_coverage']:.0%} of real races land in this range, measured on past "
        "results. The range is wider when there's no 100 mark. Wind isn't in the range: most "
        "results don't record it."
    )
    st.caption("This is an estimate based on available marks, not a guarantee. Use it as a coaching reference point.")
    st.subheader("Inputs Used")
    for label, value, weight in result["estimates"]:
        st.write(f"{label}: {value:.2f} (weight {weight:.0%})")
    if wind or pr_100_wind or recent_100_wind:
        st.caption("The wind adjustment uses a published estimate (about 0.05 s per m/s), not your team's results.")
    if fly_30 is not None:
        st.caption("The flying 30 conversion is an early estimate until it can be checked against your team's results.")
    best_100 = pr_100
    if best_100 is not None:
        best_100 = model_100.still_air(best_100 + (model_100.HAND_TO_FAT if pr_100_hand else 0), pr_100_wind)
    render_profile(profile_for({"60": pr_60, "100": best_100, "200": pr_200, "400": pr_400}))


def mark_input(label, key):
    """A time typed as m:ss.xx or seconds. Returns seconds or None; shows an error if unreadable."""
    text = st.text_input(label, key=key, placeholder="e.g. 2:05.40")
    try:
        return parse_time(text)
    except ValueError:
        st.error(f"Couldn't read {text!r} as a time. Use m:ss.xx, e.g. 4:52.10.")
        return None


def weeks_input(label, key, default):
    return st.number_input(label, min_value=0, max_value=52, value=default, step=1, key=key)


FAMILY_CHOICES = {"1600": ["1600m", "1500m", "mile"], "3200": ["3200m", "3000m", "2mile", "5000m"]}


def other_family_input(family, key):
    cols = st.columns([1, 2])
    code = cols[0].selectbox(f"{family} type", FAMILY_CHOICES[family], key=f"{key}_event",
                             format_func=model_middle.EVENT_NAMES.get)
    mark = cols[1].text_input(f"Best {model_middle.EVENT_NAMES[code]} (past 12 months)", key=key,
                              placeholder="e.g. 10:45.00")
    try:
        return code, parse_time(mark)
    except ValueError:
        st.error(f"Couldn't read {mark!r} as a time.")
        return code, None


def render_middle(group):
    if group == "1600":
        target = st.selectbox("Race to predict", ["1600m", "1500m", "mile"],
                              format_func=model_middle.EVENT_NAMES.get)
    else:
        target = "800m"
    name_t = model_middle.EVENT_NAMES[target]
    st.caption("Times as m:ss.xx. Any event in the same group counts: for the 1600, a 1500 or mile "
               "mark works too (it is converted).")
    races = []
    same_code = "800m"
    if group == "1600":
        same_code = st.selectbox("The athlete's marks below are", FAMILY_CHOICES["1600"],
                                 format_func=model_middle.EVENT_NAMES.get)
    best = mark_input(f"Best {model_middle.EVENT_NAMES[same_code]} (past 12 months)", "mid_best")
    best_weeks = weeks_input("Weeks since that best", "mid_best_w", 6)
    recent = mark_input(f"Most recent {model_middle.EVENT_NAMES[same_code]}", "mid_recent")
    recent_weeks = weeks_input("Weeks since that race", "mid_recent_w", 1)
    recent_indoor = st.checkbox("Most recent race was indoors", key="mid_recent_indoor")
    if best is not None:
        races.append(model_middle.Race(same_code, best, best_weeks * 7))
    if recent is not None:
        races.append(model_middle.Race(same_code, recent, recent_weeks * 7,
                                       "indoor" if recent_indoor else "outdoor"))
    st.subheader("Other events (optional)")
    pr_400 = mark_input("Best 400m (past 12 months)", "mid_400")
    if pr_400 is not None:
        races.append(model_middle.Race("400m", pr_400, 30))
    if group == "1600":
        pr_800 = mark_input("Best 800m (past 12 months)", "mid_800")
        if pr_800 is not None:
            races.append(model_middle.Race("800m", pr_800, 30))
    else:
        code, mark = other_family_input("1600", "mid_1600")
        if mark is not None:
            races.append(model_middle.Race(code, mark, 30))
    code, mark = other_family_input("3200", "mid_3200")
    if mark is not None:
        races.append(model_middle.Race(code, mark, 30))
    cols = st.columns([1, 2])
    xc_code = cols[0].selectbox("Cross country", ["xc:5000m", "xc:6000m", "xc:8000m"], key="mid_xc_event",
                                format_func=model_middle.EVENT_NAMES.get)
    xc = mark_input(f"Best {model_middle.EVENT_NAMES[xc_code]} (past 12 months)", "mid_xc")
    if xc is not None:
        races.append(model_middle.Race(xc_code, xc, 90))
    target_indoor = st.checkbox("Race to predict is indoors", key="mid_target_indoor")

    if not st.button(f"Predict {name_t}"):
        return
    try:
        result = model_middle.predict_middle(target, races, sex, target_indoor)
    except InputError as err:
        st.error(str(err))
        return
    if result is None:
        st.warning("Enter at least one mark to predict.")
        return
    for warning in result["warnings"]:
        st.warning(warning)
    st.subheader(f"Prediction for {name}")
    st.metric(f"Most Likely Race Time for {name_t}", format_time(result["prediction"]))
    st.write(f"Likely range: **{format_time(result['range_low'])} - {format_time(result['range_high'])}**")
    st.caption(f"About {result['range_coverage']:.0%} of real races landed in this range when the model "
               "was tested on athletes it had never seen (college club results; not yet checked on high "
               "school middle-distance races).")
    if result["equivalents"]:
        st.write("Equivalent times: " + ", ".join(f"{k} {format_time(v)}"
                                                    for k, v in result["equivalents"].items()))
    st.caption("This is an estimate based on race marks only, not a guarantee. Workout inputs for middle "
               "distance will be added once they can be checked against your team's results.")
    st.subheader("Inputs Used")
    for line in result["inputs_used"]:
        st.write(line)
    render_profile(profile_for(result["profile_marks"]))


if event in ("800m", "1600m"):
    render_middle(event.removesuffix("m"))
    st.stop()
if event == "200m":
    render_200()
    st.stop()
if event == "100m":
    render_100()
    st.stop()

pr_100 = st.number_input(
    "100m PR",
    min_value=0.0,
    step=0.01,
    value=None,
    placeholder="Enter time"
)
pr_200 = st.number_input(
    "200m PR",
    min_value=0.0,
    step=0.01,
    value=None,
    placeholder="Enter time"
)
pr_400 = st.number_input(
    "Current 400m PR",
    min_value=0.0,
    step=0.01,
    value=None,
    placeholder="Enter time"
)

recent_400 = st.number_input(
    "Most Recent 400m",
    min_value=0.0,
    step=0.01,
    value=None,
    placeholder="Enter time"
)
relay_400_split = st.number_input(
    "Recent 4x400 Relay Split",
    min_value=0.0,
    step=0.01,
    value=None,
    placeholder="Enter time"
)
special_distance = st.selectbox(
    "Recent Special Endurance Distance",
    [150, 200, 300],
    index=None,
    placeholder="Choose distance",
    format_func=lambda d: f"{d}m",
)

special_time = st.number_input(
    "Recent Special Endurance Time",
    min_value=0.0,
    step=0.01,
    value=None,
    placeholder="Enter time"
)
goal_400 = st.number_input(
    "Goal 400m Time",
    min_value=0.0,
    step=0.01,
    value=None,
    placeholder="Enter time"
)
fatigue = st.slider("Fatigue Level", 1, 5, 3)
prediction_type = st.selectbox(
    "Prediction Type",
    [
        "Current Fitness",
        "Championship/Tapered",
        "Next Season Potential"
    ]
)

if st.button("Predict 400m"):

    profile = profile_for({"100": pr_100, "200": pr_200, "400": pr_400})
    try:
        result = predict_400(
            pr_100,
            pr_200,
            pr_400,
            recent_400,
            relay_400_split,
            special_distance,
            special_time,
            fatigue,
            prediction_type,
            sex,
            NEXT_SEASON_GAIN_400[profile["biggest_gap"]] if profile else None,
        )
    except InputError as err:
        st.error(str(err))
        st.stop()

    if result is None:
        st.warning("Enter at least one mark to predict.")
    else:
        prediction = result["prediction"]
        estimates = result["estimates"]

        for warning in result["warnings"]:
            st.warning(warning)

        st.subheader(f"Prediction for {name}")
        st.metric("Most Likely Race Time for 400m", f"{prediction:.2f}")
        st.write(f"Prediction Type: {prediction_type}")
        if prediction_type == "Next Season Potential":
            st.caption(
                "Next Season Potential assumes consistent training, healthy development, and improvement in the athlete's biggest improvement opportunity over roughly one year."
            )

        st.write(f"Likely range: **{result['range_low']:.2f} - {result['range_high']:.2f}**")
        st.caption(
            f"About {result['range_coverage']:.0%} of real races land in this range, "
            "measured on past results. The range is wider when there's no 400 mark."
        )
        st.caption("This is an estimate based on available marks, not a guarantee. Use it as a coaching reference point.")

        st.subheader("Inputs Used")

        for label, value, weight in estimates:
            st.write(f"{label}: {value:.2f} (weight {weight:.0%})")

        render_profile(profile)

        if goal_400 is not None:
            st.subheader("Goal Time Targets")

            targets = goal_targets(prediction, goal_400, pr_200, special_distance, special_time, sex)

            st.write(f"To target **{goal_400:.2f}**, the most useful supporting marks are likely:")

            st.write(f"200m speed: around **{targets['suggested_200']:.2f}**")
            st.write(f"300m special endurance: around **{targets['suggested_300']:.2f}**")

            st.caption(
                "These are development targets based on the athlete's current profile, not strict requirements."
            )

            if targets["status"] == "within":
                st.success("This goal is within or below the current projection range.")
            elif targets["status"] == "close":
                st.info("This goal is close. It likely requires a strong race, good competition, and clean execution.")
            elif targets["status"] == "aggressive":
                st.warning("This goal is aggressive. It may require improvement in speed, speed endurance, or race execution.")
            else:
                st.error("This goal is a longer-term target based on the current profile.")
