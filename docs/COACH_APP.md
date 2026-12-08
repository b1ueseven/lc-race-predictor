# Coach web app

The coach-facing app: team login, roster with spreadsheet import, athlete
profiles, race and workout logging, and predictions, ranges and the
Biggest Improvement Opportunity that update on every new mark, with
history kept per season.

```
api/coach_api/       FastAPI server (Python), uses racepred/ for every number
  models.py          Tables: teams, coaches, seasons, athletes, marks, workouts, mileage, prediction snapshots
  predictions.py     How logged marks become model inputs (read this first)
  importer.py        CSV/Excel import: roster, past results, workout log, mileage
  feeds.py           Hook for a licensed results feed (interface only)
  routers/           HTTP endpoints
web/                 Next.js app (TypeScript)
tests/coach_api/     API tests
```

## Run it on a laptop

```
pip install -r requirements-dev.txt
cd api && PYTHONPATH=..:. uvicorn coach_api.main:app --reload --port 8000
# second terminal
cd web && npm install && npm run dev
```

Open http://localhost:3000, choose "Set up a team". Data goes to
`api/data/coach.db` (SQLite, git-ignored).

## How predictions are made from logged marks

All from `racepred` (the same models as the Streamlit app), as of a date,
using the past year of marks:

| Model input | Taken from |
|---|---|
| PR | best race in that event in the past year |
| Recent | most recent race in that event |
| 4x400 split | most recent 400 relay split |
| Flying 30 (100/200) | best rep of the most recent flying 30 workout, past 6 weeks |
| Special endurance (400) | best rep of the most recent 150/200/300 special endurance set, past 6 weeks |
| 800/1600 | every 400-5000 track race and XC 5K/6K/8K race in the past year |

Sprint hand times get +0.24 s (55-200) or +0.14 s (400) before use. In
spreadsheet imports, a sprint time given to tenths is treated as hand
timed unless a timing column says otherwise. Other workout types and
mileage are stored, not yet used: they will be fitted once a season of
logs sits next to race results.

After every change (new race, edit, delete, workout, import) the app
saves a prediction snapshot in the current season. Each athlete page also
shows "Prediction vs result": what the app would have predicted before
each race this season, replaying today's models on the marks logged
before that race.

Seasons run Aug 1 - Jul 31 (fall XC, winter indoor, spring track).

## Student privacy

* Coaches only; athletes have no logins. Every query is filtered by team.
* Stored per athlete: name, Boys/Girls, grad year, event group, optional
  team athlete ID and notes, and what coaches log. No birthdates, contact
  details or school IDs.
* "Download all data" and "Delete athlete" (removes every row about them)
  on each athlete page.
* Login is an httpOnly, SameSite cookie; API responses are `no-store`.

## Production (not set up yet)

* Database: set `DATABASE_URL` to the Supabase Postgres connection string
  (`postgresql+psycopg://...`). Tables are created on start; add Alembic
  migrations before the first schema change after launch.
* Auth: `AUTH_MODE=local` keeps accounts in the database (needs
  `SECRET_KEY` and `COOKIE_SECURE=1`). `AUTH_MODE=supabase` accepts
  Supabase Auth tokens (`SUPABASE_JWT_SECRET`); the sign-in screens would
  then move to Supabase's client.
* Web: `API_URL` points the Next.js `/api` proxy at the API server.

## Results feed

`feeds.py` defines the adapter interface and the upsert: marks from a
feed are keyed by `(source="feed:<provider>", source_ref=<result id>)` and
matched to athletes through `Athlete.external_ids`. Coach-entered marks
are never changed by a feed. No provider is connected.
