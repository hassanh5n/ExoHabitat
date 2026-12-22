// Requires both servers, plus Chrome or a Playwright-installed Chromium.
import { chromium } from 'playwright'
import { strict as assert } from 'node:assert'

const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || 'chrome',
  args: ['--enable-unsafe-swiftshader'],
})
try {
  const page = await browser.newPage({ viewport: { width: 850, height: 520 } })
  const errors = [],
    wasm = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text())
  })
  page.on('response', (res) => {
    if (res.url().endsWith('.wasm')) wasm.push([new URL(res.url()).pathname, res.status()])
    if (res.status() >= 400) errors.push(res.url() + ' ' + res.status())
  })
  await page.addInitScript(() => {
    const contexts = new Set()
    const get = HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext = function (type, ...args) {
      const context = get.call(this, type, ...args)
      if (
        context &&
        type.startsWith('webgl') &&
        this.getAttribute('aria-label') === 'Planetary simulation'
      ) {
        contexts.add(context)
        document.documentElement.dataset.contexts = String(contexts.size)
      }
      return context
    }
  })
  await page.goto(process.env.APP_URL || 'http://localhost:3000', { timeout: 120000 })
  const snap = async (name) => {
    if (process.env.SHOTS) await page.screenshot({ path: process.env.SHOTS + '/' + name + '.png' })
  }
  const ready = async (id) => {
    await page
      .locator('canvas[data-ready="true"][data-world="' + id + '"]')
      .waitFor({ timeout: 90000 })
      .catch(async (e) => {
        throw new Error([e.message, ...errors, await page.locator('body').innerText()].join('\n'))
      })
    assert.deepEqual(errors, [])
    console.log('Ready', id)
  }
  await ready('mars/SURFACE')
  await snap('surface')
  await page.keyboard.down('w')
  await page.waitForFunction(() => document.querySelector('small')?.textContent.match(/Z (?!0\.0)/))
  await page.keyboard.up('w')
  console.log('Manual', await page.locator('small').innerText())
  const click = (name) => page.getByRole('button', { name, exact: true }).click({ timeout: 30000 })
  await click('Orbit')
  await click('Follow')
  await page.getByLabel('Build module or crop').selectOption('nuclear_rtg')
  await click('Deploy')
  await page.getByText('OPERATIONAL', { exact: true }).waitFor()
  await page.getByLabel('Build module or crop').selectOption('dwarf_potato')
  await click('Plant')
  await page
    .locator('.note')
    .filter({ hasText: /FROZEN|WILT|UNPOWERED|DAMAGED|MELTED/ })
    .waitFor()
  console.log('Crop', await page.locator('.note').innerText())
  await click('Scout site')
  await click('Auto')
  await click('Manual')
  await page.waitForFunction(() => /Waypoint [3-9]/.test(document.body.innerText), undefined, {
    timeout: 90000,
  })
  console.log('Autonomous', await page.locator('small').innerText())
  await snap('scout')
  if (process.env.FULL_ROUTE) {
    await page.getByText('Survey site reached').waitFor({ timeout: 300000 })
    console.log('Arrived', await page.locator('small').innerText())
    for (const label of ['Build pressurized dome', 'Deploy ice drill', 'Install hydroponics', 'Plant dwarf potato'])
      await click(label)
    await page.getByText('Your first crop is growing').waitFor()
    await snap('outpost')
  }
  const selector = page.getByLabel('World', { exact: true })
  for (const id of (
    await selector.locator('option').evaluateAll((opts) => opts.map((o) => o.value))
  ).slice(1)) {
    await selector.selectOption(id)
    await ready(id)
    await snap(id.replace('/', '_'))
  }
  for (let i = 0; i < 10; i++)
    await selector.selectOption(
      ['moon/SURFACE', 'titan/SURFACE', 'europa/SURFACE', 'exo_trappist-1_e/SURFACE', 'mars/SURFACE'][
        i % 5
      ],
    )
  await ready('mars/SURFACE')
  assert.equal(await page.locator('canvas').count(), 1)
  assert.equal(await page.locator('html').getAttribute('data-contexts'), '1')
  assert.deepEqual(wasm, [['/wasm/HavokPhysics.wasm', 200]])
  assert.deepEqual(errors, [])
  console.log('10 rapid switches, 1 WebGL context, 1 Havok WASM 200, 0 console/page/HTTP errors')
} finally {
  await browser.close()
}
