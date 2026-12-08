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
