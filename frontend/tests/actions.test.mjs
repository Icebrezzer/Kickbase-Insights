import assert from "node:assert/strict"
import { test } from "node:test"
import { actions } from "../src/lib/actions.ts"

const NOW = Date.parse("2026-12-05T12:00:00Z")
const coach = (checks, deadlineHours = 30) => ({ matchday: { deadline: new Date(NOW + deadlineHours * 3_600_000).toISOString() }, lineupOpen: true, budget: -1, checks, at: "2026-12-05T11:58:00Z" })

test("a reserve shortfall is distinct from a negative balance or unknown proceeds", () => {
  const hint = (worst, after_sales) => actions({ now: NOW, trader: { at: null, deadline_forecast: { status: "short", worst, after_sales } } })[0]
  assert.equal(hint(100, 200).priority, 2)
  assert.equal(hint(100, 200).code, "SALES_NEEDED")
  assert.match(hint(-100, 0).reason, /Reserve wird aber unterschritten/)
  assert.match(hint(-100, null).reason, /offen/)
  assert.match(hint(-100, -1).reason, /Minus/)
})

test("nothing to do: an empty list", () => {
  assert.deepEqual(actions({ now: NOW, coach: coach([{ level: "ok", message: "Alles bereit für den Spieltag." }]) }), [])
})

test("critical first, each with reason, data time and a link; nothing executed", () => {
  const list = actions({
    now: NOW,
    coach: coach([{ level: "warn", message: "Die beste Elf bringt voraussichtlich +12 Punkte mehr." }, { level: "error", message: "Nur 10 von 11 Plätzen besetzt." }], 5),
    trader: { at: "2026-12-05T11:59:00Z", paused: true, blocked: [{}], deadline_forecast: null },
  })
  assert.deepEqual(list.map((a) => [a.id, a.priority]), [["lineup-gaps", 1], ["better-eleven", 2], ["deadline", 3], ["trader-paused", 3], ["trader-blocked", 3]])
  assert.ok(list.every((a) => a.reason && a.link.startsWith("/") && a.linkLabel))
  assert.equal(list[0].at, "2026-12-05T11:58:00Z")
})

test("the same problem from two sources once, the most urgent wins and keeps both reasons", () => {
  const list = actions({
    now: NOW,
    coach: coach([{ level: "error", message: "Budget negativ: -1.20 Mio. € – bis zur Deadline ausgleichen." }]),
    trader: { at: null, deadline_forecast: { status: "short", worst: -1_200_000 } },
  })
  const balance = list.filter((a) => a.id === "balance")
  assert.equal(balance.length, 1)
  assert.equal(balance[0].priority, 1)
  assert.match(balance[0].reason, /Budget negativ.*geplanten Verkäufe/)
})

test("outdated data and a failed sync are one entry; bids ending within the hour are named", () => {
  const list = actions({
    now: NOW,
    quality: { at: "2026-12-05T12:00:00Z", areas: [{ key: "deadline", label: "Deadline", status: "stale", safety: true }, { key: "forecasts", label: "Prognosen", status: "stale", safety: false }] },
    syncFailed: { at: "2026-12-05T10:10:00Z" },
    market: [
      { id: "1", lastName: "Kraus", ownBid: 5_000_000, expiresAt: new Date(NOW + 20 * 60_000).toISOString() },
      { id: "2", lastName: "Beck", ownBid: null, expiresAt: new Date(NOW + 20 * 60_000).toISOString() },
      { id: "3", lastName: "Vogel", ownBid: 1, expiresAt: new Date(NOW + 3 * 3_600_000).toISOString() },
    ],
  })
  assert.deepEqual(list.map((a) => a.id), ["data", "bid:1"])
  assert.match(list[0].reason, /^Deadline nicht aktuell/)
  assert.match(list[1].reason, /Noch 20 Min\./)
})

