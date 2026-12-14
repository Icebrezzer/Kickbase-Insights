import assert from "node:assert/strict"
import { test } from "node:test"
import { currentListings, purpose } from "../src/lib/purchases.ts"

test("all active listings survive, including manager listings without expiry beyond row 50", () => {
  const rows = Array.from({ length: 75 }, (_, id) => ({ id, expiresAt: null }))
  const now = Date.now()
  assert.deepEqual(currentListings([...rows, { expiresAt: new Date(now).toISOString() }], now), rows)
})

test("lineup takes precedence over profit and unknown margin is no investment", () => {
  const option = { starter: true, replaces: ["Beispiel"], formation: "4-3-3", margin: 100 }
  assert.match(purpose(option), /Startelf · für Beispiel/)
  assert.match(purpose({ ...option, replaces: [] }), /freien Platz/)
  assert.match(purpose({ ...option, starter: false }), /Wertanlage/)
  assert.doesNotMatch(purpose({ ...option, starter: false, margin: null }), /Wertanlage/)
})
