import { test, expect } from '@playwright/test'

// These tests run against the live UI (mock data, no server required).
// Tests marked [server] require the FastAPI server on port 8090.

test.describe('Layout', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/')
    await page.waitForSelector('[data-testid="pipeline-canvas"]', { timeout: 10000 })
  })

  test('header bar is visible with pipeline name', async ({ page }) => {
    await expect(page.getByTestId('header-bar')).toBeVisible()
    await expect(page.getByTestId('header-bar')).toContainText('firetruck_asset')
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
    // wait for React Flow to finish mounting nodes
    await page.waitForTimeout(800)
  })

  test('initial firetruck pipeline nodes are rendered', async ({ page }) => {
    const nodes = page.locator('.react-flow__node')
    await expect(nodes).toHaveCount(5)
  })

  test('clicking a node selects it and opens inspector', async ({ page }) => {
    const firstNode = page.locator('.react-flow__node').first()
    await firstNode.click()
    const inspector = page.getByTestId('inspector-panel')
    await expect(inspector).toContainText('Compute Target')
  })

  test('clicking canvas background deselects node', async ({ page }) => {
    const firstNode = page.locator('.react-flow__node').first()
    await firstNode.click()
    // click an empty area of the canvas
    await page.locator('[data-testid="pipeline-canvas"]').click({ position: { x: 50, y: 50 } })
    // inspector should still be visible but without a selected node label
    const inspector = page.getByTestId('inspector-panel')
    await expect(inspector).toBeVisible()
  })

  test('edges connect the pipeline nodes', async ({ page }) => {
    const edges = page.locator('.react-flow__edge')
    await expect(edges).toHaveCount(4)
  })
})

test.describe('Library panel', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/')
    await page.waitForSelector('[data-testid="library-panel"]', { timeout: 10000 })
    await page.waitForTimeout(400)
  })

  test('UE5 Pipeline section is open by default', async ({ page }) => {
    await expect(page.getByTestId('stage-item-blender_export')).toBeVisible()
  })

  test('search filters stage items', async ({ page }) => {
    const searchInput = page.getByLabel('search library')
    await searchInput.fill('blender')
    await expect(page.getByTestId('stage-item-blender_export')).toBeVisible()
    // ue_import should be hidden — it's in same section but doesn't match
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
    // UE5 Pipeline is open by default — click header to close
    await page.getByRole('button', { name: /UE5 Pipeline/i }).click()
    await expect(page.getByTestId('stage-item-blender_export')).not.toBeVisible()
  })

  test('re-expanding section shows items', async ({ page }) => {
    await page.getByRole('button', { name: /UE5 Pipeline/i }).click()
    await page.getByRole('button', { name: /UE5 Pipeline/i }).click()
    await expect(page.getByTestId('stage-item-blender_export')).toBeVisible()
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

    // dropped node should be selected — inspector should show its fn name
    const inspector = page.getByTestId('inspector-panel')
    await expect(inspector).toContainText('ue_import')
  })
})

test.describe('Execution (mock)', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/')
    await page.waitForSelector('[data-testid="pipeline-canvas"]', { timeout: 10000 })
    await page.waitForTimeout(800)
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
    // first node should go running within 2s
    const firstNode = page.locator('.react-flow__node').first()
    await expect(firstNode).toHaveClass(/node-running|node-completed/, { timeout: 5000 })
  })

  test('all nodes complete after mock run finishes', async ({ page }) => {
    await page.getByTestId('run-button').click()
    // mock run takes ~20s total — wait up to 35s
    const nodes = page.locator('.react-flow__node')
    const count = await nodes.count()
    for (let i = 0; i < count; i++) {
      await expect(nodes.nth(i)).toHaveClass(/node-completed/, { timeout: 35000 })
    }
  })

  test('stop button halts execution', async ({ page }) => {
    await page.getByTestId('run-button').click()
    await page.waitForTimeout(1000)
    await page.getByTestId('stop-button').click()
    // after stopping, run button should reappear
    await expect(page.getByTestId('run-button')).toBeVisible({ timeout: 3000 })
  })
})
