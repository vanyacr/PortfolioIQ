import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

for (const width of [1440, 1024, 768, 390, 360]) {
  test(`readiness layout and filters at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 960 });
    await page.goto("/demo");
    await expect(page.getByText("77", { exact: true }).first()).toBeVisible();
    await expect(page.getByRole("img", { name: /Portfolio value and remaining cost/ }).locator("svg").first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    if (process.env.PORTFOLIOIQ_SCREENSHOTS) {
      const folder = resolve(process.env.PORTFOLIOIQ_SCREENSHOTS, "audit");
      await mkdir(folder, { recursive: true });
      await page.screenshot({ path: resolve(folder, `after-${width}.png`), animations: "disabled" });
    }
    if (width <= 768) {
      const toggle = page.getByRole("button", { name: /^Filters/ });
      await expect(toggle).toHaveAttribute("aria-expanded", "false");
      await toggle.focus();
      await page.keyboard.press("Enter");
      await expect(toggle).toHaveAttribute("aria-expanded", "true");
    }
    await expect(page.getByRole("combobox", { name: "Owner" })).toBeVisible();
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect(results.violations.map(({ id, nodes }) => ({ id, elements: nodes.map((node) => node.target) }))).toEqual([]);
  });
}
