// W15.27: requests, payload and load time per page, and polling with the tab shown and hidden.
// Run against a local demo server only. No real account or trade is used.
// BASE=http://127.0.0.1:8000 AUDIT_PLAYWRIGHT_MODULE=… node perf.mjs [--idle-seconds 70] [--out perf.json]
import assert from "node:assert/strict"
import { writeFile } from "node:fs/promises"
const { chromium } = await import(process.env.AUDIT_PLAYWRIGHT_MODULE ?? "playwright")
const BASE = process.env.BASE ?? "http://127.0.0.1:8765"
assert.equal(new URL(BASE).hostname, "127.0.0.1")
const arg = (name, fallback) => {
  const i = process.argv.indexOf(name)
  return i > 0 ? process.argv[i + 1] : fallback
}
const IDLE = Number(arg("--idle-seconds", "70")) * 1000
const routes = ["/", "/spieltag", "/markt", "/konkurrenz", "/liga", "/spieler", "/merkliste", "/transfers", "/planer", "/automatik", "/automatik?bereich=experten", "/status"]

const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || undefined })
const context = await browser.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: "block" })
await context.route("**/*", (route) => (new URL(route.request().url()).origin === BASE ? route.continue() : route.abort()))
assert.equal((await context.request.post(`${BASE}/api/auth/login`, { data: { email: "demo@demo.de", password: "demo" } })).status(), 200)

/** Every finished request of the page, with its body size */
function recorder(page) {
  const seen = []
  page.on("requestfinished", async (request) => {
    const url = new URL(request.url())
    const sizes = await request.sizes().catch(() => null)
    seen.push({ path: url.pathname, search: url.search, type: request.resourceType(), bytes: sizes ? sizes.responseBodySize : 0, at: Date.now() })
  })
  return seen
}

const pages = []
for (const route of routes) {
  const page = await context.newPage() // A fresh page: nothing cached in memory, like opening the app on that page
  const seen = recorder(page)
  const start = Date.now()
  await page.goto(BASE + route, { waitUntil: "networkidle" })
  const ms = Date.now() - start
  const api = seen.filter((r) => r.path.startsWith("/api/"))
  const keys = api.map((r) => r.path + r.search)
  const duplicates = keys.filter((key, i) => keys.indexOf(key) !== i)
  pages.push({
    route, ms, api: api.length, duplicates: [...new Set(duplicates)],
    apiKb: Math.round(api.reduce((sum, r) => sum + r.bytes, 0) / 1024),
    jsKb: Math.round(seen.filter((r) => r.type === "script").reduce((sum, r) => sum + r.bytes, 0) / 1024),
    largest: api.sort((a, b) => b.bytes - a.bytes).slice(0, 3).map((r) => `${r.path} ${Math.round(r.bytes / 1024)} KB`),
  })
  await page.close()
}

/** Polling: requests while the tab stays on a page, shown and then hidden */
async function polling(route) {
  const page = await context.newPage()
  const seen = recorder(page)
  await page.goto(BASE + route, { waitUntil: "networkidle" })
  const shownFrom = Date.now()
  await page.waitForTimeout(IDLE)
  const shown = seen.filter((r) => r.at >= shownFrom && r.path.startsWith("/api/")).map((r) => r.path)
  await page.evaluate(() => {
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" })
    Object.defineProperty(document, "hidden", { configurable: true, get: () => true })
    window.dispatchEvent(new Event("visibilitychange"))
    document.dispatchEvent(new Event("visibilitychange"))
  })
  const hiddenFrom = Date.now()
  await page.waitForTimeout(IDLE)
  const hidden = seen.filter((r) => r.at >= hiddenFrom && r.path.startsWith("/api/")).map((r) => r.path)
  await page.close()
  return { route, seconds: IDLE / 1000, shown, hidden }
}

const idle = IDLE > 0 ? [await polling("/"), await polling("/automatik")] : []
await browser.close()
const report = { at: new Date().toISOString(), pages, idle }
const out = arg("--out", null)
if (out) await writeFile(out, JSON.stringify(report, null, 2))
console.table(pages.map(({ route, ms, api, apiKb, jsKb, duplicates }) => ({ route, ms, api, apiKb, jsKb, dup: duplicates.length })))
for (const { route, shown, hidden } of idle) console.log(`${route}: ${shown.length} requests shown (${[...new Set(shown)].join(", ")}), ${hidden.length} hidden (${[...new Set(hidden)].join(", ")})`)
