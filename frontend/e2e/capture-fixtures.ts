import type { Page } from "@playwright/test";

import { PAGE_PNG, ORG } from "../src/capture/fixtures";
import { mockCsrf } from "./auth-helpers";

export const CAPTURE_API = `**/api/v1/o/${ORG}/capture/items`;

/** CSRF, the page images of the viewer, and the inbox address. */
export async function mockCaptureBasics(page: Page): Promise<void> {
  await mockCsrf(page);
  await page.route(`${CAPTURE_API}/*/pages/*`, (r) =>
    r.fulfill({ status: 200, contentType: "image/png", body: Buffer.from(PAGE_PNG) }),
  );
  await page.route(`**/api/v1/o/${ORG}/files/inbound-address`, (r) =>
    r.fulfill({
      json: {
        address: "docs+k7m2p9q4x3vb@in.numo9.ca",
        created_at: "2026-11-01T00:00:00Z",
        previous: null,
      },
    }),
  );
}
