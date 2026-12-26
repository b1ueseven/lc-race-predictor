# Coach web app

The coach-facing app: team login, roster with spreadsheet import, athlete
profiles, race and workout logging, and predictions, ranges and the
"Furthest Behind Other Events" comparison that update on every new mark, with
history kept per season.

```
server/coach_api/       FastAPI server (Python), uses racepred/ for every number
  models.py          Tables: teams, coaches, seasons, athletes, marks, workouts, mileage, prediction snapshots
  predictions.py     How logged marks become model inputs (read this first)
  coach_inputs.py    Coach formulas, locked coach picks, and scoring every source against results
  importer.py        CSV/Excel import: roster, results, workout log, mileage
  athletic.py        Paste import of a team's Athletic.net season page
  meet_results.py    Paste import of one meet's results page
  race_dates.py      Which meet each race on a season page was most likely run at
  fix_dates.py       Fix Dates: real dates for estimated races, many at once
  routers/practices.py  Log one workout for many athletes (the Workouts page)
  feeds.py           Hook for a licensed results feed (interface only)
  routers/           HTTP endpoints
web/                 Next.js app (TypeScript)
tests/coach_api/     API tests
```

## Run it on a laptop

```
pip install -r requirements-dev.txt
cd server && PYTHONPATH=..:. uvicorn coach_api.main:app --reload --port 8000
# second terminal
cd web && npm install && npm run dev
```

Open http://localhost:3000, choose "Set up a team". Data goes to
`server/data/coach.db` (SQLite, git-ignored).

## How predictions are made from logged marks

All from `racepred` (the same models as the Streamlit app), as of a date,
using the past year of marks:

| Model input | Taken from |
|---|---|
| PR | best race in that event in the past year |
| Recent | most recent race in that event |
| 4x400 split | most recent 400 relay split |
| Flying 30 (100/200) | best rep of the most recent flying 30 workout, past 6 weeks |
| Special endurance (400) | best rep of the most recent 150/200/300 special endurance or time trial set that counts, past 6 weeks. A training rep only counts when it is faster than the other marks suggest |
| Sprint reps (100/200) | fastest 120, 150, 200 and 300 rep from special endurance, speed endurance, acceleration and time trial workouts, past 6 weeks |
| 800/1600 | every 400-5000 track race and XC 5K/6K/8K race in the past year |

Sprint hand times get +0.24 s (55-200) or +0.14 s (400) before use. In
spreadsheet imports, a sprint time given to tenths is treated as hand
timed unless a timing column says otherwise. Other workout types and
mileage are stored, not yet used.

Sprint reps nudge the 100 by at most 0.10 s and the 200 by at most 0.20 s
(`racepred/models/sprint_reps.py`). Shorter reps count more for the 100,
longer ones for the 200. A coach can log an effort level (50-100% of the
athlete's top speed for that distance): the rep then counts as time x effort,
with less pull the easier it was (none at 75% or below), and it also nudges the
400 by at most 0.40 s in place of the original special endurance conversion.
The athlete page shows what workouts changed under each event, such as
"Workouts: 0.04 faster (150s on 12/20/26)": the prediction minus the one the
same races give with no workouts, and the workout behind most of it.
The Fatigue menu on the athlete page is the original 400 model's setting: each
step from 3 moves the 400 by 0.25 s, the 200 by 0.12 s and the 100 by 0.06 s.
It is a what-if and isn't saved. Picking a fatigue level, Championship/Tapered or Next Season Potential
shows a line saying how much it moves each event and that the amount is an estimate (`predictions._setting_notes`; only
the 800/1600 next season formulas are fitted on results). Track events with no model, such as hurdles and the 3200, are
named under the predictions (`unpredicted`). The fatigue logged with a workout is stored
but not used yet. The sizes start as guesses and are
learned once enough races follow logged workouts (see "How the models learn from every team"). Training reps only count when they are faster than
the other marks suggest, because a controlled rep says little about top
speed; time trials count both ways. Reps are treated as hand timed (+0.24 s)
unless logged as FAT, and running starts are left out.

After every change (new race, edit, delete, workout, import) the app
saves a prediction snapshot in the current season. Each athlete page also
shows "Prediction vs. Result": what the app would have predicted before
each race this season, replaying today's models on the marks logged
before that race.

Seasons are cross country, indoor and outdoor for each school year
(e.g. "2026 Cross Country", "2026-27 Indoor", "2027 Outdoor"). A race goes
in the season of its venue, so an indoor meet in March is still indoor.
Workouts and mileage have no venue, so they go by date: Aug 1-Dec 9 cross
country, Dec 10-Feb indoor, Mar-Jul outdoor. Log a Race uses the same dates
to choose Where, and follows the race date until the coach picks it. Predictions still look back a
full year across seasons.

The team has a current season (Roster > Change Season; behind Filter on phones). Automatic follows the
calendar; a coach can pick any season instead (say, stay on cross country
into December), and that choice is what the roster's season bests,
athlete pages and coach formulas use. Seasons can be added ahead of time
(Add season), and an empty one can be removed. Screens show names with
"Season" on the end ("2026-27 Indoor Season"); the stored name has no
suffix. The choice is kept in its own table, `team_season_choice`, so
the start-up table creation adds it without changing existing tables.

## Logging a practice

The Workouts page (`web/app/workouts/page.tsx`) logs one workout for everyone who ran it. The coach types the workout
(`3x300`, `300 200 150`, `2x300 + 2x150`), ticks names by event group or repeats a recent workout with the same
athletes, and types the times or pastes a list of names and times.

* Reading what was typed is in `web/lib/practice.ts`, tested by `npm test`. Times don't need punctuation: 382 for a 300
  is 38.2 and 235 for an 800 is 2:35, whichever reading a person could run for that distance.
* Each athlete's set is an ordinary `workouts` row. Rows saved together share a source of `practice:<id>`, and the
  browser makes the id, so saving again after a lost connection replaces the practice instead of doubling it. Fix Times
  works the same way. Workouts logged on an athlete's page or imported aren't listed there.
* Unsaved times are kept in the browser (athlete ids and times, no names) until they're saved or cleared.
* The workout type is suggested from the distance, and from whether most of the athletes ticked are distance runners. It
  matters, because only some types count toward predictions.
* Ticked athletes with no times are left out, unless nobody has times (a tempo run), which saves who ran it.

## Roster

One line per athlete, with one column per event so times line up. **Predicted**
and **Season Bests** switch which times show. Column headers sort (blanks always
last), including each event's. Choosing an
event keeps only athletes who have raced it and ranks them by the app's time.
The list is split into sections by event group (someone with two groups is in
both), by boys and girls, or not at all; the choice is kept in that browser.
Choosing an event switches event group sections to boys and girls, so one
ranking isn't cut into pieces.
On phones the filters, sort, sections and season sit behind **Filter**.

The predictions are worked out when the page loads (`services.live_summaries`), so the roster and the home page
always match the athlete page. The saved snapshots are history only.

### Event groups

Four groups: Sprints, Mid Distance, Distance and Hurdles (`server/coach_api/groups.py`). An athlete's group fills in from
the races they ran most in their last year of racing, and follows them as they race. The 1500, 1600 and mile go with
the 800 or the 3200, whichever the athlete races more. Cross country decides only for athletes with no track races
that year. A coach can pick a group instead, and add a second one, under Edit Athlete; Automatic goes back to the races.

The pick is `athletes.event_group` and the second group is `athlete_second_groups`. The column used to be free text, and
spreadsheets still fill it, so "400" or "sprint" reads as Sprints, and "Throws" stays as typed.
Groups are for sorting and summaries only; they never change a prediction.

## Checks on what gets logged

* A time faster than anyone has run the event, or more than six times the record, is refused wherever races are
  logged or imported (`events.time_problem`), with a hint to use a colon: 2.05 for 2:05 would wreck every
  prediction. Pasted pages skip the line and say so.
* Races and workouts can't be dated in the future (one day's grace for time zones) or before 2000.
* Excel turns a typed 18:05 into a clock time. The spreadsheet import reads it as 18 minutes 5 seconds.
* Re-importing a roster changes only the columns in the file. Blank cells leave what's there.
* A coach's email can belong to one team. Adding back a coach who was removed sets the new temporary password.

