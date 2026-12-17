# Data sources

| Source | In the database | Licence | Commercial use |
|---|---|---|---|
| National Running Club Database (NRCD) v2.1.0 | Yes, via `racepred.ingest.nrcd` | CC BY 4.0 per the datasheet | **Unconfirmed.** The README says "provided for research and analysis purposes only". Use for model research and validation only until the authors confirm. |
| Athletic.net | **No** | Terms forbid scraping and commercial use | Only under a bulk data licence |
| Team-uploaded results (Hy-Tek / CSV) | Not yet | Coach's own data, with consent | Yes, with consent |

## NRCD

* Download: https://zenodo.org/records/17917357
* Cite: Karr et al., *NRCD: An Open Database of Collegiate Running with
  Unified Performance Standardization*, arXiv:2608.14776.
* Contact for the licence question: the "General Inquiries" address in the
  dataset README.
* Coverage: US collegiate club runners, 2003 to July 2026, about 144k
  results. Not high school, and the sprint sample is small (about 4,500
  400m results from about 2,400 athletes).
* Timing method (FAT vs hand) is not recorded. Wind is recorded for a few
  hundred sprint results.
* Relay splits are rare (88 legs in total). Leg 4 is derived as team time
  minus legs 1-3.

## Athletic.net team season pages (copied by hand)

Other high school teams' outdoor "Event Progress" pages, copied by the coach
(no scraping), used only to train and test the models. Commercial use is
**unconfirmed** (Athletic.net licence request pending), so every row is
tagged `athletic.net_manual` and can be removed with
`racepred.db.delete_source`. None of it goes into the coach app.

* Raw pages live only in the project's private files
  (`data/athletic-seasons/raw/`), one `.txt` per team and sex, named like
  `Boys Lake Stevens Event Progress.txt`. A file can hold several seasons,
  each starting with its `2025 Event Progress` line (or use a first-line
  label `Team: <name> | Season: <year> | Boys`). Marks ending in `c`
  (converted) and `h` (hand) are used as history but not scored. Never
  commit the raw files.
* Names are replaced by a keyed hash of team + name; the key (`salt.txt`)
  sits beside the raw files, outside the repo. The same kid links across
  seasons; renaming a team between files splits its kids.
* Dates are estimated from race order inside each event.
* Load into its own database, then test:

```
python -m racepred.ingest.athletic_season --raw <project files>/data/athletic-seasons/raw --db data/hs_athletic.db
python -m racepred.validation.hs_seasons --db data/hs_athletic.db --out reports/hs_seasons_v1.md
```

**Cross country.** Easiest: the team's cross country "Season Bests" page, which lists boys and girls together with each runner's best per distance, its date and meet; name it like `Sehome XC.txt`. Also accepted: Copy the team's cross country "Results Grid" page for each season
(one file per team and sex, several seasons per file is fine) and name it like
`Boys Lewis and Clark XC.txt`, using the same team name as the track file so runners
link. Each mark carries a distance code from the page's "Race Distances" line, and
the columns follow the "Meet List", so cross country races keep their real meet and
date (`racepred/ingest/athletic_xc.py`). "20XX" on the page is the fall of that year.
The model check (`racepred.validation.hs_seasons`) uses the best 5K/6K/8K of the most
recent fall, and its change from the fall before, as 800/1600 inputs.
