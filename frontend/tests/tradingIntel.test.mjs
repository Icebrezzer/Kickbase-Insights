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

test("W18.08: market phase and concentration texts", async () => {
  const { PHASE_LABEL, hhiText, phaseDetail } = await import("../src/lib/tradingIntel.ts")
  assert.equal(PHASE_LABEL.matchday, "Spieltag läuft")
  assert.equal(phaseDetail({ hours_to_next_kickoff: 2.2, matches_total: 9, matches_finished: 1 }), "nächster Anstoß in 2 Std. · 1 von 9 Spielen beendet")
  assert.equal(phaseDetail({ hours_to_next_kickoff: 0.4, matches_total: null, matches_finished: null }), "nächster Anstoß in unter einer Stunde")
  assert.equal(phaseDetail({ hours_to_next_kickoff: 75, matches_total: 9, matches_finished: 0 }), "nächster Anstoß in 3 Tagen · 0 von 9 Spielen beendet")
  assert.equal(phaseDetail({ hours_to_next_kickoff: null, matches_total: null, matches_finished: null }), "Spielplan unbekannt")
  assert.equal(hhiText(null), "–")
  assert.equal(hhiText(0.1348), "0,13")
})

test("W18.08: the play chance says when unknown players are left out", async () => {
  const { HHI_HINT, playChanceHint } = await import("../src/lib/tradingIntel.ts")
  assert.equal(playChanceHint(0), "nach Marktwert gewichtet")
  assert.equal(playChanceHint(null), "nach Marktwert gewichtet")
  assert.equal(playChanceHint(0.12), "nach Marktwert gewichtet, nur Spieler mit bekannter Chance")
  assert.match(HHI_HINT, /0 = breit gestreut, 1 = /)
})
