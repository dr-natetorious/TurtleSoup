import { test, expect } from '@playwright/test'

test.describe('Pipeline Canvas', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/')
    await page.waitForSelector('[data-testid="pipeline-canvas"]')
  })

  test('loads with initial pipeline nodes', async ({ page }) => {
    await expect(page.getByTestId('node-refine')).toBeVisible()
    await expect(page.getByTestId('node-txt2img')).toBeVisible()
    await expect(page.getByTestId('node-hy3d')).toBeVisible()
    await expect(page.getByTestId('node-export')).toBeVisible()
  })

  test('header bar shows pipeline name and compute status', async ({ page }) => {
    await expect(page.getByTestId('header-bar')).toBeVisible()
    await expect(page.getByTestId('header-bar')).toContainText('character_asset')
    await expect(page.getByTestId('compute-status-chips')).toBeVisible()
  })

  test('clicking a node opens inspector panel', async ({ page }) => {
    await page.getByTestId('node-txt2img').click()
    const inspector = page.getByTestId('inspector-panel')
    await expect(inspector).toContainText('txt2img')
    await expect(inspector).toContainText('Compute Target')
  })

  test('inspector shows compute target options', async ({ page }) => {
    await page.getByTestId('node-txt2img').click()
    await expect(page.getByTestId('compute-option-local-5060ti')).toBeVisible()
    await expect(page.getByTestId('compute-option-local-3060x2')).toBeVisible()
    await expect(page.getByTestId('compute-option-litellm')).toBeVisible()
  })

  test('run button starts mock execution', async ({ page }) => {
    const runBtn = page.getByTestId('run-button')
    await expect(runBtn).toBeVisible()
    await runBtn.click()

    const stopBtn = page.getByTestId('stop-button')
    await expect(stopBtn).toBeVisible()

    await expect(page.getByTestId('node-refine')).toHaveClass(/node-running|node-completed/, { timeout: 5000 })
  })

  test('log stream updates during run', async ({ page }) => {
    await page.getByTestId('run-button').click()
    const logStream = page.getByTestId('log-stream')
    await expect(logStream).not.toBeEmpty({ timeout: 3000 })
  })

  test('execution bar shows during run', async ({ page }) => {
    await page.getByTestId('run-button').click()
    await expect(page.getByTestId('execution-bar')).toBeVisible()
    await expect(page.getByTestId('stop-button')).toBeVisible()
  })

  test('compute strip shows resource usage', async ({ page }) => {
    const strip = page.getByTestId('compute-strip')
    await expect(strip).toBeVisible()
    await expect(strip).toContainText('5060Ti')
    await expect(strip).toContainText('3060×2')
  })

  test('kit library panel renders sections', async ({ page }) => {
    const panel = page.getByTestId('kit-library-panel')
    await expect(panel).toBeVisible()
    await expect(panel).toContainText('Game Assets')
    await expect(page.getByTestId('kit-item-hy3d')).toBeVisible()
  })

  test('kit library search filters items', async ({ page }) => {
    const searchInput = page.getByLabel('search kit library')
    await searchInput.fill('hy3d')
    await expect(page.getByTestId('kit-item-hy3d')).toBeVisible()
    await expect(page.getByTestId('kit-item-txt2img')).not.toBeVisible()
  })

  test('nodes complete with checkmarks after run', async ({ page }) => {
    await page.getByTestId('run-button').click()

    await expect(page.getByTestId('node-refine')).toHaveClass(/node-completed/, {
      timeout: 30000,
    })
    const check = page.getByTestId('node-refine').getByLabel('completed')
    await expect(check).toBeVisible()
  })
})
