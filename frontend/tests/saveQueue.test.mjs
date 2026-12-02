import assert from "node:assert/strict"
import { test } from "node:test"
import { SaveQueue } from "../src/lib/saveQueue.ts"

/** A fake server: stores with revision check, answers when the test releases the request */
function server() {
  const state = { revision: 1, value: null, requests: [] }
  const send = (value, revision) =>
    new Promise((resolve, reject) => {
      state.requests.push({ value, revision, release: (fail) => {
        if (fail) return reject(fail)
        if (revision !== state.revision) return reject(Object.assign(new Error("conflict"), { status: 409 }))
        state.revision += 1
        state.value = value
        resolve({ ...value, revision: state.revision })
      } })
    })
  return { state, send }
}
const tick = () => new Promise((r) => setTimeout(r, 0))

test("W15.03: double change sends one after another, the newest last, with the fresh revision", async () => {
  const { state, send } = server()
  const seen = []
  const q = new SaveQueue(1, send, { saved: (r, settled) => seen.push([r.n, settled]), failed: () => assert.fail() })
  q.submit({ n: 1 })
  q.submit({ n: 2 })
  q.submit({ n: 3 })
  assert.equal(state.requests.length, 1, "only one request in flight")
  state.requests[0].release()
  await tick()
  assert.equal(state.requests.length, 2, "the newest waiting change follows, the middle one is skipped")
  assert.deepEqual(state.requests[1].value, { n: 3 })
  assert.equal(state.requests[1].revision, 2)
  state.requests[1].release()
  await tick()
  assert.deepEqual(seen, [[1, false], [3, true]], "only the last answer settles the form")
  assert.deepEqual(state.value, { n: 3 })
  assert.equal(q.busy, false)
})

test("W15.03: reversed answers cannot happen, a stale tab gets a conflict, a server error is no success", async () => {
  const { state, send } = server()
  const errors = []
  let saved = 0
  const tab1 = new SaveQueue(1, send, { saved: () => saved++, failed: (e) => errors.push(e) })
  const tab2 = new SaveQueue(1, send, { saved: () => saved++, failed: (e) => errors.push(e) })
  tab1.submit({ n: 1 })
  state.requests[0].release()
  await tick()
  tab2.submit({ n: 2 })
  state.requests[1].release()
  await tick()
  assert.equal(saved, 1)
  assert.equal(errors[0].status, 409, "the second tab still had revision 1")
  assert.deepEqual(state.value, { n: 1 }, "the first tab's save survives")

  tab1.submit({ n: 4 })
  tab1.submit({ n: 5 })
  state.requests[2].release(new Error("500"))
  await tick()
  assert.equal(errors.length, 2, "a server error is reported")
  assert.equal(state.requests.length, 3, "a change built on the failed one is not sent")
  assert.equal(tab1.busy, false)
})
