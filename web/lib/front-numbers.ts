/**
 * The data and accuracy numbers on the public front page. Copied from reports/public_numbers.md, which
 * `python -m racepred.validation.public_numbers` writes from the actual data: rerun it and update these
 * together whenever the models or their data change (tests/test_public_numbers.py checks they match).
 */
export const DATA = {
  results: 93937,
  athletes: 10080,
  highSchoolResults: 39562,
  highSchoolTeams: 10,
  collegeResults: 54375,
  checked: 29462,
  avgMissPct: 2.1,
  inRangePct: 82,
};

/** High school races where the athlete had already raced the event that season. Average miss in seconds. */
export const VERSUS = [
  { event: "100m", races: 7212, app: 0.25, best: 0.26 },
  { event: "200m", races: 4669, app: 0.49, best: 0.52 },
  { event: "400m", races: 2263, app: 1.03, best: 1.08 },
  { event: "800m", races: 3734, app: 3.34, best: 3.61 },
  { event: "1600m", races: 5752, app: 6.08, best: 6.83 },
];