## Accounts and passwords

* **Change Password** is on the account page (`/account`), opened from the coach's name in the top bar or
  their row on Team Settings. It needs the current password and logs the coach out everywhere else.
* A password typed by a head coach (Add a Coach, or **Reset Password** on Team Settings) is temporary.
  The API refuses everything else until the coach has chosen their own.
* A head coach can reset any other coach on the team.
* **Reset by email** (`/forgot-password`, `/reset-password`): the link works once, for 60 minutes, and any newer
  password stops it. Using it logs the coach in there and out everywhere else. The answer is the same, and takes
  as long, whether or not the email has an account, so a failed send only shows in the API's logs. At most 3 emails
  an hour per address. Until email is set up (docs/DEPLOY.md), the login page points to a head coach instead.
* **Sending email**: `mailer.py`, through Resend. Build every email with `mailer.message` and send it with
  `mailer.send`; check `mailer.ready()` first. Links use `mailer.app_link`, never the request's host.
* Wrong passwords: 5 tries, then a wait of up to 15 minutes (`login_limit.py`). Tries are counted in the
  database, per email. A browser that has logged in to the account before has its own count, so someone else's
  guesses don't lock the coach out there. A reset clears the wait. The current-password box has the same limit.
* Each login carries the account's `session_version`; a new password raises it, which ends older logins.

## Founding teams and sign-up

A new team gets in one of two ways, and the owner switches between them on the **Founding Teams** page
(`/founding`, in the Coaches menu). Only the coach whose login email is `OWNER_EMAIL` sees it.

* **Requests off** (the start): `/login?signup` sets up a team with the invite code (`SIGNUP_CODE`).
* **Requests on**: the invite code stops working. A coach asks for a spot at `/join`, the owner presses Approve,
  and the coach sets up the team from a one-time link (`/join#<token>`). Turning requests off again brings the
  invite code back, so leave `SIGNUP_CODE` set: with requests off and no code, anyone can set up a team.

Rules (`server/coach_api/founding.py`):

* Spots taken = founding teams + approved coaches who haven't set up yet. When every spot is taken, Approve is
  refused and the waiting requests are the waitlist. Taking back an unused spot or adding spots lets the next one in.
* The owner's own team carries the Founding Team mark but takes no spot and has no free date. Teams that used an
  invite code aren't founding teams and take no spot.
* `founding_teams` keeps the day each team started and `free_until`. Nothing charges or shuts off on that day yet;
  a payment system should read it. The length comes from the offer when the coach was approved, so changing the
  offer (spots and free months, on the same page) never shortens what someone was promised.
* A founding team sees a small Founding Team mark on its home page and its free date in Team Settings.
* Declining a request, or setting up the team, deletes the request.
* When the email service (`mailer.py`) is set up, the owner is emailed about new requests (up to 20 a day) and an
  approved coach is emailed their link. Without it, the page has Email Link and Copy Link buttons.

## Coach formulas and coach picks

Decision support next to the app's model; neither ever changes the model.

