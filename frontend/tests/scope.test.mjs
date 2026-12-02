import assert from "node:assert/strict"
import { test } from "node:test"
import { inScope, scoped, scopeKey } from "../src/lib/scope.ts"

test("W15.02: two leagues at the same config version never share a checked draft", () => {
  const a = scopeKey("u1", "league-a")
  const b = scopeKey("u1", "league-b")
  const checkedInA = scoped(a, { text: "{}", result: { base_version: 3, valid: true, errors: [], changes: [{ path: "x" }] } })
  assert.equal(inScope(checkedInA, a)?.result.base_version, 3)
  // Same version number in league B: the draft of A must not be offered for activation there
  assert.equal(inScope(checkedInA, b), null)
})

test("W15.02: a result arriving after the switch is dropped, and the same league of another user is another scope", () => {
  const before = scopeKey("u1", "league-a")
  const lateResult = scoped(before, { actions_after: [] })
  assert.equal(inScope(lateResult, scopeKey("u1", "league-b")), null)
  assert.equal(inScope(lateResult, scopeKey("u2", "league-a")), null)
  assert.equal(inScope(null, before), null)
  assert.notEqual(scopeKey("u1", null), scopeKey("u1", "league-a"))
})
