import assert from "node:assert/strict"
import { test } from "node:test"
import { CAUTION, CERTAINTY_LABEL, forecastText, gainText, reasonText, shareText } from "../src/lib/squadIntel.ts"

test("W17.07: forecast in words, an incomplete horizon says what is missing", () => {
  assert.equal(forecastText({ matchdays: 1, points: 752.4, per_matchday: 752.4, missing_matches: 0, complete: true }), "Nächster Spieltag: 752 Pkt.")
  assert.equal(
    forecastText({ matchdays: 3, points: 2377, per_matchday: 792.3, missing_matches: 2, complete: false }),
    "3 Spieltage: 2.377 Pkt. (792,3 je Spieltag) · 2 Spiele ohne Termin, nicht eingerechnet",
  )
  assert.equal(forecastText({ matchdays: 5, points: null, per_matchday: null, missing_matches: 0, complete: false }), "5 Spieltage: unbekannt")
})

test("W17.07: reasons, gain and shares, unknown stays unknown", () => {
  assert.equal(reasonText("FILLS_GAP"), "schließt eine Lücke")
  assert.equal(reasonText("NEW_CODE"), "NEW_CODE")
  assert.ok(CAUTION.has("OVER_BUDGET") && !CAUTION.has("WISH_PLAYER"))
  assert.equal(gainText(null, 3), "Zugewinn unbekannt")
  assert.equal(gainText(12.5, 3), "+12,5 Pkt. in 3 Spielen")
  assert.equal(shareText(null), "–")
  assert.equal(shareText(0.734), "73 %")
  assert.equal(CERTAINTY_LABEL.unbekannt, "unbekannt")
})