* **Formulas** (Formulas page, shared by the team's coaches): a coach's own
  conversion, `target = multiplier x source mark + offset`, e.g.
  400 = 200 season best x 2 + 4.5. The source mark is the season best
  (races in the current XC/indoor/outdoor season), the PR (best race ever
  logged) or the most recent race, after the usual sprint hand-time
  conversion. A formula can apply to boys, girls or both, and be turned off.
* **Picks** (athlete page): a coach's own predicted mark for one event on
  one race day, saved with who entered it and when. It can be changed until
  it locks: when the race day has passed (in `TEAM_TIMEZONE`, default
  America/Los_Angeles) or a result in that event on that day is logged.
  Locked picks can't be changed or deleted (except by deleting the athlete).
  Picks are in the athlete's data download.
* **Prediction vs result** replays the model and each formula on the marks
  logged before each race, puts the locked pick beside them, and sums up
  per event: average miss, which way it leans, and how often each was the
  closest.

## Track record

The **Track Record** page (`GET /track-record`, `server/coach_api/track_record.py`, web `app/track-record/`) scores the
app over the whole team: every logged 100/200/400/800/1600 against the Current Fitness prediction going into that day,
from the same replay as "Prediction vs result". Filters: season, event, boys or girls. Inactive and graduated athletes count.

* **Average miss** is in seconds within one event and a share of the race time when events are mixed.
* **In range** should be near 80%, which is what the range is built to hold. How wide it is depends on event, sex, the
  athlete's speed and whether they've raced the event more than once (`racepred/models/likely_range.py`), or on the
  first-race-of-the-season fit until the event is raced that season. Refit after the models change with
  `python -m racepred.validation.likely_range --hs data/hs_athletic.db --out reports/likely_range_v1.md --weights-out racepred/models/likely_range_weights.json`,
  then rerun the two reports below. The nightly learning never changes these ranges.
* **By Athlete** splits the same races four ways, one at a time: when they last ran the event (earlier this season, a
  previous season within the past year, never or over a year ago, so predicted from other events), grade that school year
  (needs a graduation year), boys and girls, and speed (thirds of the team's races in each event and sex, by predicted
  time, never by result). Under the two tables, closed, is the same split on ten high school teams (`BY_ATHLETE` in
  `web/lib/front-numbers.ts`, from `reports/accuracy_by_group_v1.md`; see below).
* **Gressen vs. Other Predictions** compares, always on the same races as the app: the athlete's best time of the
  past year, race results alone (the prediction without any workouts, on races where workouts changed it), each active
  coach formula, and the coach's locked predictions.
* **Saved Before Race Day** comes first on the page and has its own tab under Individual Races, listed with the
  prediction stored then rather than today's. It counts only
  races where a prediction snapshot was stored before race day (and before the result was logged). Races with estimated
  dates are left out of it. All other numbers are today's model looking back, and the high school correction was fitted on
  2023-2026 seasons of ten teams, so those seasons can flatter it slightly. How This Works on the page says so.

To redo the ten-team split after the models change, then copy its rows into `BY_ATHLETE`:

```
python -m racepred.validation.by_group --hs data/hs_athletic.db --out reports/accuracy_by_group_v1.md
```

Replays are kept in memory per athlete until that athlete's marks or workouts change. The page is opened
from the Coaches menu in the top bar.

## Progress charts

The athlete page has three tabs, Predictions, Progress and History, kept in the address as `?tab=`. Log a Race opens
above them, from the top of the page. Progress is one panel (`components/ProgressChart.tsx`, data
from `GET /athletes/{id}/progress`, built in `server/coach_api/progress.py`).
Pick an event and the chart goes race by race: each race gets its own evenly
spaced slot (a summer with no races takes no room), grouped by season. In
each slot:

* the app's range going into that race (shaded bar) and its prediction
  (short line): today's models replayed on the marks logged before that race
  day, the same replay as "Prediction vs result",
* the actual time (dot), joined to the prediction by a thin line, and to the
  season's other races by the athlete's line, colored by that season's trend
  (see "Team home page"),
* a last "Now" slot with today's Current Fitness and range.

Relay splits are left out; hand times are plotted with the FAT adjustment.
Cross country and events the app doesn't predict show races only. Faster is
higher. With many races the chart scrolls sideways and the time axis stays
put. Above the chart: best, change between the first and latest season
bests of the main season kind, and how often the athlete was faster than
predicted. Below: a season table with each season's trend.

Current Fitness after a long gap is slower and wider than the last race's
range on purpose: the middle-distance model counts days since the last race,
and the high school correction treats the next race as a season opener. In
every event the range stays wider until the athlete has raced it this season
(August to July, so an indoor race counts), because the first race of a season
is the hardest to call; the 100 and 200 predictions also shift slightly, toward
slower for athletes with many races last year. Measured on 10 high school
teams, see reports/season_openers_v1.md. The panel says so when the last race is more than two months old.

## Meet planner

The **Meets** page lists upcoming and past meets. On a meet:

* **Entries.** Each event is one line with its top three; tap it to open. Add Entries is at the top: pick an event and Boys or Girls to see every active athlete ranked by predicted time (events without a
  model, such as hurdles or the 3200, are ranked by season best, then best of the past year). Tick athletes to enter
  them. Each entry shows the app's Predicted time and range, the coach's own prediction (Lock In right on the meet page;
  it is the same record as on the athlete page and locks the same way), season best and best of the past year.
* **Upcoming vs past.** An upcoming meet predicts from today's marks. Once the meet day comes, predictions use only
  races logged before it. From meet day on, results lead: a summary (results in, PRs, how many were faster than predicted, how many
  landed in range), then each event ranked by result. A missing result can be typed right in the table; it is saved as a
  race on the athlete's page (date, venue and name come from the meet) and can be undone there. Outdoor sprints also get an
  optional Wind box once a time is typed. PR means faster than
  every earlier logged race in the event, so a first race isn't one. PRs are listed by name under the summary, counted
  on each event's line and tagged in green in the table. Events with two or more results also get a strip with
  every result to scale. On past meets the range shows only for a result outside it. Add Entries moves to the bottom after meet day.
* **Too close to call.** On an upcoming meet, two entries next to each other are joined by a bracket when the gap between
  their predicted times is under 0.2 of their two range widths combined (`web/lib/close.ts`). For teammates that close, the
  faster predicted one ran faster only 63% of the time, against 96% for the rest (`python -m racepred.validation.close_calls`,
  `reports/close_calls_v1.md`). A full relay names anyone left off who has raced the leg distance and is that close to its slowest leg.
* **Championship meet.** Uses Championship/Tapered for 100/200/400 and Current Fitness for 800/1600.
* **Relays.** 4x100, 4x200, 4x400 and 4x800, teams A to D. Each is one line with its names and estimated time; tap it
  to change legs. "Fill Fastest 4" puts the four fastest predicted athletes
  in the leg distance on the relay, fastest first, skipping anyone on another team in the same relay (and, if ticked,
  anyone on any other relay at the meet). The coach sets the order. The estimate is the sum of leg predictions with a
  running-start allowance taken off legs 2 to 4 (defaults in `meets.RUNNING_START`: 4x100 0.7 s, 4x200 0.5 s, 4x400
  0.6 s, 4x800 -1.0 s, i.e. the 4x800 adds time; editable per relay). Measured on high school crews from the team
  season pages: `python -m racepred.validation.relay_gain --raw <raw folder>`, results in `reports/relay_gain_v1.md`. Each leg also shows the athlete's last
  logged relay split.
* **Event limit.** Individual events plus relays per athlete, 4 by default (NFHS and WIAA: "may not compete in more than
  four events (individual and/or relays) total"). Any coach can change it for the team on a meet page (table
  `meet_rules`). Athletes over it are listed at the top of the meet with their events. It warns and never blocks, since
  alternates may be listed on relays. "Fill Fastest 4" passes over anyone already at the limit and names them.

Code: `server/coach_api/meets.py`, `routers/meets.py` (tables `meets`, `meet_entries`, `meet_relays`), web
`app/meets/`.

### Importing meets

**Import Meets** on the Meets page takes the team calendar's Subscribe link, its downloaded .ics file, or
a copied schedule, and shows every meet before saving. Athletic.net pages are never scraped and no login is asked for.

* The link is saved for the team. It is fetched when a coach opens the import page or presses Check for Changes, and by
  the weekly check, only from athletic.net or calendar.google.com (`calendar_import.HOSTS`).
* **Weekly check.** Every saved link is checked Tuesdays between 5 and 6 PM Pacific (`calendar_check.py`, called by the
  crons in `vercel.json`). It never changes a meet: new, moved, renamed and canceled meets show as a notice on Home and
  Meets until a coach reviews or dismisses them. A change that was reviewed isn't raised again unless the calendar
  changes again. A check that fails is mentioned on Meets. Set `CRON_SECRET` to let only the scheduler call it.
* Importing again doesn't duplicate or delete meets, and never touches entries, relays, notes, track or the
  championship tick. A new date or name on the calendar is offered as an update, unless results are logged for the meet.
  When a meet moves, the coaches' own predictions for its entries move with it. A name or date a coach changed in the
  app stays until the calendar's own value changes.
* A similar name on the same day, or the same name within three weeks, is shown as a likely match to confirm.
* Past meets, cross country and events such as practices are listed but not ticked. Indoor or outdoor and Championship
  are guessed from the date and name.
* Athletic.net can link a meet to last year's page until the host sets up the new one, which gives last year's date. The
  day on the team's own calendar is used instead, with a note to check it.
* The app holds one date per meet, so a longer meet gets its first day and "Runs through ..." in its notes.
* A pasted date without a year goes in the current school year (from June on, fall dates mean the coming fall).

Code: `server/coach_api/calendar_import.py`, `routers/calendar.py` (tables `team_calendars`, `meet_calendar_refs`,
`calendar_checks`), web
`app/meets/import/`.

## Student privacy

* Coaches only; athletes have no logins. Every query is filtered by team,
  so a coach sees only the rosters of teams they belong to.
* The models learn from every team's data by default (see "How the models learn
  from every team"). What they keep is totals: no names, athletes or teams. The
  export for trying new ideas (`server/coach_api/training.py`) has no names,
  athlete IDs, notes, meet names or team names; each athlete and team is a keyed hash. A head coach can switch
  their team out on Team Settings, and the sign-up form says so.
* Stored per athlete: name, Boys/Girls, grad year, event group, optional
  team athlete ID and notes, and what coaches log. No birthdates, contact
  details or school IDs.
* "Download All Data" and "Delete Athlete" (removes every row about them)
  on each athlete page.
* **Download Team Data** and **Delete Team** on Team Settings, head coaches only (`server/coach_api/team_data.py`,
  `routers/team_data.py`). The download is a ZIP of spreadsheets with every row about the team, except passwords, the
  addresses of shared reports, and the banner and logo. Deleting needs the team's name and the coach's password. It
  removes every row at once, including every coach's account, and a founding team's spot opens up. It can't be undone.
  The team with the `OWNER_EMAIL` account can't be deleted from the page.
* Both go by a table's `team_id`, `athlete_id`, `meet_id` or `workout_id`. A new table needs one of those with
  `ondelete="CASCADE"`; `tests/coach_api/test_team_data.py` fails if it has none.
* The nightly learning stores only totals (`model_updates`), with no athlete or team in them. Deleting a team
  removes its rows but not its influence on the models, which stays as totals in `kept_totals` (see "How the models
  learn from every team"). Deleting doesn't touch season pages pasted in to build the models, or database backups the
  host keeps.
* Removing a coach deletes their account. What they logged stays, without their name.
* Login is an httpOnly, SameSite cookie; API responses are `no-store`.

## Shareable athlete report

Athlete page > **Share Report** opens a one-page report (`server/coach_api/report.py`,
`web/components/AthleteReport.tsx`): personal records, season bests by season,
projected times (Current Fitness with the likely range, and Championship/Tapered,
only for events raced in the past year), optional Furthest Behind Other Events (compares
current marks, not a forecast of improvement)
and an optional coach's note. **Print / Save PDF** prints it on one US Letter page.

The coach chooses what it shows: first name and last initial (default) or full name, meet
names, projected times (off by default, since they can be slower than a PR), Furthest
Behind Other Events (off by default). It never
shows the athlete ID, notes, workouts, mileage or coach picks.

**Share links** (`routers/share.py`, table `share_links`) open the report at
`/r/<token>` without a login. The token is 32 random URL-safe characters. A link:

* keeps the options and note it was made with, and shows live marks;
* expires after 1 week, 30 days (default), 90 days or 1 year;
* stops working at once when a coach turns it off, when the athlete is made
  inactive, or when the athlete is deleted (the link is deleted with them);
* counts views, so coaches can see whether it was opened;
* is sent with `X-Robots-Tag: noindex` and `Referrer-Policy: no-referrer`.

Team Settings lists every link the team has made, with **Turn Off** and
**Turn Off All**. Any coach on the team can make or turn off links.

## Production

Step-by-step account setup: docs/DEPLOY.md. In short:

* Database: `DATABASE_URL` = Supabase's transaction pooler string (port
  6543; `postgres://` is accepted). The API uses no client-side pool and no
  prepared statements, as the pooler needs. Tables are created on start;
  add Alembic migrations before the first schema change after launch.
  The API tests also pass on Postgres 16 (`TEST_DATABASE_URL=...`).
* API on Vercel: a project rooted at the repo root. `pyproject.toml`
  lists its dependencies and points `[tool.vercel] entrypoint` at
  `server.coach_api.main:app`.
* Web on Vercel: a second project with Root Directory `web`.
* Auth: `AUTH_MODE=local` keeps accounts in the database (needs
  `SECRET_KEY` and `COOKIE_SECURE=1`). `AUTH_MODE=supabase` accepts
  Supabase Auth tokens (`SUPABASE_JWT_SECRET`); the sign-in screens would
  then move to Supabase's client.
* Web: `API_URL` points the Next.js `/api` proxy at the API server.

### When something doesn't load

Vercel can turn requests away before they reach Gressen (429, or a browser
check) when one address sends many at once, and a school's coaches often share
one address. So:

- Links to a single athlete or meet use `prefetch={false}`. Without it, a page
  quietly loads every athlete it lists: scrolling the demo's Home once sent 34
  extra requests.
- `web/lib/api.ts` asks again up to twice, after about 1 and 3 seconds, when
  loading is turned away or the connection drops. Saves are never sent twice.
- After that the coach sees a plain message and, for something that didn't
  load, a Try Again button (`components/LoadError.tsx`). Errors Gressen itself
  sends keep their own words.

To see what Vercel turned away, open **Firewall** in both `coach-web` and
`coach-api`.

## Pasting a season from Athletic.net

Import > **A Season from Athletic.net** (`/import?from=athletic`) takes a team's season results page copied
by hand from Athletic.net (one sex, one season). Nothing is fetched from
Athletic.net, whose terms forbid automated collection.

- Event Progress is a paid (Team Supporter) report on Athletic.net. Teams
  without it use One Meet's Results or a spreadsheet, below.
- The page gives each athlete's times per event in race order. It doesn't say
  which meet each one was run at, but the whole page (Ctrl+A) ends with a
  **Meets** list of every meet's date and name. Each event's table also has one
  column per meet the event was run at, and the tabs after an athlete's season
  best show which column their first race is in.
- **Estimated dates.** Races from the first paste go on the likeliest meet days
  (`race_dates.py`), in the order they were run, never past today. A page copied
  without its Meets list has them spread across the season's meet weeks instead.
  Either way the race's note starts with "Date estimated" (`race_dates.PREFIX`),
  which is how the rest of the code knows; keep that wording.
- **Real dates from weekly pastes.** `season_pages` keeps the Meets list of each
  team's last paste. If the next paste lists exactly one new meet day, the races
  new on that page were run then and get that date and meet name. With two or
  more new meet days, or more than two new races for one athlete in one event,
  they're estimated.
- **Pasting again** adds only what's new. Dates a coach has corrected, or that
  came from another import, are kept. A time Athletic.net changed is corrected in
  place, and one it removed from an athlete's event is removed here too (the
  preview says how many). A race already entered another way isn't added twice.
