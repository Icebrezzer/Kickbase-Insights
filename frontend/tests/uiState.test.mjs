import assert from "node:assert/strict"
import { test } from "node:test"
import { STATE_LABEL, staleNotice } from "../src/lib/uiState.ts"

const area = (key, label, status, age, safety = false) => ({ key, label, status, safety, age_minutes: age })

test("every state has a word", () => {
  assert.deepEqual(Object.keys(STATE_LABEL), ["loading", "empty", "error", "stale", "paused", "unknown", "demo"])
  assert.ok(Object.values(STATE_LABEL).every((label) => label.length > 0))
})

test("fresh data, or only areas that do not concern the page header: no notice", () => {
  assert.equal(staleNotice(undefined), null)
  assert.equal(staleNotice([area("deadline", "Deadline", "fresh", 10, true), area("forecasts", "Prognosen", "stale", 3000)]), null)
})

test("outdated league data: names, age and what it means for the trader", () => {
  const text = staleNotice([area("squad", "Kader", "stale", 800), area("deadline", "Deadline", "stale", 800, true), area("budget", "Kontostand", "missing", null)])
  assert.equal(text, "Kader, Deadline: letzter vollständiger Stand vor 13 Std. Der Trader bietet bis dahin nicht auf Gewinn.")
  assert.equal(staleNotice([area("market", "Transfermarkt", "missing", null)]), "Transfermarkt: noch nie synchronisiert.")
})
