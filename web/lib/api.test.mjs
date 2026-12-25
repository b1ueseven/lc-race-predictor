// Run: npm test (Node 22.18 or later reads the TypeScript file directly).
import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import { api, ApiError, canRetry, ConnectionError } from "./api.ts";

let calls, waits;
/** Answers each request with the next item: a Response, or an Error for a dropped connection. The last one repeats. */
function serve(...answers) {
  mock.method(globalThis, "fetch", async () => {
    const a = answers[Math.min(calls++, answers.length - 1)];
    if (a instanceof Error) throw a;
    return a.clone();
  });
}
const json = (status, body, headers) => new Response(JSON.stringify(body), { status, headers });
const page = (status, headers) => new Response("<!DOCTYPE html><title>Vercel Security Checkpoint</title>", { status, headers });
const failure = (promise) => promise.then(() => assert.fail("should have failed"), (e) => e);

beforeEach(() => {
  mock.restoreAll();
  calls = 0; waits = [];
  mock.method(globalThis, "setTimeout", (fn, ms) => { waits.push(ms); queueMicrotask(fn); });
});

test("a page turned away for a moment loads without the coach noticing", async () => {
  serve(json(429, { error: { code: "429" } }), json(200, { name: "Twilight Invite" }));
  assert.deepEqual(await api("/meets/1"), { name: "Twilight Invite" });
  assert.equal(calls, 2);
  assert.ok(waits[0] >= 1000 && waits[0] <= 1500);
});

test("gives up after three tries, in plain words with no code", async () => {
  for (const answer of [json(429, {}), new Response(null, { status: 429 }), page(429), page(502), new TypeError("Failed to fetch")]) {
    calls = 0;
    serve(answer);
    const e = await failure(api("/meets/1"));
    assert.equal(calls, 3);
    assert.ok(canRetry(e.message), e.message);
    assert.doesNotMatch(e.message, /\d|JSON|token|fetch|failed/i);
  }
});

test("a save is sent once", async () => {
  for (const answer of [json(429, {}), page(503), new TypeError("Failed to fetch")]) {
    calls = 0;
    serve(answer);
    await failure(api("/meets", { method: "POST", json: {} }));
    assert.equal(calls, 1);
  }
});

test("Gressen's own errors keep their words and aren't repeated", async () => {
  const words = "Too many wrong passwords. Try again in 14 minutes.";
  serve(json(429, { detail: words }));
  const e = await failure(api("/athletes/1"));
  assert.ok(e instanceof ApiError && e.status === 429 && e.message === words);
  assert.equal(canRetry(e.message), false);
  assert.equal(calls, 1);
});

test("doesn't hammer when told to wait, or when only opening the page can help", async () => {
  serve(json(429, {}, { "retry-after": "60" }));
  await failure(api("/meets/1"));
  assert.equal(calls, 1);
  calls = 0;
  serve(page(403, { "x-vercel-mitigated": "challenge" }));
  assert.match((await failure(api("/meets/1"))).message, /Reload the page/);
  assert.equal(calls, 1);
});

test("no connection is told apart from an answer", async () => {
  serve(new TypeError("Failed to fetch"));
  assert.ok(await failure(api("/practices", { method: "POST", json: {} })) instanceof ConnectionError);
});
