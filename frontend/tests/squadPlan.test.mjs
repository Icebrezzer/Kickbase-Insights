import assert from "node:assert/strict"
import { test } from "node:test"
import { capitalText, fitText } from "../src/lib/squadPlan.ts"

const money = (value) => `${value / 1_000_000} Mio.`

test("capital names unknown prices and an unknown budget instead of reading them as zero", () => {
  assert.match(capitalText({ priority: 1, players: 1, cost: 0, unknownPrices: 1, shortfall: 0 }, money), /Finanzierung offen/)
  assert.equal(capitalText({ priority: 1, players: 2, cost: 12_000_000, unknownPrices: 1, shortfall: 2_000_000 }, money),
    "Muss: 2 Spieler · mind. 12 Mio. · 1 Preis unbekannt · fehlen mind. 2 Mio.")
  assert.equal(capitalText({ priority: 2, players: 3, cost: 5_000_000, unknownPrices: 0, shortfall: null }, money),
    "bis Wunsch: 3 Spieler · 5 Mio. · Kontostand unbekannt")
  assert.equal(capitalText({ priority: 3, players: 0, cost: 0, unknownPrices: 0, shortfall: 0 }, money), "bis Vielleicht: keine Spieler")
  assert.equal(capitalText({ priority: 1, players: 1, cost: 1_000_000, unknownPrices: 0, shortfall: 0 }, money), "Muss: 1 Spieler · 1 Mio. · finanzierbar")
})

test("fit stays unknown without an expectation", () => {
  assert.equal(fitText(null), "Fit unbekannt")
  assert.equal(fitText(-3), "keine Verbesserung")
  assert.equal(fitText(12.25), "+12,3 Pkt./Spiel")
})
