import { expect, test as signedIn } from "./fixtures";
import { test } from "@playwright/test";

test.describe("landing page, signed out", () => {
  test("shows the product and leads to sign up and sign in", async ({ page }) => {
    const cspErrors: string[] = [];
    page.on("console", (m) => {
      if (m.type() === "error" && /Content Security Policy/i.test(m.text())) cspErrors.push(m.text());
    });
    await page.goto("/");
    await expect(page).toHaveURL(/\/$/);
    await expect(page).toHaveTitle("Autolife · Your personal AI chief of staff");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("organised by one assistant");

    // Section links jump within the page.
    await page.getByRole("navigation", { name: "Sections" }).getByRole("link", { name: "Privacy" }).click();
    await expect(page).toHaveURL(/#privacy$/);
    await expect(page.getByRole("heading", { name: "Built to be trusted with your life" })).toBeInViewport();

    await page.getByRole("link", { name: "Create your account" }).first().click();
    await expect(page).toHaveURL(/\/signup$/);
    await page.goto("/");
    await page.getByRole("banner").getByRole("link", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/login$/);
    expect(cspErrors).toEqual([]);
  });

  test("fits a phone screen", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
  });
});

signedIn("signed-in visitors to / go straight to Home", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/home$/);
});
