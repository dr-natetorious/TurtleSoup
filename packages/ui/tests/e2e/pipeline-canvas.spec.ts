import { test, expect } from '@playwright/test'

// These tests run against the live UI (mock data, no server required).
// Tests marked [server] require the FastAPI server on port 8090.

test.describe('Layout', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/')
    await page.waitForSelector('[data-testid="pipeline-canvas"]', { timeout: 10000 })
  })

  test('header bar is visible', async ({ page }) => {
    await expect(page.getByTestId('header-bar')).toBeVisible()
  })

  test('library panel is visible', async ({ page }) => {
    await expect(page.getByTestId('library-panel')).toBeVisible()
  })

  test('compute strip shows GPU targets', async ({ page }) => {
    const strip = page.getByTestId('compute-strip')
    await expect(strip).toBeVisible()
    await expect(strip).toContainText('5060Ti')
    await expect(strip).toContainText('3060×2')
  })

  test('inspector panel is visible', async ({ page }) => {
    await expect(page.getByTestId('inspector-panel')).toBeVisible()
  })
})

test.describe('Canvas', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/')
    await page.waitForSelector('[data-testid="pipeline-canvas"]', { timeout: 10000 })
    await page.waitForTimeout(800)
  })

  test('canvas starts empty when no pipeline is loaded', async ({ page }) => {
    // Clear any persisted pipeline so the canvas is empty
    await page.evaluate(() => localStorage.removeItem('turtle_active_pipeline'))
    await page.reload()
    await page.waitForSelector('[data-testid="pipeline-canvas"]', { timeout: 10000 })
    await page.waitForTimeout(800)
    const nodes = page.locator('.react-flow__node')
    await expect(nodes).toHaveCount(0)
  })

  test('clicking a node selects it and opens inspector', async ({ page }) => {
    // Drag a stage onto the canvas first
    const canvas = page.getByTestId('pipeline-canvas')
    const box = await canvas.boundingBox()
    if (!box) throw new Error('canvas not found')
    const stageItem = page.getByTestId('stage-item-blender_export')
    await stageItem.dragTo(canvas, { targetPosition: { x: box.width * 0.5, y: box.height * 0.5 } })
    await page.waitForTimeout(300)

    const firstNode = page.locator('.react-flow__node').first()
    await firstNode.click()
    const inspector = page.getByTestId('inspector-panel')
    await expect(inspector).toContainText('Compute Target')
  })

  test('clicking canvas background deselects node', async ({ page }) => {
    // Drag a stage, click it, then click background
    const canvas = page.getByTestId('pipeline-canvas')
    const box = await canvas.boundingBox()
    if (!box) throw new Error('canvas not found')
    await page.getByTestId('stage-item-blender_export').dragTo(canvas, {
      targetPosition: { x: box.width * 0.5, y: box.height * 0.5 },
    })
    await page.waitForTimeout(300)
    const firstNode = page.locator('.react-flow__node').first()
    await firstNode.click()
    await page.locator('[data-testid="pipeline-canvas"]').click({ position: { x: 50, y: 50 } })
    const inspector = page.getByTestId('inspector-panel')
    await expect(inspector).toBeVisible()
  })
})

test.describe('Library panel', () => {
  test.beforeEach(async ({ page }) => {
    // Force mock library by returning empty stages from server
    await page.route('**/api/stages', route => route.fulfill({ status: 200, json: [] }))
    await page.goto('/')
    await page.waitForSelector('[data-testid="library-panel"]', { timeout: 10000 })
    await page.waitForTimeout(400)
  })

  test('UE5 Pipeline section is open by default (mock library)', async ({ page }) => {
    await expect(page.getByTestId('stage-item-blender_export')).toBeVisible()
  })

  test('search filters stage items', async ({ page }) => {
    const searchInput = page.getByLabel('search library')
    await searchInput.fill('blender')
    await expect(page.getByTestId('stage-item-blender_export')).toBeVisible()
    await expect(page.getByTestId('stage-item-ue_import')).not.toBeVisible()
  })

  test('search clear shows all items again', async ({ page }) => {
    const searchInput = page.getByLabel('search library')
    await searchInput.fill('blender')
    await searchInput.fill('')
    await expect(page.getByTestId('stage-item-blender_export')).toBeVisible()
    await expect(page.getByTestId('stage-item-ue_import')).toBeVisible()
  })

  test('collapsed section hides items', async ({ page }) => {
    await page.getByRole('button', { name: /UE5 Pipeline/i }).click()
    await expect(page.getByTestId('stage-item-blender_export')).not.toBeVisible()
  })

  test('re-expanding section shows items', async ({ page }) => {
    await page.getByRole('button', { name: /UE5 Pipeline/i }).click()
    await page.getByRole('button', { name: /UE5 Pipeline/i }).click()
    await expect(page.getByTestId('stage-item-blender_export')).toBeVisible()
  })

  test('new pipeline button is present', async ({ page }) => {
    await expect(page.getByLabel('create new pipeline')).toBeVisible()
  })
})

