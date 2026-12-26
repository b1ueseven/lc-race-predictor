/**
 * The data and accuracy numbers on the public front page. Copied from reports/public_numbers.md, which
 * `python -m racepred.validation.public_numbers` writes from the actual data: rerun it and update these
 * together whenever the models or their data change (tests/test_public_numbers.py checks they match).
 */
export const DATA = {
  results: 93937,
  athletes: 10080,
  highSchoolResults: 39562,
  collegeResults: 54375,
  checked: 29462,
  avgMissPct: 2.1,
  inRangePct: 80,
};

/** "100,000+" once there really are that many (Britt's wording), and "about 94,000" until then. */
export const resultsClaim = (results: number) =>
  results >= 100_000 ? "100,000+" : `about ${(Math.round(results / 1000) * 1000).toLocaleString("en-US")}`;

/** High school races where the athlete had already raced the event that season. Average miss in seconds. */
export const VERSUS = [
  { event: "100m", races: 7212, app: 0.24, best: 0.26 },
  { event: "200m", races: 4669, app: 0.48, best: 0.52 },
  { event: "400m", races: 2263, app: 1.01, best: 1.08 },
  { event: "800m", races: 3734, app: 3.34, best: 3.61 },
  { event: "1600m", races: 5752, app: 6.08, best: 6.83 },
];

/**
 * The same kind of check split by athlete, on the Track Record page. From reports/accuracy_by_group_v1.md, which
 * `python -m racepred.validation.by_group` writes: every team is scored by a version of Gressen that never saw it.
 * `source` is the row's name in that report (tests/test_by_group.py checks they match).
 */
export const BY_ATHLETE = [
  { title: "Grade", rows: [
    { label: "Freshmen", source: "9", races: 8150, missPct: 2.2, inRangePct: 81 },
    { label: "Sophomores", source: "10", races: 8206, missPct: 2.1, inRangePct: 79 },
    { label: "Juniors", source: "11", races: 7314, missPct: 2.0, inRangePct: 81 },
    { label: "Seniors", source: "12", races: 5792, missPct: 2.1, inRangePct: 79 },
  ] },
  { title: "Boys and Girls", rows: [
    { label: "Boys", source: "Boys", races: 17936, missPct: 2.1, inRangePct: 80 },
    { label: "Girls", source: "Girls", races: 11526, missPct: 2.1, inRangePct: 79 },
  ] },
  { title: "Speed", rows: [
    { label: "Fastest Tenth", source: "Fastest tenth", races: 4439, missPct: 1.7, inRangePct: 79 },
    { label: "Rest of the Fastest Third", source: "Rest of the fastest third", races: 7445, missPct: 1.9, inRangePct: 80 },
    { label: "Middle Third", source: "Middle third", races: 9002, missPct: 2.1, inRangePct: 80 },
    { label: "Slowest Third", source: "Slowest third", races: 8576, missPct: 2.6, inRangePct: 80 },
  ] },
  { title: "Past Year's Races in the Event", rows: [
    { label: "None", source: "Never, or over a year ago", races: 3107, missPct: 3.5, inRangePct: 79 },
    { label: "1", source: "1 race in the past year", races: 5199, missPct: 2.4, inRangePct: 80 },
    { label: "2", source: "2 races", races: 4832, missPct: 1.9, inRangePct: 80 },
    { label: "3 to 5", source: "3 to 5 races", races: 11592, missPct: 1.8, inRangePct: 80 },
    { label: "6 or More", source: "6 or more races", races: 4732, missPct: 1.8, inRangePct: 79 },
  ] },
];
