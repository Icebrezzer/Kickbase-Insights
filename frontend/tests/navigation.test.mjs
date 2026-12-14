import assert from "node:assert/strict"
import { test } from "node:test"
import { AREAS, EXTRA_PATHS, areaOf, MOBILE, MORE, leagueDestination } from "../src/lib/navigation.ts"

const ROUTES = ["/", "/markt", "/spieltag", "/automatik", "/konkurrenz", "/spieler", "/merkliste", "/vergleich", "/fair-value", "/planer", "/kaderplanung", "/transfers", "/live", "/liga", "/status"]

test("four direct links in the order of the mobile bar", () => {
  assert.deepEqual(MOBILE.map((area) => area.label), ["Heute", "Team", "Markt", "Auto-Trader"])
})

test("every existing page stays reachable, each in one place", () => {
  const listed = [...AREAS.flatMap((area) => area.paths), ...EXTRA_PATHS]
  assert.deepEqual([...listed].sort(), [...ROUTES].sort())
  assert.equal(new Set(listed).size, listed.length)
})

test("deep links find their area", () => {
  assert.equal(areaOf("/liga/manager/42")?.key, "league")
  assert.equal(areaOf("/planer")?.key, "team")
  assert.equal(areaOf("/transfers"), null)
  assert.equal(areaOf("/")?.key, "today")
  assert.equal(areaOf("/marktwert"), null)
  assert.equal(areaOf("/status"), null)
})

test("More includes league and standalone pages, manager detail resets on league change", () => {
  assert.deepEqual([...MORE].sort(), [...EXTRA_PATHS, "/liga", "/konkurrenz"].sort())
  assert.equal(leagueDestination("/liga/manager/42"), "/liga")
  assert.equal(leagueDestination("/markt"), "/markt")
})
