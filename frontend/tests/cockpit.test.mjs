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
