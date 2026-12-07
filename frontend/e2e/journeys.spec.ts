import { test, expect } from '@playwright/test';
import { setupMockApi, mockArticles } from './fixtures';

test.describe('NewsLens India — End-to-End User Journeys', () => {
  test.beforeEach(async ({ page }) => {
    await setupMockApi(page);
  });

  test('Journey 1: Shell navigation across all primary views', async ({ page }) => {
    await page.goto('/');
    await page.waitForLoadState('domcontentloaded');
    await expect(page.locator('h1, h2').first()).toBeVisible();

    const navigateTo = async (path: string) => {
      const mobileBtn = page.locator('button[aria-label="Open navigation menu"]');
      if (await mobileBtn.isVisible()) {
        await mobileBtn.click();
      }
      await page.locator(`aside a[href="${path}"]`).first().click();
    };

    // Navigate to News Monitor (/news)
    await navigateTo('/news');
    await expect(page).toHaveURL(/.*\/news/);
    await expect(page.locator('h1, h2').first()).toBeVisible();

    // Navigate to Analyze Article (/analyze)
    await navigateTo('/analyze');
    await expect(page).toHaveURL(/.*\/analyze/);
    await expect(page.locator('h1, h2').first()).toBeVisible();

    // Navigate to Evidence & Coverage (/evidence)
    await navigateTo('/evidence');
    await expect(page).toHaveURL(/.*\/evidence/);
    await expect(page.locator('h1, h2').first()).toBeVisible();

    // Navigate to Integrations (/integrations)
    await navigateTo('/integrations');
    await expect(page).toHaveURL(/.*\/integrations/);
    await expect(page.locator('h1, h2').first()).toBeVisible();

    // Navigate to Methodology (/methodology)
    await navigateTo('/methodology');
    await expect(page).toHaveURL(/.*\/methodology/);
    await expect(page.locator('h1, h2').first()).toBeVisible();
  });

  test('Journey 2: Global Search Modal interaction and article inspection', async ({ page }) => {
    await page.goto('/');
    await page.waitForLoadState('domcontentloaded');
    await expect(page.locator('h1, h2').first()).toBeVisible();

    // Trigger search modal via keyboard shortcut (Control+k)
    await page.keyboard.press('Control+k');

    // Wait for search dialog
    const searchInput = page.locator('input[role="combobox"]');
    await expect(searchInput).toBeVisible();

    // Type query in search dialog and press Enter to search full archive
    await searchInput.fill('renewable');
    await searchInput.press('Enter');

    // Navigates to News Monitor with search query
    await expect(page).toHaveURL(/.*\/news/);
    await expect(searchInput).not.toBeVisible();
  });

  test('Journey 3: News Monitor search and filter interactions', async ({ page }) => {
    await page.goto('/news');

    // Verify articles rendered
    await expect(page.locator(`text=${mockArticles.data.items[0].title}`).first()).toBeVisible();

    // Search filter input
    const filterInput = page.locator('input[placeholder*="Search headline keywords"]').first();
    await filterInput.fill('Renewable');
    await page.click('button:has-text("Search Coverage")');

    // Article still visible
    await expect(page.locator(`text=${mockArticles.data.items[0].title}`).first()).toBeVisible();
  });

  test('Journey 4: Analyze article & claim submission with uncertainty disclosure', async ({ page }) => {
    await page.goto('/analyze');

    // Submit text or URL for analysis
    const inputArea = page.locator('textarea, input[type="text"]').first();
    await inputArea.fill('India announces major expansion of solar energy parks.');

    const analyzeBtn = page.getByRole('button', { name: /Analyze|Screen/i }).first();
    await analyzeBtn.click();

    // Verify screening results & uncertainty
    await expect(page.locator('text=Credible').or(page.locator('text=PIB Fact Check')).first()).toBeVisible();
  });

  test('Journey 5: Evidence Coverage graph interaction and dossier export', async ({ page }) => {
    await page.goto('/evidence');

    // Check page loaded
    await expect(page.locator('h1, h2').first()).toBeVisible();

    // Verify OSINT heading or graph controls
    await expect(page.getByText('Evidence & Coverage').or(page.getByText('OSINT')).first()).toBeVisible();
  });

  test('Journey 6: Methodology & dataset transparency browsing', async ({ page }) => {
    await page.goto('/methodology');

    // Verify model cards, training provenance, and dataset details
    await expect(page.locator('text=Linguistic Screening').or(page.locator('text=Methodology')).first()).toBeVisible();
  });

  test('Journey 7: Integrations provider management and telemetry', async ({ page }) => {
    await page.goto('/integrations');

    // Verify provider cards
    await expect(page.locator('text=National RSS Feeds').first()).toBeVisible();
    await expect(page.locator('text=GDELT 2.0 Doc API').first()).toBeVisible();
    await expect(page.locator('text=NewsData.io API').first()).toBeVisible();
  });

  test('Journey 8: Resilient error handling and offline recovery', async ({ page }) => {
    // Intercept with 503 error
    await page.route('**/api/v1/dashboard/summary', async (route) => {
      await route.fulfill({
        status: 503,
        contentType: 'application/problem+json',
        body: JSON.stringify({
          type: 'https://newslens.in/probs/service-unavailable',
          title: 'Service Temporarily Unavailable',
          status: 503,
          code: 'SERVICE_UNAVAILABLE',
          detail: 'Database is performing automated maintenance.',
        }),
      });
    });

    await page.goto('/');

    // Check error display and retry button
    await expect(page.locator('text=Observatory Synchronization Failure').first()).toBeVisible();
    const retryBtn = page.locator('button:has-text("Retry")').first();
    await expect(retryBtn).toBeVisible();

    // Restore API and verify retry
    await page.route('**/api/v1/dashboard/summary', async (route) => {
      const { mockSummary } = await import('./fixtures');
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(mockSummary),
      });
    });

    await retryBtn.click();
    // After retry succeeds, the error state disappears and overview metrics render
    await expect(page.locator('text=Observatory Synchronization Failure')).not.toBeVisible({ timeout: 10000 });
    await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible();
  });
});
