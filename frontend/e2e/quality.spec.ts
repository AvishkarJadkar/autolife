import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "./fixtures";
import { animationsDone, APP_PAGES, settled } from "./helpers";

test.describe("accessibility", () => {
  for (const path of APP_PAGES) {
    test(`no serious accessibility problems on ${path}`, async ({ page }) => {
      await page.goto(path);
      await settled(page);
      const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
      const serious = results.violations
        .filter((v) => v.impact === "serious" || v.impact === "critical")
        .map((v) => `${v.id}: ${v.help} (${v.nodes.length}×) ${v.nodes[0]?.target.join(" ")}`);
      expect(serious, serious.join("\n")).toEqual([]);
    });
  }

});

test.describe("security policy", () => {
  // Against a production build this proves the Content-Security-Policy doesn't block
  // anything the app itself needs (in development the policy is looser).
  test("no page triggers a Content-Security-Policy violation", async ({ page }) => {
    test.setTimeout(180_000);
    const violations: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error" && /Content Security Policy/i.test(msg.text())) {
        violations.push(`${page.url()}: ${msg.text()}`);
      }
    });
    for (const path of ["/login", ...APP_PAGES]) {
      await page.goto(path);
      await settled(page);
    }
    expect(violations, violations.join("\n")).toEqual([]);
  });
});

test.describe("accessibility, signed out", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  for (const path of ["/", "/login", "/signup"]) {
    test(`no serious accessibility problems on ${path} (signed out)`, async ({ page }) => {
      await page.goto(path);
      await animationsDone(page);
      const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
      const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
      expect(serious.map((v) => v.id)).toEqual([]);
    });
  }
});

test.describe("phone layout", () => {
  test.use({ viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true });

  test("no page is wider than a phone screen", async ({ page }) => {
    test.setTimeout(180_000);
    const tooWide: string[] = [];
    for (const path of APP_PAGES) {
      await page.goto(path);
      await settled(page);
      const width = await page.evaluate(() => document.documentElement.scrollWidth);
      if (width > 375) tooWide.push(`${path}: ${width}px`);
    }
    expect(tooWide).toEqual([]);
  });
});
