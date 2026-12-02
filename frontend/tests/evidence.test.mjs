import assert from "node:assert/strict"
import { test } from "node:test"
import { evidenceText } from "../src/lib/evidence.ts"

test("W15.07: evidence classes in a fixed order, empty classes left out, unknown keys ignored", () => {
  assert.equal(evidenceText({ inferred: 2, confirmed_transfer: 5, unknown: 0, other: 9 }), "5 bestätigter Transfer · 2 abgeleitet (nicht bestätigt)")
  assert.equal(evidenceText(undefined), "")
})