- Boys or girls is worked out from the names already on the roster.
- Names are matched to the roster of the chosen sex: same words, then
  ignoring spaces and hyphens, then same first and last word (middle
  nicknames, Jr/III), then common nicknames. Close spellings (a letter
  off, first initial and last name) are offered as likely matches for the
  coach to confirm, and a name on the roster under the other sex still
  matches. Unmatched names are added to
  the roster by default (grad year from grade); the coach picks for
  ambiguous ones.
- Athletes whose class has already graduated (grad year from grade, at or
  before the current school year) are skipped by default when they aren't
  on the roster, so pasting an old season doesn't bring back graduated
  seniors. The coach can still add one; they're added as inactive.
- The season comes from the page title ("2026 Outdoor Event Progress" is
  spring 2026) until the coach picks one. A season page uploaded to the
  spreadsheet import (.txt/.csv) is sent to this screen automatically.
- Skipped: field events, relay teams (relay splits are kept), Unified,
  Ambulatory, Wheelchair and other adaptive divisions. Times ending in "h" are hand
  times.

## One Meet's Results

Import > **One Meet's Results** (`/import?from=meet`, `meet_results.py`) takes one meet's
results page, copied whole from Athletic.net or a timing site, plus the meet it
belongs to. It works without a paid plan, and every race gets the meet's real date.

