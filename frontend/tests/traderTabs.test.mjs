import assert from "node:assert/strict"
import { test } from "node:test"
import { TRADER_TABS, nextRoundText, searchFor, tabFrom } from "../src/lib/traderTabs.ts"

test("five parts, overview first", () => {
  assert.deepEqual(TRADER_TABS.map((tab) => tab.label), ["Übersicht", "Handel", "Strategie", "Lernen", "Experten"])
})

test("the part is read from and written to the URL, other parameters stay", () => {
  assert.equal(tabFrom(""), "overview")
  assert.equal(tabFrom("?bereich=lernen"), "learning")
  assert.equal(tabFrom("?bereich=unbekannt"), "overview")
  assert.equal(searchFor("strategy", "?league=7"), "?league=7&bereich=strategie")
  assert.equal(searchFor("overview", "?bereich=handel&league=7"), "?league=7")
  assert.equal(searchFor("overview", ""), "")
})

test("next round in words; unknown is not now", () => {
  const now = Date.parse("2026-12-02T12:00:00Z")
  assert.equal(nextRoundText("2026-12-02T12:04:00Z", now), "in 4 Min.")
  assert.equal(nextRoundText("2026-12-02T11:59:00Z", now), "fällig")
  assert.equal(nextRoundText(null, now), "unbekannt")
  assert.equal(nextRoundText("kaputt", now), "unbekannt")
})
