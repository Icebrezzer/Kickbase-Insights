import assert from "node:assert/strict"
import { test } from "node:test"
import { changes, conflicts, verdict } from "../src/lib/strategyImpact.ts"

const balanced = { minRoi: 1.5, reserve: 1_000_000, profitShare: 50, creditMode: 1, creditUtilization: 100, stopLoss: 3_000_000, dailyBids: 8, shadow: true }

test("changes with unit and direction of risk", () => {
  const list = changes(balanced, { ...balanced, minRoi: 1, reserve: 0, creditMode: 2, shadow: false }, ["minRoi", "reserve", "creditMode", "shadow", "dailyBids"])
  assert.deepEqual(list.map((c) => [c.key, c.before, c.after, c.risk]), [
    ["minRoi", "1,5 %", "1 %", "mehr Risiko"],
    ["reserve", "1.000.000 €", "0 €", "mehr Risiko"],
    ["creditMode", "Kredit nur für Startelf und Ersatz", "Kredit auch für Gewinnhandel", "mehr Risiko"],
    ["shadow", "an", "aus", "neutral"],
  ])
  assert.equal(verdict(list), "insgesamt riskanter (3 von 4 Werten)")
  assert.equal(verdict(changes(balanced, { ...balanced, reserve: 2_000_000 }, ["reserve"])), "insgesamt vorsichtiger (1 von 1 Werten)")
  assert.equal(verdict([]), "kein Einfluss auf das Risiko")
})

test("conflicts are named before applying", () => {
  assert.deepEqual(conflicts(balanced, { profit: true, live: false }), [])
  assert.match(conflicts(balanced, { profit: false, live: false })[0], /Gewinnhandel ist ausgeschaltet/)
  assert.match(conflicts({ ...balanced, creditUtilization: 0 }, { profit: true, live: false })[0], /Kreditauslastung 0 %/)
  const risky = conflicts({ ...balanced, creditMode: 2, stopLoss: 0, reserve: 0 }, { profit: true, live: true })
  assert.equal(risky.length, 2)
  assert.match(conflicts({ ...balanced, dailyBids: 0 }, { profit: true, live: false })[0], /0 Gebote/)
})