- Lines are matched to the roster by name; everyone else on the page is ignored.
  Each race found is listed before saving and can be unticked.
- A race already saved with an estimated date gets this meet's date. A race
  already saved with a real date isn't added again.
- New athletes aren't added here, because the page is full of other schools' names.

## Race results from a spreadsheet

Import > **A Spreadsheet** > Race Results takes a file or pasted cells: Name, Boys/Girls,
Grad Year, Date, Meet, Event, Time. Athletes not on the roster are added, so it's the
only sheet a new team needs. A race saved with an estimated date gets the sheet's date.
Rows that look like a typo are listed with the reason and not imported.

## Estimated dates

Estimated dates show "est." wherever a race's date is shown (athlete page, PRs, progress
charts, coach panel, athlete report). The Import page counts them and links to
**Fix Dates** (`/import/dates`, `fix_dates.py`): choose a meet, tick the races run
there, save. The athlete's other estimated races then move, if needed, to stay in the
order they were run. Editing a race's date by hand also makes it real.

How much an estimated date matters, tried on 24 team-seasons of real pages with
made-up attendance (the true dates aren't known): races land about 7 days from the true
date on average, against 11 with the old even spread, and predictions move 0.04-0.16%,
where a typical miss is about 2%. So ranges aren't widened for it. Dates matter more for
new PRs, "hasn't raced lately", how workouts line up with races, and Track Record, which
leaves estimated races out of predictions saved before race day.

## Importing one athlete's races

Athlete page > Import races takes one athlete's history pasted (or a
.txt/.csv file): their Athletic.net or MileSplit page copied by hand, a
results sheet or plain notes (server/coach_api/athlete_import.py).

