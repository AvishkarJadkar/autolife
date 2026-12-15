import { type Page, expect } from "@playwright/test";

export function uniqueEmail(prefix = "e2e"): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.com`;
}

export function randomPassword(): string {
  return `T3st-${crypto.randomUUID()}`;
}

/** Sign up a throwaway user through the API (same session cookies as the page) and skip onboarding. */
export async function signUpViaApi(page: Page, name = "E2E User"): Promise<{ email: string }> {
  const email = uniqueEmail();
  await page.goto("/login");
  const result = await page.evaluate(
    async ({ email, password, name }) => {
      await fetch("/api/v1/auth/csrf");
      const csrf = () => decodeURIComponent(/autolife_csrf=([^;]+)/.exec(document.cookie)?.[1] ?? "");
      const signup = await fetch("/api/v1/auth/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf() },
        body: JSON.stringify({ email, password, display_name: name, timezone: "UTC" }),
      });
      const onboarding = await fetch("/api/v1/me/onboarding/complete", {
        method: "POST",
        headers: { "X-CSRF-Token": csrf() },
      });
      return [signup.status, onboarding.status];
    },
    { email, password: randomPassword(), name },
  );
  expect(result).toEqual([201, 200]);
  return { email };
}

/** Pages a signed-in user can open from the sidebar and settings. */
export const APP_PAGES = [
  "/home",
  "/assistant",
  "/tasks",
  "/calendar",
  "/reminders",
  "/email",
  "/journal",
  "/goals",
  "/memory",
  "/automations",
  "/settings?tab=profile",
  "/settings?tab=preferences",
  "/settings?tab=ai",
  "/settings?tab=permissions",
  "/settings?tab=connections",
  "/settings?tab=activity",
  "/settings?tab=security",
  "/settings?tab=account",
];

/** Wait until the page has finished loading its data (no skeletons left) and animating. */
export async function settled(page: Page): Promise<void> {
  await page.waitForLoadState("networkidle");
  await expect(page.locator('[data-slot="skeleton"]')).toHaveCount(0);
  await animationsDone(page);
}

/** Wait for entrance animations (finite ones; spinners loop forever) to finish. Measuring
 *  colour contrast mid-fade sees half-transparent text and reports false failures.
 *  Scroll-driven fades follow the scroll position rather than the clock, so they never finish;
 *  they are skipped (below the fold they are fully transparent, which axe treats as hidden). */
export async function animationsDone(page: Page): Promise<void> {
  await page.waitForFunction(() =>
    document
      .getAnimations()
      .every(
        (a) =>
          a.timeline !== document.timeline ||
          a.playState !== "running" ||
          a.effect?.getComputedTiming().endTime === Infinity,
      ),
  );
}
