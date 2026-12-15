import { test } from "node:test"
import assert from "node:assert/strict"
import { portraitSources } from "../src/lib/portraits.ts"

const cdn = path => path && "https://kickbase.b-cdn.net/" + path
const source = cdn("player.png")
const local = "/api/portraits/7?league=5&v=123"
const get = row => portraitSources("7", source, row, "5", false, cdn)

test("official, verified local, previous and pool are ordered and deduplicated", () => {
  const paths = get({ local: "123", backup: "pool/playersbig/7.png", revision: "x" })
  assert.deepEqual(paths, [source + "?v=x", local, cdn("pool/playersbig/7.png"), cdn("pool/players/7.png")])
  assert.equal(get({ stale: true, local: "123" })[0], local)
  assert.deepEqual(get({ missing: true }), [])
  assert.deepEqual(get({ missing: true, local: "123" }), [local])
})
test("no unsolicited remote requests for demos or invalid ids", () => {
  assert.deepEqual(portraitSources("7", null, undefined, "1", true, cdn), [])
  assert.deepEqual(portraitSources("../", null, undefined, "1", false, cdn), [])
})
