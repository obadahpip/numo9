import { expect, test, type Page } from "@playwright/test";

import { blocking, describeFindings, runAxe } from "../../../packages/ui/e2e/a11y";
import { mockCsrf } from "./helpers";

/**
 * Q-02 — lead capture on the website: the four forms (T07, axe 0 serious) and the first-touch
 * source they carry (T06). Browser-side calls to /api/public/v1/leads/ are answered here.
 */
async function captureLeads(page: Page): Promise<Record<string, unknown>[]> {
  const bodies: Record<string, unknown>[] = [];
  await mockCsrf(page);
  await page.route("**/api/public/v1/leads/", async (route) => {
    bodies.push(route.request().postDataJSON() as Record<string, unknown>);
    await route.fulfill({ status: 202, json: { status: "received" } });
  });
  return bodies;
}

async function noSeriousAxe(page: Page): Promise<void> {
  const findings = blocking(await runAxe(page));
  expect(findings, describeFindings(findings)).toEqual([]);
}

test("contact form: errors, then sent with the first-touch source", async ({ page }) => {
  const bodies = await captureLeads(page);
  await page.goto("/en/pricing?utm_source=google&utm_medium=cpc&ref=CPA-BC");
  await page.goto("/en/contact");
  const form = page.getByTestId("lead-form-contact");
  await form.getByRole("button", { name: "Send message" }).click();
  await expect(form.getByRole("alert")).toContainText("Fix 3 things to continue");
  await noSeriousAxe(page);
  await form.getByLabel("Your name").fill("Dana Lee");
  await form.getByLabel("Email").fill("dana@mapleleafcpa.ca");
  await form.getByLabel("How can we help?").fill("Moving 40 clients.");
  await form.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByTestId("lead-sent-contact")).toContainText("Thanks — we received it");
  expect(bodies).toHaveLength(1);
  expect(bodies[0]).toMatchObject({
    type: "contact",
    utm_source: "google",
    utm_medium: "cpc",
    referral_code: "CPA-BC",
    landing_path: "/en/pricing",
    website: "",
  });
});

test("demo request with a preferred time", async ({ page }) => {
  const bodies = await captureLeads(page);
  await page.goto("/en/demo");
  const form = page.getByTestId("lead-form-demo");
  await noSeriousAxe(page);
  await form.getByLabel("Your name").fill("Sam Roy");
  await form.getByLabel("Work email").fill("sam@birchlane.ca");
  await form.getByLabel("Business name").fill("Birch Lane Bakery Ltd.");
  await form.getByLabel("Province or territory").selectOption("QC");
  await form.getByRole("radio", { name: "Afternoon" }).check();
  await form.getByRole("button", { name: "Request my demo" }).click();
  await expect(page.getByTestId("lead-sent-demo")).toBeVisible();
  expect(bodies[0]).toMatchObject({ type: "demo", preferred_time: "afternoon", province: "QC" });
});

test("partner enquiry on For Accountants and newsletter on Resources", async ({ page }) => {
  const bodies = await captureLeads(page);
  await page.goto("/en/accountants");
  await noSeriousAxe(page);
  const partner = page.getByTestId("lead-form-partner");
  await partner.getByLabel("Your name").fill("Priya Nair");
  await partner.getByLabel("Email").fill("priya@nairco.ca");
  await partner.getByLabel("Firm name").fill("Nair & Co.");
  await partner.getByLabel("Province or territory").selectOption("BC");
  await partner.getByRole("button", { name: "Send enquiry" }).click();
  await expect(page.getByTestId("lead-sent-partner")).toBeVisible();
  await page.goto("/en/resources");
  await noSeriousAxe(page);
  const news = page.getByTestId("lead-form-newsletter");
  await news.getByLabel("Email").fill("alex@example.ca");
  await news.getByRole("checkbox").check();
  await news.getByRole("button", { name: "Subscribe" }).click();
  await expect(page.getByTestId("lead-sent-newsletter")).toContainText("You're subscribed");
  expect(bodies.map((b) => b.type)).toEqual(["partner", "newsletter"]);
  expect(bodies[1]).toMatchObject({ consent_newsletter: true, landing_path: "/en/accountants" });
});
