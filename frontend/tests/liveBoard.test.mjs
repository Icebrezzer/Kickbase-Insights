import assert from "node:assert/strict"
import { test } from "node:test"
import { boardMatches, diffLive, liveRanks, matchClock, planSteps } from "../src/lib/liveBoard.ts"

const now = "2026-12-15T17:00:00Z"
const player = { id: "p", teamId: "a", points: 15, events: [], goals: 0, assists: 0, yellowCards: 0, yellowRedCards: 0, redCards: 0, ownGoals: 0 }
const snapshot = (changes = {}) => ({
  day: 8, updatedAt: now,
  managers: ["x", "y"].map(id => ({ id, players: [{ ...player, ...changes }] })),
})

test("one event per shared player, including a card offset by other points", () => {
  const events = diffLive(snapshot(), snapshot({ yellowCards: 1 }))
  assert.equal(events.length, 1)
  assert.equal(events[0].kind, "yellow")
  assert.equal(events[0].points, 0)
  assert.deepEqual(events[0].managerIds, ["x", "y"])
  assert.deepEqual(diffLive(snapshot(), snapshot()), [])
})

test("no cross-day events or reverse playback from older snapshots", () => {
  assert.deepEqual(diffLive(snapshot(), { ...snapshot({ points: 0 }), day: 9 }), [])
  assert.deepEqual(diffLive(snapshot(), { ...snapshot({ points: 1 }), updatedAt: "2026-12-15T16:59:00Z" }), [])
  assert.equal(diffLive(snapshot({ events: [{ name: "Tor", points: 80 }], points: 95 }), snapshot())[0].action, "Tor korrigiert")
})

test("ties and event limits retain every score change", () => {
  assert.deepEqual(liveRanks([95, 95, 80, 0, 0, -3]), [1, 1, 3, 4, 4, 6])
  const steps = planSteps([20, 45, -90, 60, 10, 22].map(points => ({ points, kind: "points" })), new Set(["points"]))
  assert.deepEqual(steps.slice(0, 4).map(s => s.moment.points), [-90, 60, 45, 22])
  assert.deepEqual(steps.at(-1).moments.map(m => m.points), [20, 10])
})

test("clock preserves added time and stops at interval boundaries", () => {
  const clock = minute => matchClock({ minute }, now, Date.parse(now) + 600_000)
  for (const [minute, label] of [["43", "45'"], ["45", "45'"], ["90+5", "90+5'"], ["45 + 2", "45+2'"], ["HT", "HT"], ["80", "83'"]]) {
    assert.equal(clock(minute), label)
  }
})

test("active manual match takes precedence and expired selection falls back", () => {
  const live = { ...snapshot(), matches: ["b", "a"].map(id => ({ id, team1Id: id, state: "running" })) }
  assert.equal(boardMatches(live, "b").featured.id, "b")
  assert.equal(boardMatches(live, "gone").featured.id, "a")
})
