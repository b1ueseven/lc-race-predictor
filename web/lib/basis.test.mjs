import assert from "node:assert/strict";
import { test } from "node:test";
import { basisText } from "./basis.ts";

const b = (races, days, own_event = true, estimated = false) => ({ races, days, own_event, estimated });

test("says how many races and how long ago the last one was", () => {
  assert.equal(basisText(b(5, 12)), "Based on 5 races, the last one 12 days ago");
  assert.equal(basisText(b(2, 1)), "Based on 2 races, the last one yesterday");
  assert.equal(basisText(b(3, 213)), "Based on 3 races, the last one about 7 months ago");
  assert.equal(basisText(b(3, 9, true, true)), "Based on 3 races, the last one 9 days ago (estimated date)");
});

test("says when a prediction is thin", () => {
  assert.equal(basisText(b(1, 4)), "Based on 1 race, 4 days ago. Less certain until there's another");
  assert.equal(basisText(b(1, 4, false)), "Based on 1 race in another event, 4 days ago");
  assert.equal(basisText(b(8, 0, false)), "Based on 8 races in other events, the last one today");
});