- Season headings ("2025 Outdoor", "2024-25 Indoor Season", "2024 Cross
  Country") set the venue and the year of dates written without one.
  Event headings ("400 Meters", "4x400 Relay Split") set the event; a
  line can also name its own ("4/12/2025, 400m, 52.31, League Meet").
- A whole Athletic.net athlete profile works: its season headings are
  "2026  Team Name" (year only), with cross country vs track taken from
  the page ("Cross Country Bio"). The Rankings, Training Log and Season
  Records blocks are skipped (they repeat races), as are undated lines
  with words on them (videos, links). PB/SB/PR and "*" after a mark are
  dropped, here and in the team season paste.
- Dates: 2025-04-12, 4/12/2025, 4/12, Apr 12, Apr 12 2025, 12 Apr. A race
  with no date gets one spread through its season (marked estimated).
- Preview first; the coach can untick races. Nothing is added twice: a
  race with the same event and time on the same date is already logged.
  A race that a team season paste saved with an estimated date gets the
  real date instead (and a later re-paste of the team page counts it as
  already entered).
- Skipped: field events, relay team times, converted marks ("c"),
  DNF/DNS/DQ.

## Results feed

`feeds.py` defines the adapter interface and the upsert: marks from a
feed are keyed by `(source="feed:<provider>", source_ref=<result id>)` and
matched to athletes through `Athlete.external_ids`. Coach-entered marks
are never changed by a feed. No provider is connected.

## Team home page

The landing page after login (`/`, `GET /team/home`, logic in
`server/coach_api/team_home.py`). For the team's current season (or its
latest season with races, when the current one has none yet):

