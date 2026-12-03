import assert from "node:assert/strict"
import { test } from "node:test"
import { activeWhatIf, blockedText, comboText, perDayText } from "../src/lib/whatIf.ts"

test("combinations read as buys and sales, unknown names stay unknown", () => {
  assert.equal(comboText({ buys: ["a"], sells: [] }, { a: "Roth" }), "Kauf Roth")
  assert.equal(comboText({ buys: ["a", "b"], sells: ["c"] }, { a: "Roth", c: "Pohl" }), "Kauf Roth + Unbekannt · Verkauf Pohl")
})

test("blocked reasons in words, new codes shown as they are", () => {
  assert.equal(blockedText(["SQUAD_FULL", "BUDGET_UNKNOWN"]), "Kader voll, Kontostand unbekannt")
  assert.equal(blockedText(["NEW_CODE"]), "NEW_CODE")
})

test("return per euro and day in percent, unknown named", () => {
  assert.equal(perDayText(0.004), "0,40 %/Tag")
  assert.equal(perDayText(null), "unbekannt")
})

test("only analyses with a flag on are loaded", () => {
  assert.deepEqual([...activeWhatIf(undefined)], [])
  assert.deepEqual([...activeWhatIf({ strategy_health: { stage: "off" }, capital_efficiency: { stage: "shadow" }, casino: { stage: "live" } })], ["capital_efficiency"])
})
