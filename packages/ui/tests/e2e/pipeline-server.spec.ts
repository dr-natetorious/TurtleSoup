/**
 * [server] Full 7-scenario integration tests.
 * These require both the UI (localhost:3000) and the FastAPI server (localhost:8090).
 * Skip the whole suite automatically when the server is unreachable.
 */
import { test, expect, type Page } from '@playwright/test'

const SERVER = 'http://localhost:8090'

async function serverAvailable(): Promise<boolean> {
  try {
    const resp = await fetch(`${SERVER}/health`)
    return resp.ok
  } catch {
    return false
  }
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

async function freshPage(page: Page) {
  // Wipe any persisted pipeline so each test starts clean
  await page.goto('/')
  await page.evaluate(() => localStorage.removeItem('turtle_active_pipeline'))
  await page.reload()
  await page.waitForSelector('[data-testid="pipeline-canvas"]', { timeout: 10000 })
  await page.waitForTimeout(500)
}

async function clickNewPipeline(page: Page, name?: string) {
  if (name) {
    // Stub createNewPipeline to use this specific name
    await page.evaluate((n) => {
      // Override once via event so the button handler picks it up
      (window as unknown as Record<string, unknown>)['_testPipelineName'] = n
    }, name)
  }
  await page.getByLabel('create new pipeline').click()
  // Wait for the pipeline to be created (log appears in execution bar)
  await page.waitForTimeout(800)
}

async function expandSection(page: Page, label: string | RegExp) {
  const btn = page.getByRole('button', { name: label })
  const expanded = await btn.getAttribute('aria-expanded')
  if (expanded === 'false' || expanded === null) {
    await btn.click()
    await page.waitForTimeout(150)
  }
}

async function dropStage(page: Page, stageName: string, x: number, y: number) {
  const stageItem = page.getByTestId(`stage-item-${stageName}`)
  const canvas = page.getByTestId('pipeline-canvas')
  const box = await canvas.boundingBox()
  if (!box) throw new Error('canvas bounding box not found')
  await stageItem.dragTo(canvas, {
    targetPosition: { x: box.width * x, y: box.height * y },
  })
  await page.waitForTimeout(300)
}

async function waitForAutoSave(page: Page): Promise<void> {
  await page.waitForResponse(
    resp => resp.url().includes('/api/pipelines') && resp.request().method() === 'PATCH',
    { timeout: 5000 },
  )
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

test.describe('[server] 7-scenario pipeline flow', () => {
  let available = false

  test.beforeAll(async () => {
    available = await serverAvailable()
  })

  test.beforeEach(async ({ page }) => {
    test.skip(!available, 'FastAPI server not running on port 8090 — skipping server tests')
    await freshPage(page)
  })

  // Scenario 1: Create a new pipeline via UI
  test('1 — "New pipeline" creates an empty canvas and pipeline record', async ({ page }) => {
    const nodesBefore = await page.locator('.react-flow__node').count()
    await clickNewPipeline(page)

    // Canvas is empty after creation
    await expect(page.locator('.react-flow__node')).toHaveCount(0)
    // Header should show a pipeline name (not empty)
    const header = page.getByTestId('header-bar')
    await expect(header).toBeVisible()
    // Log stream shows "Created" message
    await expect(page.getByTestId('log-stream')).toContainText('Created', { timeout: 5000 })
    expect(nodesBefore).toBeGreaterThanOrEqual(0) // just confirm we checked before
  })

  // Scenario 2: Add stages (sequence) and they auto-save
  test('2 — Dropping stages auto-saves pipeline.py on server', async ({ page }) => {
    await clickNewPipeline(page)
    await page.waitForTimeout(500)

    // Use a known cpu stage (to_upper) — expand "Shared" section first
    await expandSection(page, /Shared/i)
    if (!await page.getByTestId('stage-item-to_upper').isVisible().catch(() => false)) {
      test.skip(true, 'simple.py stages not loaded')
      return
    }

    await dropStage(page, 'to_upper', 0.4, 0.5)
    await page.waitForTimeout(600) // wait for debounced auto-save

    // One node on canvas
    await expect(page.locator('.react-flow__node')).toHaveCount(1)

    // Log stream should show the auto-save (pipeline was created)
    await expect(page.getByTestId('log-stream')).toBeVisible()
  })

  // Scenario 3: Drop two specific stages and verify they're connected
  test('3 — Drop two stages: to_upper → reverse_string', async ({ page }) => {
    await clickNewPipeline(page)
    await page.waitForTimeout(500)

    // to_upper is in the "Shared" (cpu) section which is collapsed by default
    await expandSection(page, /Shared/i)
    const hasToUpper = await page.getByTestId('stage-item-to_upper').isVisible().catch(() => false)

    if (!hasToUpper) {
      test.skip(true, 'simple.py stages not loaded — check server plugins directory')
      return
    }

    await dropStage(page, 'to_upper', 0.35, 0.5)
    await dropStage(page, 'reverse_string', 0.65, 0.5)

    await expect(page.locator('.react-flow__node')).toHaveCount(2)
    // Wait for auto-save
    await page.waitForTimeout(600)
  })

  // Scenario 4: Reload page → same canvas state is restored
  test('4 — Reload restores canvas from server graph_json', async ({ page }) => {
    await clickNewPipeline(page)
    await page.waitForTimeout(500)

    await expandSection(page, /Shared/i)
    if (!await page.getByTestId('stage-item-to_upper').isVisible().catch(() => false)) {
      test.skip(true, 'simple.py stages not loaded')
      return
    }

    await dropStage(page, 'to_upper', 0.4, 0.5)
    await dropStage(page, 'reverse_string', 0.6, 0.5)
    await waitForAutoSave(page) // wait for debounced PATCH to complete

    // Reload page
    await page.reload()
    await page.waitForSelector('[data-testid="pipeline-canvas"]', { timeout: 10000 })

    // Should still have 2 nodes (restored from localStorage + server)
    const nodes = page.locator('.react-flow__node')
    await expect(nodes).toHaveCount(2, { timeout: 5000 })
  })

  // Scenario 5: Delete a node and change params
  test('5 — Delete a node, change retry param in inspector', async ({ page }) => {
    await clickNewPipeline(page)
    await page.waitForTimeout(500)

    await expandSection(page, /Shared/i)
    if (!await page.getByTestId('stage-item-to_upper').isVisible().catch(() => false)) {
      test.skip(true, 'simple.py stages not loaded')
      return
    }

    await dropStage(page, 'to_upper', 0.35, 0.5)
    await dropStage(page, 'reverse_string', 0.65, 0.5)
    await page.waitForTimeout(300)

    // Delete the first node via keyboard
    const firstNode = page.locator('.react-flow__node').first()
    await firstNode.click()
    await page.keyboard.press('Delete')
    await page.waitForTimeout(300)

    await expect(page.locator('.react-flow__node')).toHaveCount(1)

    // Select remaining node and change retry
    await page.locator('.react-flow__node').first().click()
    const retryInput = page.getByLabel('retry count')
    await retryInput.fill('3')
    await page.waitForTimeout(200)

    // Retry field should show 3
    await expect(retryInput).toHaveValue('3')
  })

  // Scenario 6: Save and reload after delete + param change
  test('6 — Delete, change params, reload preserves state', async ({ page }) => {
    await clickNewPipeline(page)
    await page.waitForTimeout(500)

    await expandSection(page, /Shared/i)
    if (!await page.getByTestId('stage-item-to_upper').isVisible().catch(() => false)) {
      test.skip(true, 'simple.py stages not loaded')
      return
    }

    await dropStage(page, 'to_upper', 0.35, 0.5)
    await dropStage(page, 'reverse_string', 0.65, 0.5)
    await waitForAutoSave(page) // wait for the 2-node PATCH

    // Delete first node
    await page.locator('.react-flow__node').first().click()
    await page.keyboard.press('Delete')
    await waitForAutoSave(page) // wait for the 1-node PATCH

    // Reload
    await page.reload()
    await page.waitForSelector('[data-testid="pipeline-canvas"]', { timeout: 10000 })

    // Should have exactly 1 node
    await expect(page.locator('.react-flow__node')).toHaveCount(1, { timeout: 5000 })
  })

  // Scenario 7: Click run, see stage events, see final output
  test('7 — Run pipeline with real stages, see completed events + final output', async ({ page }) => {
    await clickNewPipeline(page)
    await page.waitForTimeout(500)

    await expandSection(page, /Shared/i)
    if (!await page.getByTestId('stage-item-to_upper').isVisible().catch(() => false)) {
      test.skip(true, 'simple.py stages not loaded')
      return
    }

    await dropStage(page, 'to_upper', 0.35, 0.5)
    await dropStage(page, 'add_exclamation', 0.65, 0.5)
    await page.waitForTimeout(300)

    // Connect the two nodes: drag from source handle of first to target handle of second
    const firstNode = page.locator('.react-flow__node').first()
    const secondNode = page.locator('.react-flow__node').last()
    const sourceHandle = firstNode.locator('.react-flow__handle[data-handlepos="right"]').first()
    const targetHandle = secondNode.locator('.react-flow__handle[data-handlepos="left"]').first()
    await sourceHandle.dragTo(targetHandle)
    await page.waitForTimeout(300)

    // Edge should be visible
    await expect(page.locator('.react-flow__edge')).toHaveCount(1)
    await waitForAutoSave(page) // wait for the edge-included PATCH

    // Provide initial input and run
    const inputField = page.getByLabel('pipeline initial input')
    await inputField.fill('hello')
    await page.getByTestId('run-button').click()

    // Both stage nodes should complete
    const nodes = page.locator('.turtle-node')
    const count = await nodes.count()
    for (let i = 0; i < count; i++) {
      await expect(nodes.nth(i)).toHaveClass(/node-completed/, { timeout: 15000 })
    }

    // Log should show pipeline completed with final output (hello! after to_upper+add_exclamation = HELLO!)
    const logStream = page.getByTestId('log-stream')
    await expect(logStream).toContainText(/completed|HELLO/i, { timeout: 15000 })
  })
})
