"""The public front page's numbers are the ones in the report they come from."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_front_page_matches_the_report():
    page = (ROOT / "web/lib/front-numbers.ts").read_text()
    report = (ROOT / "reports/public_numbers.md").read_text()
    data = {k: float(v) for k, v in re.findall(r"^  (\w+): ([\d.]+),$", page, re.M)}

    def row(name):
        line = next(x for x in report.splitlines() if x.startswith(f"| {name} |"))
        return [c.strip().replace(",", "").rstrip("%") for c in line.split("|")[2:-1]]

    assert [data["results"], data["athletes"]] == [float(x) for x in row("Both")[:2]]
    assert [data["highSchoolResults"], data["highSchoolTeams"]] == [float(row("High school")[i]) for i in (0, 2)]
    assert data["collegeResults"] == float(row("College club (NRCD)")[0])
    checked, _, miss, in_range = map(float, row("All"))
    assert [data["checked"], data["avgMissPct"], data["inRangePct"]] == [checked, miss, in_range]

    versus = re.findall(r'event: "(\w+)", races: (\d+), app: ([\d.]+), best: ([\d.]+)', page)
    table = report.split("## Against repeating the season best")[1].replace(",", "")
    assert len(versus) == 5
    for event, races, app, best in versus:
        assert f"| {event} | {races} | {app} | {best} |" in table
