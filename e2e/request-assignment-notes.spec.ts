import { test, expect } from '@playwright/test';

test('desk assigns and clears a request and preserves chronological notes across status changes', async ({ page }) => {
  const browserErrors: string[] = [];
  page.on('console', (message) => {
    if (message.type() === 'error') browserErrors.push(message.text());
  });
  page.on('pageerror', (error) => browserErrors.push(error.message));

  await page.goto('/');
  await expect(page.getByText('Alex Morgan')).toBeVisible();
  await expect(page.getByText('Priya Shah')).toBeVisible();
  await expect(page.getByText('Sam Okonkwo')).toBeVisible();

  await page.getByRole('link', { name: 'Kitchen faucet drip' }).click();
  await expect(page.getByRole('heading', { name: 'Kitchen faucet drip' })).toBeVisible();
  await expect(page.getByText('Current owner: Unassigned')).toBeVisible();
  await page.getByLabel('Assign to').selectOption({ label: 'Priya Shah' });
  await page.getByRole('button', { name: 'Save assignment' }).click();
  await expect(page.getByText('Current owner: Priya Shah')).toBeVisible();

  await page.getByLabel('Written by').fill('Sam Okonkwo');
  await page.locator('#note-body').fill('Replaced the washer.');
  await page.getByRole('button', { name: 'Add note' }).click();
  await expect(page.getByText('Replaced the washer.')).toBeVisible();
  await page.getByLabel('Written by').fill('Alex Morgan');
  await page.locator('#note-body').fill('Checked for leaks.');
  await page.getByRole('button', { name: 'Add note' }).click();
  await expect(page.getByText('Checked for leaks.')).toBeVisible();
  const noteBodies = page.locator('.note-body');
  await expect(noteBodies.nth(0)).toHaveText('Replaced the washer.');
  await expect(noteBodies.nth(1)).toHaveText('Checked for leaks.');

  await page.getByRole('button', { name: 'Mark closed' }).click();
  await expect(page.locator('[data-status="closed"]')).toBeVisible();
  await expect(page.getByText('Current owner: Priya Shah')).toBeVisible();
  await expect(page.getByText('Replaced the washer.')).toBeVisible();
  await page.getByRole('button', { name: 'Reopen' }).click();
  await expect(page.locator('[data-status="open"]')).toBeVisible();
  await expect(page.getByText('Current owner: Priya Shah')).toBeVisible();

  await page.getByLabel('Assign to').selectOption({ label: 'Unassigned' });
  await page.getByRole('button', { name: 'Save assignment' }).click();
  await expect(page.getByText('Current owner: Unassigned')).toBeVisible();
  await page.getByRole('link', { name: 'All requests' }).click();
  const kitchenRow = page.getByRole('row').filter({ hasText: 'Kitchen faucet drip' });
  await expect(kitchenRow).toContainText('Unassigned');
  await expect(kitchenRow).not.toContainText('Replaced the washer.');
  expect(browserErrors).toEqual([]);
});

test('new request starts unassigned with no notes and its required note fields are enforced', async ({ page }) => {
  const browserErrors: string[] = [];
  page.on('console', (message) => {
    if (message.type() === 'error') browserErrors.push(message.text());
  });
  page.on('pageerror', (error) => browserErrors.push(error.message));
  await page.goto('/requests/new');
  await page.getByLabel('Title').fill('E2E empty-note request');
  await page.getByLabel('Details').fill('Created for required field verification.');
  await page.getByLabel('Asked by').fill('Taylor Reed');
  await page.getByLabel('Location').fill('Test room');
  await page.getByRole('button', { name: 'Save request' }).click();
  await expect(page.getByRole('heading', { name: 'E2E empty-note request' })).toBeVisible();
  await expect(page.getByText('Current owner: Unassigned')).toBeVisible();
  await expect(page.getByText('No notes yet.')).toBeVisible();
  await expect(page.getByLabel('Written by')).toHaveAttribute('required', '');
  await expect(page.locator('#note-body')).toHaveAttribute('required', '');
  expect(browserErrors).toEqual([]);
});
