import assert from "node:assert/strict"
import { test } from "node:test"
import { tradeTotals } from "../src/lib/tradeTotals.ts"

test("Only completed trades count, including former managers, zero differs from missing", () => {
  const managers = ["a","b","c","d"].map(id => ({ id, name: "Alex" }))
  const sale = (managerId, profit, starter = false) => ({ managerId, manager: "Ex", profit, starter })
  const { rows, unmatched } = tradeTotals(managers, [
    sale("a", 900), sale("a", -200), sale("a", 555, true), sale("b", -500),
    sale("c", 0), sale("d", null), sale("former", 100), sale(null, 5000),
  ])
  assert.equal(unmatched, 1)
  assert.deepEqual(rows.map(m => [m.id, m.net]), [["a",700],["former",100],["c",0],["b",-500],["d",null]])
  assert.deepEqual([rows[0].gains, rows[0].losses, rows[0].count, rows[0].excluded], [900,-200,2,1])
})
