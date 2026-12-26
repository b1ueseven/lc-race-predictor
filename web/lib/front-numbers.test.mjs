import assert from "node:assert/strict";
import test from "node:test";
import { DATA, resultsClaim } from "./front-numbers.ts";

test("the 100,000+ headline waits for 100,000 results", () => {
  assert.equal(resultsClaim(93937), "about 94,000");
  assert.equal(resultsClaim(99999), "about 100,000");
  assert.equal(resultsClaim(100000), "100,000+");
  assert.ok(DATA.results >= 100000 || !resultsClaim(DATA.results).includes("+"));
});
