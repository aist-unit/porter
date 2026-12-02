import { test, expect } from '@playwright/test';
import { writeFile } from 'node:fs/promises';

const outputPath = 'porter-visual-preflight.txt';

test('capture representative request list and detail interface evidence', async ({ page }) => {
  const views: Array<Record<string, unknown>> = [];
  for (const viewport of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    await page.goto('/');
    await expect(page.getByRole('heading', { name: 'Requests' })).toBeVisible();
    views.push({
      name: `list-${viewport.width}`,
      viewport,
      accessibility: await page.locator('body').ariaSnapshot(),
      bodyFont: await page.locator('body').evaluate((element) => getComputedStyle(element).fontFamily),
      html: await page.content(),
    });
    await page.screenshot({ path: `porter-list-${viewport.width}.png`, fullPage: true });

    await page.getByRole('link', { name: 'Kitchen faucet drip' }).click();
    await expect(page.getByRole('heading', { name: 'Kitchen faucet drip' })).toBeVisible();
    views.push({
      name: `detail-${viewport.width}`,
      viewport,
      accessibility: await page.locator('body').ariaSnapshot(),
      bodyFont: await page.locator('body').evaluate((element) => getComputedStyle(element).fontFamily),
      html: await page.content(),
    });
    await page.screenshot({ path: `porter-detail-${viewport.width}.png`, fullPage: true });
  }
  await writeFile(outputPath, JSON.stringify(views, null, 2), 'utf8');
});
