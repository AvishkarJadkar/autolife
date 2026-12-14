import { test as base } from "@playwright/test";
import { signUpViaApi } from "./helpers";

/**
 * One throwaway user per test worker, reused by that worker's tests. The backend allows only
 * a few sign-ups a minute from one address, so a user per test would trip the rate limit.
 */
export const test = base.extend<object, { workerStorageState: string }>({
  storageState: ({ workerStorageState }, provide) => provide(workerStorageState),
  workerStorageState: [
    async ({ browser }, provide, workerInfo) => {
      const file = workerInfo.project.outputDir + `/.auth/worker-${workerInfo.parallelIndex}.json`;
      const { baseURL, ignoreHTTPSErrors } = workerInfo.project.use;
      const page = await browser.newPage({ baseURL, ignoreHTTPSErrors });
      await signUpViaApi(page);
      await page.context().storageState({ path: file });
      await page.close();
      await provide(file);
    },
    { scope: "worker" },
  ],
});

export { expect } from "@playwright/test";
