import assert from "node:assert/strict";
import { test } from "node:test";
import { inline, legalBlocks } from "./legal.ts";

test("reads headings, paragraphs and lists", () => {
  assert.deepEqual(legalBlocks("# Terms\n\nOne line\nand more.\n\n- a\n- b\n  goes on\n\n1. x\n\n2. y\n"), [
    { kind: "h1", text: "Terms" }, { kind: "p", text: "One line and more." },
    { kind: "ul", items: ["a", "b goes on"] }, { kind: "ol", items: ["x", "y"] },
  ]);
});

test("reads bold and links, and leaves unsafe links as text", () => {
  assert.deepEqual(inline("**We** ask [here](/privacy)."), [
    { text: "We", bold: true }, { text: " ask " }, { text: "here", href: "/privacy" }, { text: "." }]);
  assert.deepEqual(inline("[x](javascript:alert(1))"), [{ text: "[x](javascript:alert(1))" }]);
});
