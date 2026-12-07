import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

/**
 * Production smoke suite (T-05-T19). Read-only checks of a deployed Numo9, then sandbox actions
 * that touch only the dedicated smoke organisation (SMOKE_ORG, created by
 * `manage.py seed_smoke_org`): a contact is created and archived. Nothing else is written.
 * Configuration: playwright.smoke.config.ts.
 */
const env = {
  base: process.env.SMOKE_BASE_URL ?? "",
  email: process.env.SMOKE_EMAIL ?? "",
  password: process.env.SMOKE_PASSWORD ?? "",
  org: process.env.SMOKE_ORG ?? "",
  apiKey: process.env.SMOKE_API_KEY ?? "",
  website: process.env.SMOKE_WEBSITE_URL ?? "",
};

test.skip(!env.base, "SMOKE_BASE_URL is not set: the smoke suite runs against a deployed Numo9");

const signedIn = () => Boolean(env.email && env.password && env.org);

async function signIn(page: Page): Promise<void> {
  await page.goto(`/login?next=/o/${env.org}/home`);
  await page.getByLabel(/^Email/).fill(env.email);
  await page.getByLabel(/^Password/).fill(env.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL(new RegExp(`/o/${env.org}/`), { timeout: 20_000 });
}

async function csrf(request: APIRequestContext): Promise<string> {
  const response = await request.get("/api/v1/auth/csrf");
  expect(response.ok()).toBeTruthy();
  const body = (await response.json()) as { csrfToken?: string };
  return body.csrfToken ?? "";
}

test.describe("read-only", () => {
  test("health endpoint answers ok", async ({ request }) => {
    const response = await request.get("/healthz");
    expect(response.status()).toBe(200);
    expect(await response.text()).toContain("ok");
  });

  test("HTTPS with security headers", async ({ request }) => {
    const response = await request.get("/login");
    expect(response.status()).toBeLessThan(400);
    const headers = response.headers();
    expect(env.base.startsWith("https://")).toBeTruthy();
    expect(headers["strict-transport-security"]).toMatch(/max-age=\d+/);
    expect(headers["x-content-type-options"]).toBe("nosniff");
    expect(headers["content-security-policy"] ?? "").not.toBe("");
  });

  test("sign-in page renders", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Sign in to Numo9");
  });

  test("public website home renders", async ({ request }) => {
    test.skip(!env.website, "SMOKE_WEBSITE_URL not set");
    const response = await request.get(env.website);
    expect(response.status()).toBeLessThan(400);
  });

  test("public API answers with the smoke key", async ({ request }) => {
    test.skip(!env.apiKey, "SMOKE_API_KEY not set");
    const response = await request.get("/api/public/v1/credential", {
      headers: { Authorization: `Bearer ${env.apiKey}` },
    });
    expect(response.status()).toBe(200);
    expect(response.headers()["ratelimit-limit"]).toBeTruthy();
  });

  test("published OpenAPI document is served", async ({ request }) => {
    const response = await request.get("/api/public/v1/openapi.json");
    expect(response.status()).toBe(200);
    const body = (await response.json()) as { openapi?: string };
    expect(body.openapi).toMatch(/^3\./);
  });
});

test.describe("smoke organisation", () => {
  test.skip(!signedIn(), "SMOKE_EMAIL / SMOKE_PASSWORD / SMOKE_ORG not set");

  test("signs in and opens the home, the trial balance and the training library", async ({
    page,
  }) => {
    await signIn(page);
    await page.goto(`/o/${env.org}/home`);
    await expect(page.getByRole("main")).toBeVisible();
    await page.goto(`/o/${env.org}/reports/trial-balance`);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const training = await page.request.get("/api/v1/training/sessions");
    expect(training.status()).toBe(200);
    const body = (await training.json()) as { sessions: unknown[] };
    expect(body.sessions.length).toBeGreaterThan(0);
  });

  test("sandbox action: create and archive a contact in the smoke organisation", async ({
    page,
  }) => {
    await signIn(page);
    const token = await csrf(page.request);
    const name = `Smoke contact ${Date.now()}`;
    const created = await page.request.post(`/api/v1/o/${env.org}/contacts`, {
      headers: { "X-CSRFToken": token },
      data: { display_name: name, roles: ["customer"] },
    });
    expect(created.status()).toBe(201);
    const contact = (await created.json()) as { id: string; display_name: string };
    expect(contact.display_name).toBe(name);
    const archived = await page.request.post(
      `/api/v1/o/${env.org}/contacts/${contact.id}/archive`,
      { headers: { "X-CSRFToken": token } },
    );
    expect(archived.status()).toBe(200);
    expect(((await archived.json()) as { status: string }).status).toBe("archived");
  });
});
