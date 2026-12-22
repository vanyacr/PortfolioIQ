import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("landing preview loads real demo data, public navigation works and homepage passes selected accessibility rules", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "All your investments. One beautiful view." })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Portfolio overview" })).toBeVisible();
  await expect(page.getByRole("img", { name: /Portfolio value and remaining cost/ })).toBeVisible();
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map(({ id, nodes }) => ({ id, nodes: nodes.map((n) => n.target) }))).toEqual([]);
  if (process.env.PORTFOLIOIQ_SCREENSHOTS) {
    const folder = resolve(process.env.PORTFOLIOIQ_SCREENSHOTS);
    await mkdir(folder, { recursive: true });
    await page.screenshot({ path: resolve(folder, "saas-home.png"), animations: "disabled" });
  }
  for (const path of ["features", "how-it-works", "about", "privacy", "terms", "support", "sign-up", "forgot-password", "reset-password"]) {
    const response = await page.goto(`/${path}`);
    expect(response?.status()).toBe(200);
    await expect(page.locator("h1")).toBeVisible();
  }
});

test("demo filters, all eleven views, sample import and reset, command palette, and exports", async ({ page }) => {
  await page.goto("/demo");
  await expect(page.getByRole("heading", { name: "Portfolio overview", exact: true })).toBeVisible();
  await expect(page.getByText("77", { exact: true }).first()).toBeVisible();
  const accessibility = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(accessibility.violations.map(({ id, nodes }) => ({ id, nodes: nodes.map((n) => n.target) }))).toEqual([]);
  if (process.env.PORTFOLIOIQ_SCREENSHOTS) {
    await page.screenshot({ path: resolve(process.env.PORTFOLIOIQ_SCREENSHOTS, "saas-overview.png"), animations: "disabled" });
  }
  const portfolio = page.getByRole("combobox", { name: "Portfolio", exact: true });
  await portfolio.selectOption({ label: "Family portfolio" });
  await expect(portfolio).toHaveValue(/.+/);
  await portfolio.selectOption("");
  await page.keyboard.press("Control+k");
  await expect(page.getByRole("dialog", { name: "Search workspace" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const links = [["Portfolios", "Portfolios"], ["Holdings", "Holdings"], ["Transactions", "Transactions"],
    ["Data Imports", "Data imports"], ["Data Quality", "Data quality"], ["Analytics", "Analytics"],
    ["Historical Trends", "Historical trends"], ["Reports", "Reports"], ["Settings", "Settings"], ["Help", "Help"]];
  for (const [link, heading] of links) {
    await page.getByRole("complementary", { name: "Workspace sidebar" }).getByRole("link", { name: link, exact: true }).click();
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
    if (link === "Data Quality" && process.env.PORTFOLIOIQ_SCREENSHOTS) {
      await expect(page.getByRole("heading", { name: "Validation findings" })).toBeVisible();
      await page.screenshot({ path: resolve(process.env.PORTFOLIOIQ_SCREENSHOTS, "saas-quality.png"), animations: "disabled" });
    }
  }
  await page.getByRole("link", { name: "Data Imports", exact: true }).click();
  await page.getByRole("button", { name: "Preview sample" }).click();
  await expect(page.getByText("51 accepted · 5 rejected · 1 duplicates")).toBeVisible();
  await page.getByRole("button", { name: "Confirm sample import" }).click();
  await expect(page.getByText("Sample imported into Practice imports.")).toBeVisible();
  await page.getByRole("button", { name: "Reset demo imports" }).click();
  await expect(page.getByText("Demo reset.")).toBeVisible();
  await page.getByRole("link", { name: "Reports", exact: true }).click();
  await expect(page.getByRole("link", { name: "Download Consolidated holdings" })).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download Consolidated holdings" }).click();
  expect((await download).suggestedFilename()).toBe("portfolioiq_synthetic_holdings_2025-12-31.csv");
  await page.emulateMedia({ media: "print" });
  await expect(page.getByRole("heading", { name: "Portfolio summary", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Download Consolidated holdings" })).toBeHidden();
});

test("mobile navigation, protected route redirect, and expired callback state", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/demo");
  await expect(page.getByRole("heading", { name: "Portfolio overview" })).toBeVisible();
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Holdings", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Holdings", exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.goto("/workspace/holdings");
  await expect(page).toHaveURL(/\/sign-in/);
  await page.goto("/auth/callback?next=//example.org");
  await expect(page).toHaveURL(/\/sign-in/);
});
