import assert from "node:assert/strict";
import { test } from "node:test";
import { tooClose } from "./close.ts";

const p = (predicted, range_low, range_high) => ({ predicted, range_low, range_high });

test("calls a small gap too close, next to how wide the ranges are", () => {
  const a = p(11.17, 10.88, 11.51), b = p(11.37, 11.08, 11.71), c = p(11.49, 11.2, 11.83);
  assert.equal(tooClose(b, c), true);
  assert.equal(tooClose(c, b), true);
  assert.equal(tooClose(a, b), false);
  assert.equal(tooClose(p(11.17, 10.4, 12), p(11.37, 10.6, 12.2)), true); // the same gap with less certain times
});

test("never compares someone without a prediction", () => {
  assert.equal(tooClose(p(null, null, null), p(11.2, 10.9, 11.5)), false);
});
