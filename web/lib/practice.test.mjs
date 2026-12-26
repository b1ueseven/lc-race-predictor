// Run: npm test (Node 22.18 or later reads the TypeScript file directly).
import assert from "node:assert/strict";
import { test } from "node:test";
import { countsToward, guessType, readPaste, readPlan, readTime, showTime } from "./practice.ts";

test("reads a workout as one distance per rep", () => {
  const cases = {
    "3x300": [300, 300, 300], "3 x 300m @ 90%": [300, 300, 300], "300 200 150": [300, 200, 150], "300-200-150": [300, 200, 150],
    "2x300 + 2x150": [300, 300, 150, 150], "2x(300, 200)": [300, 200, 300, 200], "2x2x200": [200, 200, 200, 200],
    "3x30 fly": [30, 30, 30], "3x1k": [1000, 1000, 1000], "2x mile": [1609, 1609], "2x1 mile": [1609, 1609], "2x300 w/ 90 sec rest": [300, 300],
    "2x300, 8 min rest": [300, 300], "20 min tempo": [], "Hills": [], "3x300 @ 45": [300, 300, 300], "3x300 95%": [300, 300, 300], "": [],
  };
  for (const [text, want] of Object.entries(cases)) assert.deepEqual(readPlan(text), want, text);
});

test("reads times typed without punctuation", () => {
  const cases = [["382", 300, 38.2], ["3824", 300, 38.24], ["38", 300, 38], ["1054", 300, 65.4], ["38.2", 300, 38.2], ["312", 30, 3.12],
    ["31", 30, 3.1], ["235", 800, 155], ["2054", 800, 125.4], ["2:05.4", 800, 125.4], ["112", 400, 72], ["650", 400, 65], ["1.12", 400, 72],
    ["1.12.4", 400, 72.4], ["10524", 400, 65.24], ["1450", 600, 105], ["445", 1600, 285], ["1112", 3200, 672], ["132", 100, 13.2],
    ["205", 150, 20.5], ["abc", 300, null], ["99999", 300, null], ["", 300, null], ["0", 300, null]];
  for (const [text, d, want] of cases) assert.equal(readTime(text, d), want, `${text} for ${d}`);
});

test("shows a time the way it was typed", () => {
  for (const s of ["38.2", "38.24", "1:05.4", "2:35", "2:05"]) assert.equal(showTime(readTime(s, s[1] === ":" ? 800 : 300)), s);
  assert.equal(showTime(59.999), "1:00");
});

test("suggests a type", () => {
  assert.equal(guessType("3x300", [300], false), "Special endurance");
  assert.equal(guessType("3x300", [300], true), "Goal-pace reps (300/400/600)");
  assert.equal(guessType("3x30 fly", [30], false), "Flying 30 test");
  assert.equal(guessType("20 min tempo", [], true), "Tempo");
});

test("matches pasted names", () => {
  const team = [["Jane", "Smith"], ["John", "Smith"], ["Ana María", "O'Neil"], ["Daniel", "Lee"], ["Bo", "Lee-Park"]]
    .map(([first_name, last_name], i) => ({ id: i + 1, first_name, last_name }));
  const ids = (text, picked = []) => readPaste(text, team, picked).lines.map((l) => l.ids);
  assert.deepEqual(ids("Jane Smith 38.2 38.9\nSmith, John\t39.1\nJ. Smith 40\n1) O'Neil: 382"), [[1], [2], [1, 2], [3]]);
  assert.deepEqual(ids("Smith 38.2", [2]), [[2]]);
  assert.deepEqual(ids("Dan 38.2\nLee-Park 39\nBo L 39\nNobody 41"), [[4], [5], [5], []]);
  const r = readPaste("Tuesday sprint group\n3x300\nJane Smith 38.2, 38.9 DNF", team, []);
  assert.equal(r.plan, "3x300");
  assert.deepEqual(r.lines.map((l) => [l.ids, l.times]), [[[1], ["38.2", "38.9"]]]);
});

test("says which workouts can move a prediction", () => {
  const rules = { rep_types: ["special endurance", "speed endurance", "acceleration / speed", "300 time trial"], distances: [120, 150, 200, 300], no_trust_effort: 75, days: 42 };
  const say = (plan, { type, endurance = false, effort = null, date = "2026-04-20" } = {}) => {
    const distances = readPlan(plan);
    return countsToward(rules, { type: type ?? guessType(plan, distances, endurance), distances, flying: /fly/.test(plan), effort, date }, "2026-04-22");
  };
  const yes = "Counts toward sprint predictions.", no = "Saved to history only. It won't change a prediction.";
  for (const plan of ["3x300", "4x150", "3x30 fly", "300 200 150"]) assert.equal(say(plan), yes, plan);
  for (const plan of ["5x1000", "20 min tempo", "6x60", "2x150 fly"]) assert.equal(say(plan), no, plan);
  assert.equal(say("3x300", { endurance: true }), no); // goal-pace reps for distance runners
  assert.equal(say("3x300", { effort: 90 }), yes);
  assert.match(say("3x300", { effort: 75 }), /^Saved to history only\. Reps at 75% effort/);
  assert.equal(say("2x300 + 2x100"), "The 300s count toward sprint predictions. The rest is saved to history only.");
  assert.match(say("3x300", { date: "2026-02-01" }), /more than 6 weeks old/);
});