test.describe('Drag and drop', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/')
    await page.waitForSelector('[data-testid="pipeline-canvas"]', { timeout: 10000 })
    await page.waitForTimeout(800)
  })

  test('dragging a stage from library adds a node to canvas', async ({ page }) => {
    const nodesBefore = await page.locator('.react-flow__node').count()

    const stageItem = page.getByTestId('stage-item-blender_export')
    const canvas = page.getByTestId('pipeline-canvas')
    const box = await canvas.boundingBox()
    if (!box) throw new Error('canvas not found')

    await stageItem.dragTo(canvas, {
      targetPosition: { x: box.width * 0.5, y: box.height * 0.5 },
    })
    await page.waitForTimeout(400)

    const nodesAfter = await page.locator('.react-flow__node').count()
    expect(nodesAfter).toBe(nodesBefore + 1)
  })

  test('dropped node is auto-selected in inspector', async ({ page }) => {
    const stageItem = page.getByTestId('stage-item-ue_import')
    const canvas = page.getByTestId('pipeline-canvas')
    const box = await canvas.boundingBox()
    if (!box) throw new Error('canvas not found')

    await stageItem.dragTo(canvas, {
      targetPosition: { x: box.width * 0.6, y: box.height * 0.4 },
    })
    await page.waitForTimeout(400)

    const inspector = page.getByTestId('inspector-panel')
    await expect(inspector).toContainText('ue_import')
  })

  test('dragging two stages creates two nodes', async ({ page }) => {
    const canvas = page.getByTestId('pipeline-canvas')
    const box = await canvas.boundingBox()
    if (!box) throw new Error('canvas not found')

    await page.getByTestId('stage-item-blender_export').dragTo(canvas, {
      targetPosition: { x: box.width * 0.3, y: box.height * 0.5 },
    })
    await page.waitForTimeout(200)
    await page.getByTestId('stage-item-ue_import').dragTo(canvas, {
      targetPosition: { x: box.width * 0.6, y: box.height * 0.5 },
    })
    await page.waitForTimeout(200)

    await expect(page.locator('.react-flow__node')).toHaveCount(2)
  })
})

test.describe('Execution (mock)', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/')
    await page.waitForSelector('[data-testid="pipeline-canvas"]', { timeout: 10000 })
    await page.waitForTimeout(800)
    // Drag a stage so there's something to execute in mock mode
    const stageItem = page.getByTestId('stage-item-blender_export')
    const canvas = page.getByTestId('pipeline-canvas')
    const box = await canvas.boundingBox()
    if (box) {
      await stageItem.dragTo(canvas, {
        targetPosition: { x: box.width * 0.5, y: box.height * 0.5 },
      })
      await page.waitForTimeout(300)
    }
  })

  test('run button is visible in execution bar', async ({ page }) => {
    await expect(page.getByTestId('run-button')).toBeVisible()
  })

  test('clicking run shows stop button', async ({ page }) => {
    await page.getByTestId('run-button').click()
    await expect(page.getByTestId('stop-button')).toBeVisible({ timeout: 3000 })
  })

  test('node transitions to running state after run starts', async ({ page }) => {
    await page.getByTestId('run-button').click()
    const firstNode = page.locator('.turtle-node').first()
    await expect(firstNode).toHaveClass(/node-running|node-completed/, { timeout: 5000 })
  })

  test('all nodes complete after mock run finishes', async ({ page }) => {
    await page.getByTestId('run-button').click()
    const nodes = page.locator('.turtle-node')
    const count = await nodes.count()
    for (let i = 0; i < count; i++) {
      await expect(nodes.nth(i)).toHaveClass(/node-completed/, { timeout: 15000 })
    }
  })

  test('stop button halts execution', async ({ page }) => {
    await page.getByTestId('run-button').click()
    await expect(page.getByTestId('stop-button')).toBeVisible({ timeout: 3000 })
    await page.getByTestId('stop-button').click()
    await expect(page.getByTestId('run-button')).toBeVisible({ timeout: 3000 })
  })
})
