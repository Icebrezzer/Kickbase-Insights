import assert from "node:assert/strict"
import { test } from "node:test"
import { ALLOCATION_STATUS_LABEL, concentrationText, exitGainText, exitReasonText, percentText, perMillionText, pointsText } from "../src/lib/tradingIntel.ts"

test("W18.07: opportunity texts, unknown stays unknown", () => {
  assert.equal(perMillionText(null), "Effizienz unbekannt")
  assert.equal(perMillionText(4.25), "4,3 Pkt./Mio.")
  assert.equal(pointsText(null), "unbekannt")
  assert.equal(pointsText(6.3), "6,3 Pkt.")
  assert.equal(concentrationText(null), "Streuung unbekannt")
  assert.equal(concentrationText(0.001), "Streuung bleibt gleich")
  assert.equal(concentrationText(0.08), "Kader wird einseitiger")
  assert.equal(concentrationText(-0.05), "Kader wird breiter gestreut")
  assert.equal(percentText(null), "–")
  assert.equal(percentText(0.456), "46 %")
  assert.equal(ALLOCATION_STATUS_LABEL.reserve_unmet, "Reserve nicht gedeckt")
})

test("W18.07: exit reasons and gains", () => {
  assert.equal(exitReasonText("RESERVE_REQUIRED"), "würde die Reserve angreifen")
  assert.equal(exitReasonText("NEW_CODE"), "NEW_CODE")
  assert.equal(exitGainText(null), "Zugewinn unbekannt")
  assert.equal(exitGainText(2.04), "+2,0 Pkt. risikobereinigt")
  assert.equal(exitGainText(0), "keine Verbesserung")
})
