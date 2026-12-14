// Run against a local demo server only. No real account or trade is used.
import assert from "node:assert/strict"
import { writeFile } from "node:fs/promises"
const { chromium } = await import(process.env.AUDIT_PLAYWRIGHT_MODULE ?? "playwright")
const BASE = process.env.BASE ?? "http://127.0.0.1:8765"
assert.equal(new URL(BASE).hostname, "127.0.0.1")
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || undefined })
const results = []
const routes = ["/", "/spieltag", "/markt", "/konkurrenz", "/live", "/liga", "/spieler", "/merkliste", "/vergleich", "/fair-value", "/transfers", "/planer", "/automatik", "/automatik?bereich=handel", "/automatik?bereich=strategie", "/automatik?bereich=lernen", "/automatik?bereich=experten", "/status", "/liga/manager/1002"]
try {
  for (const viewport of [{ width: 1440, height: 900 }, { width: 390, height: 844 }]) {
    const context = await browser.newContext({ viewport, serviceWorkers: "block" })
    await context.route("**/*", route => new URL(route.request().url()).origin === BASE ? route.continue() : route.abort())
    const login = await context.request.post(`${BASE}/api/auth/login`, { data: { email: "demo@demo.de", password: "demo" } })
    assert.equal(login.status(), 200)
    const page = await context.newPage()
    const errors = []
    page.on("pageerror", error => errors.push(String(error)))
    for (const route of routes) {
      await page.goto(BASE + route, { waitUntil: "networkidle" })
      await page.locator("main").waitFor()
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
      results.push({ width: viewport.width, route, overflow, errors: errors.splice(0) })
      assert.equal(overflow, 0, `${viewport.width} ${route}: horizontal overflow`)
      assert.equal(results.at(-1).errors.length, 0, `${route}: JS error`)
    }
    await page.route("**/api/automation/trader/shadow-intelligence*", route => route.fulfill({ json: {
      observed: 2, days: 30, limit: 500, categories: {missed: 2}, feasible: {missed: 1},
      realized: {count: 0, sum: null, median: null},
      reasons: [{reason: "BUDGET", category: "missed", finance: "infeasible", count: 1, sum: 150000, median: 150000}],
      bids: {ev: {won: 1, unknown: 1}}, sales: {hold_2: {count: 1, sum: 150000, median: 150000}},
      learning: {samples: 1, weight: .05, rate: 1},
    } }))
    await page.goto(BASE + "/automatik?bereich=experten", { waitUntil: "networkidle" })
    await page.getByText("Ausgänge nach Entscheidungsgrund", {exact: true}).click()
    await page.getByText(/BUDGET · Entgangener Gewinn · Finanzierung einzeln nicht finanzierbar/).waitFor()
    await page.getByText("Alternative Gebote", {exact: true}).click()
    await page.getByText(/EV-optimal · Gewonnen 1/).waitFor()
    await page.getByText("Alternative Verkäufe · hypothetisch", {exact: true}).click()
    await page.getByText(/2 Updates · 1 Fälle/).waitFor()
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), 0)
    results.push({regression: "populated shadow dashboard at " + viewport.width, passed: true})
    await context.close()
  }
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, serviceWorkers: "block" })
  await context.route("**/*", route => new URL(route.request().url()).origin === BASE ? route.continue() : route.abort())
  await context.request.post(`${BASE}/api/auth/login`, { data: { email: "demo@demo.de", password: "demo" } })
  const page = await context.newPage()
  await page.goto(BASE, { waitUntil: "networkidle" })
  await page.route("**/api/auth/logout", route => route.abort())
  await page.getByRole("button", { name: "Abmelden", exact: true }).first().click()
  await page.getByRole("alert").filter({ hasText: "Abmelden fehlgeschlagen" }).waitFor()
  assert.equal(new URL(page.url()).pathname, "/")
  await page.unroute("**/api/auth/logout")
  await page.getByRole("button", { name: "Abmelden", exact: true }).first().click()
  await page.waitForURL("**/login")
  assert.equal((await context.request.get(`${BASE}/api/auth/me`)).status(), 401)
  results.push({ regression: "logout network failure stays authenticated; successful 204 logs out", passed: true })
  // W15.16: a failed refresh keeps the last data but says it is outdated; outdated league data is said on every page
  await context.request.post(`${BASE}/api/auth/login`, { data: { email: "demo@demo.de", password: "demo" } })
  await page.goto(BASE + "/markt", { waitUntil: "networkidle" })
  let run = 1000
  const marketUrl = url => url.pathname === "/api/market"
  await page.route(marketUrl, route => route.fulfill({ status: 404, json: { detail: "weg" } }))
  await page.route("**/api/status*", async route => {
    const body = await (await route.fetch()).json()
    body.sync.lastRun = { ...body.sync.lastRun, id: run++ }
    body.sync.running = true
    await route.fulfill({ json: body })
  })
  // The status is polled every 30 s; returning to the tab refetches it (stale after 5 s)
  await page.waitForTimeout(5_500)
  await page.evaluate(() => window.dispatchEvent(new Event("visibilitychange")))
  await page.getByText("Aktualisierung fehlgeschlagen, angezeigt wird der letzte geladene Stand.").waitFor({ timeout: 40_000 })
  assert.ok(await page.locator("main table, main li").count() > 0, "the last data stays visible")
  await page.unroute(marketUrl)
  await page.unroute("**/api/status*")
  await page.route("**/api/data-quality*", route => route.fulfill({ json: { at: "", blocking: ["deadline"], areas: [
    { key: "deadline", label: "Deadline", source: "", status: "stale", safety: true, at: null, age_minutes: 900, max_age_minutes: 720, complete: null, text: "" }] } }))
  await page.goto(BASE + "/spieler", { waitUntil: "networkidle" })
  await page.getByText("Deadline: letzter vollständiger Stand vor 15 Std. Der Trader bietet bis dahin nicht auf Gewinn.").waitFor()
  await page.unroute("**/api/data-quality*")
  results.push({ regression: "stale states: failed refresh marked, outdated league data noted on every page", passed: true })

  // W15.17: real interactions: keyboard, dialog focus, saving and its error, league switch, touch targets, calm views
  await context.request.post(`${BASE}/api/auth/login`, { data: { email: "demo@demo.de", password: "demo" } })
  await page.goto(BASE + "/automatik", { waitUntil: "networkidle" })
  await page.getByRole("tab", { name: "Übersicht", exact: true }).focus()
  await page.keyboard.press("ArrowRight")
  await page.waitForURL(url => url.searchParams.get("bereich") === "handel")
  assert.equal(await page.evaluate(() => document.activeElement?.textContent), "Handel", "arrow key moves focus with the choice")
  await page.keyboard.press("End")
  await page.waitForURL(url => url.searchParams.get("bereich") === "experten")
  assert.notEqual(await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle), "none", "keyboard focus is visible")
  assert.equal(await page.locator(".animate-page-enter").count(), 0, "no entrance animation in the trader view")

  // Saving: a switch persists; a conflict says "nicht gespeichert" and shows the stored state
  await page.goto(BASE + "/automatik?bereich=handel", { waitUntil: "networkidle" })
  const sell = page.getByRole("switch").nth(3)
  const before = await sell.getAttribute("aria-checked")
  const saved = page.waitForResponse(r => r.url().includes("/api/automation/settings") && r.request().method() === "PUT")
  await sell.click()
  assert.equal((await saved).status(), 200)
  await page.reload({ waitUntil: "networkidle" })
  assert.notEqual(await page.getByRole("switch").nth(3).getAttribute("aria-checked"), before, "the change is stored")
  await page.route(url => url.pathname === "/api/automation/settings", route => route.request().method() === "PUT"
    ? route.fulfill({ status: 409, json: { detail: "Die Einstellungen wurden inzwischen woanders geändert." } }) : route.continue())
  await page.getByRole("switch").nth(3).click()
  await page.getByRole("alert").filter({ hasText: "Nicht gespeichert" }).waitFor()
  await page.unrouteAll({ behavior: "wait" })
  await page.reload({ waitUntil: "networkidle" })
  assert.notEqual(await page.getByRole("switch").nth(3).getAttribute("aria-checked"), before, "a refused save changes nothing")
  await page.getByRole("switch").nth(3).click() // back to the start
  await page.waitForResponse(r => r.url().includes("/api/automation/settings") && r.request().method() === "PUT")

  // Mobile: the menu is a dialog that takes the focus and gives it back; the league switch reaches every page
  const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: "block", hasTouch: true, isMobile: true })
  await mobile.route("**/*", route => new URL(route.request().url()).origin === BASE ? route.continue() : route.abort())
  await mobile.request.post(`${BASE}/api/auth/login`, { data: { email: "demo@demo.de", password: "demo" } })
  const touch = await mobile.newPage()
  await touch.goto(BASE + "/", { waitUntil: "networkidle" })
  const menu = touch.getByRole("button", { name: "Mehr", exact: true })
  await menu.click()
  await touch.getByRole("dialog", { name: "Mehr" }).waitFor()
  assert.ok(await touch.evaluate(() => !!document.activeElement?.closest("[role=dialog]")), "focus moves into the dialog")
  const destinations = await touch.getByRole("dialog", { name: "Mehr" }).getByRole("link").evaluateAll(links => links.map(a => a.getAttribute("href")))
  assert.deepEqual(destinations.slice(0, 5), ["/live", "/transfers", "/liga", "/konkurrenz", "/status"], "mobile menu destinations")
  await touch.keyboard.press("Escape")
  await touch.getByRole("dialog").waitFor({ state: "detached" })
  assert.ok(await menu.evaluate(button => document.activeElement === button), "focus returns to the menu button")
  const first = await touch.locator("header").innerText()
  await touch.getByRole("button", { name: "Liga wechseln" }).click()
  const other = touch.getByRole("dialog", { name: "Liga wechseln" }).locator("button[aria-pressed=false]").first()
  await other.click()
  await touch.getByRole("dialog").waitFor({ state: "detached" })
  await touch.waitForLoadState("networkidle")
  assert.notEqual(await touch.locator("header").innerText(), first, "the header shows the other league")
  await touch.getByRole("button", { name: "Liga wechseln" }).click()
  await touch.getByRole("dialog", { name: "Liga wechseln" }).locator("button[aria-pressed=false]").first().click()
  await touch.getByRole("dialog").waitFor({ state: "detached" })

  // Touch targets of at least 24 px (WCAG 2.5.8); links inside running text and visually hidden inputs are exempt
  for (const route of ["/", "/spieltag", "/markt", "/automatik", "/automatik?bereich=handel", "/planer", "/liga", "/live", "/transfers"]) {
    await touch.goto(BASE + route, { waitUntil: "networkidle" })
    const small = await touch.evaluate(() => [...document.querySelectorAll("button, a[href], select, input, [role=tab], summary")].filter(e => {
      const r = e.getBoundingClientRect()
      if (r.width <= 1 || r.height <= 1 || Math.min(r.width, r.height) >= 24) return false
      if (e.tagName === "A" && getComputedStyle(e).display === "inline") return false
      const label = e.closest("label")
      return !(label && Math.min(label.getBoundingClientRect().width, label.getBoundingClientRect().height) >= 24)
    }).map(e => `${e.tagName} ${(e.getAttribute("aria-label") || e.textContent || "").trim().slice(0, 30)}`))
    assert.deepEqual(small, [], `${route}: touch targets below 24 px`)
  }
  await mobile.close()
  results.push({ regression: "interactions: arrow keys in tabs, visible focus, save and refused save, menu dialog focus, league switch, touch targets, no animation in trader views", passed: true })

  // W15.15: the pitch upright and sideways: inside the screen, no overlapping slots, no cut names, at most
  // 400 px high when held sideways (before: 693 px on a 390 px screen; 740x360 still scrolls 30 px, a narrower
  // pitch overlaps the rows)
  for (const [width, height] of [[360, 740], [390, 844], [430, 932], [768, 1024], [1024, 768], [1440, 900], [740, 360], [844, 390], [932, 430]]) {
    const phone = await browser.newContext({ viewport: { width, height }, serviceWorkers: "block", hasTouch: width < 1024 })
    await phone.route("**/*", route => new URL(route.request().url()).origin === BASE ? route.continue() : route.abort())
    await phone.request.post(`${BASE}/api/auth/login`, { data: { email: "demo@demo.de", password: "demo" } })
    const view = await phone.newPage()
    await view.goto(BASE + "/planer", { waitUntil: "networkidle" })
    const m = await view.evaluate(() => {
      const field = document.querySelector("div.aspect-\\[68\\/92\\]")
      const p = field.getBoundingClientRect()
      const slots = [...field.querySelectorAll("button")].map(b => b.getBoundingClientRect())
      let overlaps = 0
      for (let i = 0; i < slots.length; i++) for (let j = i + 1; j < slots.length; j++) {
        const a = slots[i], b = slots[j]
        if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) overlaps++
      }
      return {
        width: p.width, height: p.height, overflow: document.documentElement.scrollWidth - innerWidth, overlaps,
        outside: slots.filter(b => b.left < p.left - 1 || b.right > p.right + 1 || b.top < p.top - 1 || b.bottom > p.bottom + 1).length,
        cut: [...field.querySelectorAll("button > span:nth-of-type(2)")].filter(l => l.scrollWidth > l.clientWidth + 1).length,
      }
    })
    assert.equal(m.overflow, 0, `${width}x${height}: horizontal overflow`)
    assert.equal(m.overlaps + m.outside + m.cut, 0, `${width}x${height}: pitch slots overlap, leave the pitch or cut names (${JSON.stringify(m)})`)
    if (height < 500) assert.ok(m.height <= 400, `${width}x${height}: pitch ${m.height} px high when held sideways`)
    await phone.close()
  }
  results.push({ regression: "pitch at 360-1440 px upright and sideways: no overlap, no cut names, sideways at most 400 px high", passed: true })
  // W15.13: the parts of the trader page are tabs with their own URL; a reload keeps the part
  await context.request.post(`${BASE}/api/auth/login`, { data: { email: "demo@demo.de", password: "demo" } })
  await page.goto(BASE + "/automatik", { waitUntil: "networkidle" })
  await page.getByText("Nächste Runde", { exact: true }).waitFor()
  await page.getByRole("tab", { name: "Lernen", exact: true }).click()
  await page.waitForURL(url => url.searchParams.get("bereich") === "lernen")
  await page.reload({ waitUntil: "networkidle" })
  assert.equal(await page.getByRole("tab", { name: "Lernen", exact: true }).getAttribute("aria-selected"), "true")
  await page.getByText("Lernstand", { exact: true }).waitFor()
  results.push({ regression: "trader tabs: URL per part, kept on reload, control summary on top", passed: true })
  await context.request.post(`${BASE}/api/auth/login`, { data: { email: "demo@demo.de", password: "demo" } })
  await page.goto(BASE, { waitUntil: "networkidle" })
  await context.clearCookies()
  await page.locator('a[href="/automatik"]').first().click()
  await page.waitForURL(url => url.pathname === "/login")
  await page.getByRole("button", { name: "Anmelden", exact: true }).waitFor()
  results.push({ regression: "expired session redirects despite cached user data", passed: true })
  await context.close()
} finally {
  await browser.close()
  if (process.env.REPORT) await writeFile(process.env.REPORT, JSON.stringify(results, null, 2))
}
console.log(JSON.stringify({ screens: results.filter(r => r.route).length, regressions: results.filter(r => r.regression).length, errors: 0 }))
