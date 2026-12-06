import type { Page } from "@playwright/test";

/** Browser-side API answers for the website funnels (sign-up, verify, demo, checkout). */
export async function mockCsrf(page: Page): Promise<void> {
  await page.route("**/api/v1/auth/csrf", (route) =>
    route.fulfill({ json: { csrfToken: "test-csrf-token" } }),
  );
}

export const PENDING_VERIFY = {
  status: 401,
  data: { flows: [{ id: "verify_email", is_pending: true }] },
  meta: { is_authenticated: false },
};

export async function fillAccount(page: Page): Promise<void> {
  await page.getByLabel("Your name").fill("Dana Lee");
  await page.getByLabel("Email").fill("dana@mapleleafcpa.ca");
  await page.getByLabel("Password", { exact: true }).fill("correct horse battery 42");
  await page.getByRole("button", { name: "Continue" }).click();
}
