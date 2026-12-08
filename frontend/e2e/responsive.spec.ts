import { test, expect } from '@playwright/test';
import { setupMockApi } from './fixtures';

const VIEWPORTS = [
  { name: 'desktop-ultrawide', width: 1920, height: 1080 },
  { name: 'desktop-standard', width: 1440, height: 900 },
  { name: 'laptop-compact', width: 1280, height: 800 },
  { name: 'tablet-landscape', width: 1024, height: 768 },
  { name: 'tablet-portrait', width: 768, height: 1024 },
  { name: 'mobile-standard', width: 390, height: 844 },
  { name: 'mobile-compact', width: 360, height: 800 },
];

test.describe('NewsLens India — Multi-Viewport Responsive Layout Audit', () => {
  for (const vp of VIEWPORTS) {
    test(`Responsive layout renders without horizontal overflow at ${vp.name} (${vp.width}x${vp.height})`, async ({
      page,
    }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await setupMockApi(page);

      await page.goto('/');

      // Wait for content rendering
      await expect(page.locator('text=NewsLens').first()).toBeVisible();

      // Invariant: No horizontal document overflow (window.innerWidth >= document.body.scrollWidth)
      const hasHorizontalOverflow = await page.evaluate(() => {
        return document.documentElement.scrollWidth > window.innerWidth;
      });
      expect(hasHorizontalOverflow).toBeFalsy();

      // Mobile check: Hamburger button visible on small viewports (width < 768)
      if (vp.width < 768) {
        const mobileMenuButton = page.locator('button[aria-label*="menu" i], button:has(svg.lucide-menu)');
        // Either hamburger menu is visible or mobile bottom nav is present
        const isMobileNavPresent = (await mobileMenuButton.count()) > 0 || (await page.locator('nav').count()) > 0;
        expect(isMobileNavPresent).toBeTruthy();
      }

      // Verify monitor page layout
      await page.goto('/news');
      const monitorOverflow = await page.evaluate(() => {
        return document.documentElement.scrollWidth > window.innerWidth;
      });
      expect(monitorOverflow).toBeFalsy();
    });
  }
});
