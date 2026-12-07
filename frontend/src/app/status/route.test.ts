// @vitest-environment node
import { NextRequest } from "next/server";

import { GET } from "./route";

/** Q-04-T12 — the app's "System status" link: /status → the status page. */
describe("/status (Q-04-T12)", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("redirects to the configured status page", () => {
    vi.stubEnv("NUMO9_STATUS_URL", "https://status.numo9.ca");
    const response = GET(new NextRequest("https://app.numo9.ca/status"));
    expect(response.status).toBe(302);
    expect(response.headers.get("location")).toBe("https://status.numo9.ca/");
  });

  it("without one (or a non-https one) opens the contact page — never a dead end", () => {
    vi.stubEnv("NUMO9_STATUS_URL", "http://status.numo9.ca");
    const response = GET(new NextRequest("https://app.numo9.ca/status"));
    expect(response.headers.get("location")).toBe("https://app.numo9.ca/en/contact");
  });
});
