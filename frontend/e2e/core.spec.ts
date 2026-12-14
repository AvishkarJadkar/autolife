import { expect, test } from "./fixtures";
import { settled } from "./helpers";

test("create, complete and find a task", async ({ page }) => {
  await page.goto("/tasks");
  const title = `Pay electricity bill ${test.info().workerIndex}-${Date.now()}`;
  const add = page.getByLabel("Add a task");
  await add.fill(title);
  await add.press("Enter");
  await expect(page.getByText(title)).toBeVisible();

  await page.getByRole("checkbox", { name: `Complete "${title}"` }).click();
  await page.getByRole("navigation", { name: "Task views" }).getByRole("button", { name: /Completed/ }).click();
  await expect(page.getByText(title)).toBeVisible();

  // Search works within a view; "All" lists open tasks only, so search the completed ones.
  await page.getByLabel("Search tasks").fill("electricity");
  await expect(page.getByText(title)).toBeVisible();
  await page.getByLabel("Search tasks").fill("groceries");
  await expect(page.getByText("No matching tasks")).toBeVisible();
});

test("turning an action off blocks the automation that needs it", async ({ page }) => {
  await page.goto("/settings?tab=permissions");
  await settled(page);
  const row = page.getByRole("listitem").filter({ hasText: "Add events" });
  await row.getByRole("radio", { name: "Off" }).click();
  await expect(page.getByText("Add events: Off.")).toBeVisible();

  await page.goto("/automations");
  const card = page.getByRole("article").filter({ hasText: "Daily planning" });
  await expect(card.getByText(/“Add events” is turned off/)).toBeVisible();
  await expect(card.getByRole("button", { name: "Run now" })).toBeDisabled();

  await page.goto("/settings?tab=activity");
  await expect(page.getByText("Set “Add events” to Off")).toBeVisible();
});

test("download my data gives a zip", async ({ page }) => {
  await page.goto("/settings?tab=account");
  await settled(page); // a click before the page is interactive does nothing
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download my data" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(/^autolife-export-\d{4}-\d{2}-\d{2}\.zip$/);
});
