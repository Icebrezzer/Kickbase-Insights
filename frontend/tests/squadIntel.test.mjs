import assert from "node:assert/strict"
import { test } from "node:test"
import { BUDGET_STATUS_LABEL, CAUTION, CERTAINTY_LABEL, chainGainText, chainMoneyText, forecastText, gainText, reasonText, shareText, stepTargetText } from "../src/lib/squadIntel.ts"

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

test("W17.08: development steps and transfer chains in words, unknown stays unknown", () => {
  const money = (value) => `${value / 1_000_000} Mio.`
  assert.equal(stepTargetText({ target_ids: [], estimated_gain: null, estimated_cost: null }, {}, 3, money), "Kein passendes Ziel auf Markt oder Watchlist")
  assert.equal(stepTargetText({ target_ids: ["7"], estimated_gain: 12.5, estimated_cost: 4_000_000 }, { 7: "Müller" }, 3, money), "Müller · +12,5 Pkt. in 3 Spielen · 4 Mio.")
  assert.equal(stepTargetText({ target_ids: ["8"], estimated_gain: null, estimated_cost: null }, {}, 3, money), "Unbekannt · Zugewinn unbekannt · Preis unbekannt")
  assert.equal(chainMoneyText({ total_cost: 10_000_000, sale_proceeds: 6_000_000, net_cost: 4_000_000, budget_after: 1_000_000 }, money), "Kauf 10 Mio. · Erlös 6 Mio. · netto 4 Mio. · danach 1 Mio.")
  assert.equal(chainMoneyText({ total_cost: 3_000_000, sale_proceeds: 0, net_cost: 3_000_000, budget_after: null }, money), "Kauf 3 Mio. · netto 3 Mio. · danach unbekannt")
  assert.equal(chainGainText(null), "Zugewinn unbekannt")
  assert.equal(chainGainText(4.25), "+4,3 Pkt. am nächsten Spieltag")
  assert.equal(chainGainText(0), "keine Verbesserung")
  assert.equal(BUDGET_STATUS_LABEL.unknown, "Kontostand unbekannt")
  assert.ok(CAUTION.has("UNKNOWN_TEAM") && reasonText("UNKNOWN_TEAM") === "Verein unbekannt")
})
