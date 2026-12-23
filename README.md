# Lewis & Clark race predictor

A track and field performance prediction engine for coaches. It starts
from the original 400m predictor and will grow to cover 60m through
10,000m.

## Layout

```
app.py                       Streamlit app: 400m, 200m, 100m, 800m and 1600m predictors
racepred/
  marks.py                   Parse and format times and field marks
  models/baseline_400.py     The original hand-tuned 400m model (the baseline)
  models/fitted_400.py       400m model fitted to data, by sex, with an 80% range
  models/model_200.py        200m model (fitted conversions, optional workout inputs)
  models/model_100.py        100m model (fitted conversions, hand-time and wind adjustments)
  models/sprint_reps.py      120/150/200/300 workout reps as a small nudge to the 100/200 (guessed sizes)
  models/fitted_middle.py    800m and 1600m models fitted to race data (1500/mile, 3000-5000 converted)
  models/model_middle.py     800m/1600m/1500m/mile predictions from a coach's entered marks
  insight/profile.py         Event profile: each event vs what the other events predict
  models/params/             Saved parameters for fitted models
  db/schema.sql              Results database schema (SQLite now, Postgres-ready)
  db/__init__.py             Event catalogue, connect, init, delete a source
  ingest/nrcd.py             Load the National Running Club Database export
  validation/backtest.py     Score the baseline on real race history
  validation/fit_400.py      Fit the 400m model and compare it with the baseline
  validation/backtest_200.py Score the 200m model on NRCD and an optional team CSV
  validation/backtest_100.py Score the 100m model on NRCD and an optional team CSV
  validation/fit_middle.py   Fit and test the 800m and 1600m models (optional team CSV)
  validation/profile_check.py Fit the event profile and test whether its gaps predict improvement
  validation/splits.py       Stable by-athlete train/test split for fitted models
reports/                     Backtest results
tests/                       pytest suite (includes a frozen copy of the original model)
docs/DATA_SOURCES.md         Licence status of every data source
server/coach_api/               Coach web app API (FastAPI): login, roster, logging, live predictions
web/                         Coach web app front end (Next.js)
docs/COACH_APP.md            How to run the coach app and how it uses the models
```

## Run the app

```
pip install -r requirements.txt
streamlit run app.py
```

## Run the tests

```
pip install -r requirements-dev.txt
python -m pytest
```

## Build the results database and run the backtest

The raw data is not in this repo. Download the NRCD export (see
docs/DATA_SOURCES.md), then:

```
python -m racepred.ingest.nrcd --src /path/to/nrcd --db data/results.db
python -m racepred.validation.backtest --db data/results.db --out reports/backtest_400_baseline.md
python -m racepred.validation.fit_400 --db data/results.db --out reports/fitted_400_v1.md \
    --params racepred/models/params/fitted_400_v1.json
python -m racepred.validation.fit_middle --db data/results.db --out reports/model_middle_v1.md --save-params
```

## Rules for data

* Never load scraped Athletic.net data. Its terms forbid scraping and
  commercial use; it can only come in under a licence.
* Every row records its source, and `delete_source()` removes a source
  completely, so data can be pulled if a licence changes.
* No athlete names are stored for public datasets.

## The baseline model

`racepred/models/baseline_400.py` is the original model with its numbers
unchanged (a test checks this against a frozen copy). Any new model has to
beat it, and the simple "last 400" benchmark, on the backtest before it
replaces it.
