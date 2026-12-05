import type { Page } from "@playwright/test";

import { FakeSheetsServer, ORG } from "../src/sheets/fixtures";
import { mockCsrf } from "./auth-helpers";

/** The sheets API (L-01) on the in-memory FakeSheetsServer (same answers and merge rules). */
export async function mockSheets(page: Page, server = new FakeSheetsServer()) {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/sheets/**`, async (route) => {
    const request = route.request();
    let body: unknown;
    try {
      body = request.postData() ? request.postDataJSON() : undefined;
    } catch {
      body = undefined; // a multipart upload (L-04 import)
    }
    const answer = server.handle(request.method(), request.url(), body);
    await route.fulfill({ status: answer.status, json: answer.body });
  });
  return server;
}
