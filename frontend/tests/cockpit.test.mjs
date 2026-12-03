import assert from "node:assert/strict"
import { test } from "node:test"
import { MODE_LABEL, ordered, stateText } from "../src/lib/cockpit.ts"

const row = (name, inactive, attention = [], mode = "off") => ({ name, inactive, attention, mode })

test("leagues needing attention first, inactive ones last but listed", () => {
  const rows = [row("a", true, ["x"]), row("b", false), row("c", false, ["Kontostand negativ"]), row("d", false)]
  assert.deepEqual(ordered(rows).map((r) => r.name), ["c", "b", "d", "a"])
})

test("state words and modes", () => {
  assert.equal(stateText(row("a", true, ["ignored"])), "Für dich inaktiv")
  assert.equal(stateText(row("b", false, ["A", "B"])), "A · B")
  assert.equal(stateText(row("c", false)), "Nichts offen")
  assert.equal(MODE_LABEL.dry_run, "Probelauf")
})

test("W16.07: open recommendations and the Manager DNA in words, unknown stays empty", async () => {
  const { dnaText, recommendationText } = await import("../src/lib/cockpit.ts")
  assert.equal(recommendationText({ 1: 1, 2: 0, 3: 2 }), "1 dringend · 2 Hinweise")
  assert.equal(recommendationText({ 1: 0, 2: 0, 3: 0 }), "")
  assert.equal(recommendationText(undefined), "")
  assert.equal(dnaText({ stored: true, label: "Investor", goal_label: "Vorderes Drittel" }), "Investor · Vorderes Drittel")
  assert.equal(dnaText({ stored: false, label: "Ausgewogen", goal_label: "Vorderes Drittel" }), "Manager-DNA offen")
})