* **This Week**, first on the page (`this_week`, `components/ThisWeek.tsx`): New PRs from the last 7 days, Newly
  Declining (this week's races turned the trend to Declining; anyone already declining is only under Trends) and Not
  Raced Lately (raced this season, but not in the last 21 days). In a week with no races it shows the team's last week of
  racing. After 21 days without a race it is one line, and the New PRs list for the last 30 days shows further down
  instead. Races with estimated dates can't be placed in a week, so they're left out and counted.
* **Improving, Flat, Declining** is which way an athlete is heading lately in their main event (the event they raced most
  this season; XC courses count as their own events): the best of their last 3 races against their best before those,
  this season. At least 0.5% faster is Improving, at least 0.5% slower is Declining, in between is Flat. Someone
  slower whose latest race is the fastest of the 3 is coming back, so they are Flat too, marked Trending Back Up (`coming_back`). It starts at 2 races (the second against
  the first), because many athletes race an event only two or three times before the end of a season. One bad day can make
  someone with 2 races Declining, but nobody with 3 or more, so a trend from 2 races is marked Early (`early`) everywhere it shows. Until anyone has a trend, one line ("Trends start after two
  races") stands in for the zeros. One rule (`trends.py`), checked on real seasons in
  `reports/trend_rules_v1.md`. It describes recent races; it isn't a forecast, so don't word it as one.
* **Ahead or Behind** is where the season best stands against the best before the season (or the first race, with nothing
  earlier). It is shown beside the trend and never decides it: an athlete can be behind last year and improving.
* **Trend colors**: green improving, yellow flat, red declining, always on or beside the word, never the theme color.
  The Progress chart uses the same rule for each event and season, as a colored word under the season's name. Its line
  between races is always grey, since it can drop inside an improving season, and green in the plot is only the PR.
* **Team graph** (`components/TeamGraph.tsx`, "Against Pre-Season Best"), under the trend and PR lists, and narrowed to the picked event group like them: every athlete in those three lists as one mark, placed by
  how far ahead of or behind their pre-season best they are, faster to the right, and colored by their trend. Clicking or tapping a mark (or the arrow keys) names the athlete. Names show beside
  the marks on a computer; Hide Names turns them off for showing the page to the team, and the browser remembers it. With
  more than 60 athletes only the eight furthest each way are named. Marks past 12% sit at the edge.
* On phones the three lists share one place with tabs, and each qualifying mark is one line until it's tapped.
* **Links open on the reason**: every name in a list about one event (This Week, Trends, Closest to a PR, Qualifying
  Marks, the team graph) opens the athlete's Progress tab on that event (`progressLink` in `web/lib/format.ts`). Use it
  for any new list like that. Links from the roster and meet entries open the athlete's page as usual.
* **Closest to a PR**: events raced in the past year where today's predicted time is clearly under the all-time best.
  **PR Likely** = under by more than the model's usual miss (half the distance from the prediction to the end of its 80%
  range); **PR Possible** = under by more than half of that. Most of a team is predicted about even with their PR, so
  everyone else is left out. The number beside the heading is PR Likely only; See All adds PR Possible.
* **Need More Races** (`need_races`): athletes with fewer than two track races in any one event in the past year, so what
  is predicted for them is less certain, or there is nothing to predict from. The 1500, 1600 and mile count as one event,
  cross country doesn't count, and anyone a coach put only in a group like "Throws" is left out. Most recently raced first. The
  list is hidden when it's empty.
* **New PRs**: races beating the athlete's earlier best, in the last 30 days
  of team racing. One rule decides PRs everywhere (`prs.py`): faster than every
  race in the event on an earlier day, with hand times adjusted to FAT.
  Wind-aided times still count; a time with a tailwind over +2.0 shows in red.
* **Event Groups**: athletes, Improving, Flat, Declining and New PRs for each group, and the area most of its athletes are furthest
  behind in (at least three of them, from "Furthest Behind Other Events" on the athlete page). Picking a group narrows the
  lists to it. An athlete with two groups counts in both.
  Athletes with fewer than two races in their last year of racing are left out of the counts (and of a list narrowed to a
  group), but stay on the roster and in the full lists.
* **Qualifying Marks**: the team's own standards (`team_standards`); met =
  season best at or under the mark, close = predicted (or SB) within 4%.
* **Next Meet**: the soonest meet from today on, with its entry and relay counts. It sits beside the team's name, or in a
  strip under it when there is a banner photo there.

Times on this page are compared and shown on a fully automatic basis, so a hand time never passes for a faster
automatic one.

Lists show three names, with See All for the rest.

Banner photo and logo: the browser resizes them (`web/lib/images.ts`), the
API checks the bytes are PNG, JPEG or WebP (max 2.5 MB) and stores them in
the `team_profiles` table (Vercel has no lasting disk), served only to the
team's own coaches at `/team/images/{banner|logo}?v=<version>`.
In Edit Team Page a coach zooms the banner (100-300%) and drags the photo
to choose what shows; the focal point and zoom are saved in
`team_banner_view` and applied with CSS, so the same spot stays in view
on wide screens and phones, and it can be changed later without
uploading again. Any coach
on the team can edit the page; renaming the team stays head coach only.

## Terms of Use and Privacy Policy

Switched off until an attorney has checked the wording and Britt approves it (`server/coach_api/terms.py`). To switch it
on, add the approved wording as `server/coach_api/legal/terms.md` and `privacy.md` (headings, paragraphs, lists, bold and
links only) and set `terms.VERSION` to the day it takes effect. A test fails while the wording still has [brackets]. Then:

* `/terms` and `/privacy` open for anyone, linked from the front page, Your Account and Team Settings.
* Creating a team, by invite code or a founding team link, needs a ticked box. The server refuses without it.
* Coaches who already have an account are asked once, before any page opens, and again whenever `VERSION` changes. A
  head coach who doesn't agree can still download or delete the team from there.
* Each agreement is a row in `terms_agreements`: coach, role, team, version, time, and a hash of the exact wording. It's in
  the team's download and is deleted with the team. It stays, with the name, when a coach is removed.
* Every team's data is in the models, so Team Settings has no switch. A team that had opted out is included once its head
  coach agrees, and the page they agree on says so.

## How the models learn from every team

Every night (`/models/nightly` in `vercel.json`, 2-3 AM Pacific) the server looks for new or changed races and
workouts from teams that haven't opted out, refits, and saves the result in `model_updates`. Servers pick up new weights
within five minutes. Nobody has to do anything. Code: `server/coach_api/live_models.py` and `racepred/learning.py`.

* **What learns from races**: the high school correction for the 100 to 1600 after an athlete's first race of the season
  (and before it in the 800/1600), the Next Season 800/1600 formulas, and the first-race-of-the-season range.
* **What learns from workouts**: how much workouts move the 100, 200 and 400. They count at a set size from the start,
  and that size is learned once 150 races by 30 athletes in an event came within 6 weeks of a workout that moved the
  prediction. 800/1600 workouts, tempo, intervals and mileage are stored but don't feed a prediction yet.
* **What doesn't learn yet**: the general conversions between events, which the correction sits on top of.
* **Accuracy check**: each piece is fitted without a group of athletes (a whole team at a time once there are three) and
  scored on their races against the shipped weights, and on each season-page school with that school left out. A piece
  that is more than 0.5% worse on either keeps its shipped weights.
* **The season pages** aren't on the server. `racepred/models/params/hs_page_sums.json` holds the totals the fits need,
  by unnamed school, so adding the app's races gives the same fit as having them all.
* **Each race counts once**: a season-page school that joins the app is recognized by its results, and only its seasons
  after the pages (2027 on) are added. Two app teams with the same results count as one.
* **Opting out or deleting an athlete** takes effect at the next run, because each run starts over from what is stored.
* **Deleting a whole team doesn't undo what it taught.** Before its rows go, `learning.keep` adds the team's share of
  each fit to one row of totals for all deleted teams together (`kept_totals`), and every run counts them. They hold no
  race, name or team, only sums, counts of first-race misses, and 16-bit codes for recognizing the school if it joins
  again, so it isn't counted twice. Left out: a team that opted out, and any fit where the deleted teams' races come from
  fewer than 5 athletes. The totals only fit the current formulas: if a fit's inputs change, raise
  `learning.KEPT_VERSION`, and the deleted teams' share of it is lost.
* Indoor races, relay legs and hurdles aren't learned from.

After the season pages change, or the fits' inputs do, rerun the fits with `--weights-out`, then
`python -m racepred.validation.page_sums --db data/hs_athletic.db` (a test checks the two agree), and raise
`learning.VERSION` if the inputs or method changed.

## Front page and demo team

Someone who isn't logged in sees the front page at `/`; a logged-in coach gets
their team page there. The front page is always reachable at `/welcome`.
Its order is deliberate: what a coach would miss across a big roster comes first, then how little it takes to start,
and accuracy is the proof further down. State a set-up or weekly time only once it has been measured.
The public pages don't say how many high school teams the results came from. The headline says "100,000+ race results"
only once `DATA.results` reaches 100,000 (`resultsClaim`). The meet section sits apart from "Predicted. Then raced.", so
two prediction sections never follow each other.
The price (the founding offer) shows whether or not spots are open. "Your team's data" states only what is live, so it
stops mentioning the Team Settings switch once the terms are on. Credit the workout claim to the founder's own 400m
testing, with no number and no other event, until workouts logged in Gressen can be checked against races.
How a new team gets in is under "Founding teams and sign-up".

**`/demo` is the link to share.** Opening it shows the demo with nothing to press (`next.config.ts` sends it to the API's
`/demo/open`). A logged-in coach keeps their own team, with a note on Home. The app's pages are drawn in the browser, so a
tool that reads pages without running them sees only "Loading…" there. Never point a `next/link` at `/demo`: loading it
ahead of time would put the visitor in the demo.

"Try the Demo Team" opens the whole app on Demo High School: 42 made-up
athletes (two of them newcomers without enough races yet) with three seasons of made-up results, plus this spring's workouts for
the sprinters, 400 and 800 runners. Every prediction, range, PR and gap on it is computed by the same code and models as a real team. How it stays
separate (`server/coach_api/demo.py`):

- The demo lives in its own temporary SQLite file, built once per server
  process and opened read-only. It is never written to the real database, so
  it can't reach model training or the pooled export.
- A `coach_demo` cookie picks that file. A valid coach login always wins, and
  logging in clears the cookie.
- Anything that would save is refused with a 403, and the page says to set up
  a team.
- The demo's "today" is fixed at April 22 of the latest outdoor season, so it
  is always mid-season with a meet coming up.

The races are the athlete's made-up ability plus random variation, set so the
demo's Track Record looks like the real one (about a 2% miss). Those demo
figures are not evidence of accuracy; the page says so and links to the real
ones.

The front page's figures live in `web/lib/front-numbers.ts` and come from
`reports/public_numbers.md`. After the models or their data change, rerun:

```
python -m racepred.validation.public_numbers --hs data/hs_athletic.db --nrcd data/results.db --out reports/public_numbers.md
cd server && PYTHONPATH=..:. python -m coach_api.demo > ../web/lib/front-sample.json
```

Then copy the new figures into `front-numbers.ts` by hand. The second command
refreshes the made-up athletes pictured on the front page.

## Look: fonts and colors

* **Name**: Gressen, drawn as shapes in `web/components/Brand.tsx` (`APP_NAME` for text). The top bar shows it left of the
  team's name, and only the G on narrower screens. The tab icon is `web/app/icon.svg`; the phone
  home screen icon is `web/app/apple-icon.png` (180px, square corners because the phone rounds them).
* **Top bar** (`web/components/Shell.tsx`): Home, Roster, Meets, Workouts and Track Record, then a Coaches menu with the pages opened
  less often (Import, Formulas and Team Settings). Under 1100px wide, Track Record is in that menu instead, since the bar is full. A new page goes in that menu unless it is used every week.
* **The look** (`web/app/globals.css`): a flat cool gray page with no boxes, shadows or round corners. Sections start with a
  heavy rule and times are the biggest thing on the page. Every page opens with the coach's color as one solid block beside
  black (`components/PageTop.tsx`, `TeamHero.tsx` on Home). The block's right edge and the selected menu item are cut at the
  angle of the E's in the lettering (`--slant`, 17.7 degrees). Keep the angle to those two places.
* **Less exact when less certain**: a time estimated only from other events leads with its range, and the time itself is
  rounded ("About 6:16"), on the athlete page and in meet entries. On the roster, "~" marks a predicted time with fewer
  than two races in that event in the past year (`less_certain`). In a closed meet event, times that aren't predictions
  say SB (or Best, for one from before this season).
* **What a workout counts for**: both workout forms say, while a coach types, whether it counts toward sprint predictions
  or is saved to history only (`countsToward` in `web/lib/practice.ts`, rules sent by the server as `WORKOUT_RULES`).
* **Words**: Gressen's time is always "Predicted". On Furthest Behind, "To Match" is the time that would put an event level
  with the athlete's other events; it is never called expected or predicted, since it says nothing about the next race.
  Predictions are estimates, never a limit or a decision about who runs. Differences read "1.26 faster" or "slower" (`timeDiff`), never plus or minus.
  Say "Gressen", not "the app", "the model" or "our guess", when it's what predicts, stores or checks something. A coach's
  locked-in time is "Your Prediction", never a "pick". A shared athlete report names Gressen only in "Made with Gressen" at the bottom, since families may not know it.
* **Based on** (`web/lib/basis.ts`, from `basis` in `predictions.py`): under each predicted time, the races behind it in the
  past year and how long ago the last one was. For an event not raced in that time it counts the events it's estimated from.
  Next Season 800/1600 leaves it out, since their inputs already name the seasons used.
* **Gaps on phones** (the last block of `globals.css`): 28px before a section's rule and 18px after it on every page, 6px from a
  heading to the line under it, and nothing past the 12px side margins. The last row of a list adds no space of its own.
* **Capitals**: headings that name something, labels and buttons are in Title Case ("Event Groups"). Front page
  headlines read as sentences, so they're written like one ("Find where an athlete can improve").
* **Heading sizes** (`--h-area`, `--h-part`, `--h-label` in `globals.css`): three under the page title, the same on every
  page. An area is a plain `h2`, a part of an area gets `className="part"`, and a label over a table or chart is an `h3`.
  Letters in headings are set slightly open (`--h-letters`), never tighter than normal. Big numbers stay a little tight.
* **Fonts** (`web/app/layout.tsx`): Mona Sans for everything, wider for headings, names and big numbers, because the
  Gressen lettering is drawn from it. Don't use tabular-nums with it: that swaps in slashed zeros. Athlete reports keep Geist.
* **Color**: each coach picks theirs in Theme and it is saved to their account. Until then every visit gets a random
  preset (`web/lib/theme.ts`), which holds from page to page until the tab closes and never repeats twice in a row.
  Some presets can be picked but are left out of the random ones: Lime and Amber, because they were hard to
  read as links on white, and Indigo and Violet, because so many AI sites use them.
  Choosing only Light or Dark doesn't fix the color, and Reset goes back to random.
* Athlete reports never use the random color: they show the viewer's own picked color, or the app's own navy (`DEFAULT_ACCENT`).
* In dark mode very dark colors such as navy are lightened just enough to stay visible.
