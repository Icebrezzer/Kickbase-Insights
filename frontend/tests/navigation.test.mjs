import assert from "node:assert/strict"
import { test } from "node:test"
import { AREAS, EXTRA_PATHS, areaOf, showsLive } from "../src/lib/navigation.ts"

const ROUTES = ["/", "/markt", "/spieltag", "/automatik", "/konkurrenz", "/spieler", "/merkliste", "/vergleich", "/fair-value", "/planer", "/transfers", "/live", "/liga", "/status"]

test("five areas in the order of the mobile bar", () => {
  assert.deepEqual(AREAS.map((area) => area.label), ["Heute", "Team", "Markt", "Trader", "Liga"])
})

test("every existing page stays reachable, each in one place", () => {
  const listed = [...AREAS.flatMap((area) => area.paths), ...EXTRA_PATHS]
  assert.deepEqual([...listed].sort(), [...ROUTES].sort())
  assert.equal(new Set(listed).size, listed.length)
})

test("deep links find their area", () => {
  assert.equal(areaOf("/liga/manager/42")?.key, "league")
  assert.equal(areaOf("/planer")?.key, "team")
  assert.equal(areaOf("/transfers")?.key, "market")
  assert.equal(areaOf("/")?.key, "today")
  assert.equal(areaOf("/marktwert"), null)
  assert.equal(areaOf("/status"), null)
})

test("the live indicator sits on a reachable entry", () => {
  assert.deepEqual(AREAS.filter(showsLive).map((area) => area.key), ["team"])
})