test("W16.06: server recommendations join the list; the same problem stays one entry with the code of the most urgent", async () => {
  const { targetLink } = await import("../src/lib/actions.ts")
  const server = (id, code, priority, extra = {}) => ({
    id, reason_code: code, priority, title: code, reason: `Server ${code}`, as_of: null, evidence: "confirmed", blocked_by: [],
    target: { route: "/automatik", params: { bereich: "strategie" }, label: "Manager-DNA" }, ...extra,
  })
  const list = actions({
    now: NOW,
    coach: coach([{ level: "error", message: "Budget negativ: -1.20 Mio. €" }]),
    recommendations: [server("balance", "BIDS_OVER_BALANCE", 2, { blocked_by: ["DATA_STALE"] }), server("dna", "DNA_MISSING", 3)],
  })
  assert.deepEqual(list.map((a) => [a.id, a.code, a.priority]), [["balance", "BALANCE_NEGATIVE", 1], ["dna", "DNA_MISSING", 3]])
  assert.match(list[0].reason, /Budget negativ.*Server BIDS_OVER_BALANCE/)
  assert.deepEqual(list[0].blockedBy, ["DATA_STALE"])
  assert.equal(list[1].link, "/automatik?bereich=strategie")
  assert.equal(list[1].evidence, "confirmed")
  assert.equal(targetLink({ route: "/status", params: {} }), "/status")
})

test("W16.06: what the browser derives carries a stable code and no evidence of its own", () => {
  const list = actions({ now: NOW, trader: { at: null, paused: true } })
  assert.deepEqual(list.map((a) => [a.code, a.evidence, a.blockedBy]), [["TRADER_PAUSED", null, []]])
})

test("Budget rescue, named lineup swap and actual minutes left", () => {
  const squad = [{ id: "1", lastName: "A", inLineup: true }, { id: "2", lastName: "B", inBest: true }]
  const c = { ...coach([{ level: "warn", message: "Die beste Elf bringt +10 Punkte." }], 0.25), squad, budget: 0, lineupSource: "kickbase" }
  const plan = actions({ now: NOW, coach: c })
  assert.match(plan[0].title, /15 Min/)
  assert.match(plan[1].reason, /B statt A/)
  const debt = { ...c, budget: -100, rescue: { sales: ["1"], enough: true, budgetAfter: 500, expectedLoss: 2 },
    checks: [{ level: "error", message: "Budget negativ" }] }
  assert.match(actions({ now: NOW, coach: debt }).find(a => a.id === "balance").reason, /Verkauf von A.*500 €/)
})

test("Only available and affordable starter upgrades before kickoff", () => {
  const player = { id: "7", lastName: "Test", expiresAt: new Date(NOW + 7200000).toISOString() }
  const buy = { player, starter: true, replaces: ["Alt"], pointsGain: 12, bid: 100 }
  const input = { now: NOW, coach: { ...coach([]), budget: 150 }, market: [player], buys: [buy],
    quality: { areas: ["deadline","squad","market","budget"].map(key => ({ key, status: "fresh" })) } }
  assert.match(actions(input)[0].reason, /statt Alt.*12 Punkte.*50 €/)
  for (const change of [{ buys: [{ ...buy, blocked: "Voll" }] }, { market: [] }, { market: [player, { ownBid: 51 }] },
    { market: [{ ...player, ownBid: 100 }] }, { quality: null }, { now: NOW + 7200000 }]) {
    assert.ok(!actions({ ...input, ...change }).some(a => a.id === "market-upgrade"))
  }
})

test("Cover open starting slots before reserves, suppress stale advice", () => {
  const input = { now: NOW, quality: { areas: [{ key: "squad", status: "fresh" }] },
    needs: [{ label: "Torwart", state: "thin" }, { label: "Abwehr", state: "gap", missing: 2 }] }
  assert.match(actions(input)[0].reason, /Abwehr \(2\)/)
  assert.deepEqual(actions({ ...input, quality: null }), [])
})

test("Keep every player warning in one task, retain urgent priority", () => {
  const list = actions({ now: NOW, coach: coach([{ level: "warn", message: "Alex verletzt" }, { level: "error", message: "Kim gesperrt" }]) })
  assert.equal(list.length, 1)
  assert.equal(list[0].priority, 1)
  assert.equal(list[0].reason, "Alex verletzt\nKim gesperrt")
})
