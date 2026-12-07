/** Fixtures of the client portal tests (O-05): Maple & Pine Supply Co., owner Ana Ruiz. */
import { vi } from "vitest";

import type { PortalOrganisation, PortalSession } from "./api";

export const ORG = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";
export const BIRCH = "0b1c2d3e-4f50-4617-8899-aabbccddeeff";

export const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

export function session(overrides: Partial<PortalSession> = {}): PortalSession {
  return {
    organisation: {
      id: ORG,
      name: "Maple & Pine Supply Co.",
      status: "active",
      time_zone: "America/Toronto",
      locale: "en-ca",
    },
    person: { id: "p1", name: "Ana Ruiz", role: "owner", role_label: "Owner" },
    practices: [{ id: "lk", name: "Lakeview CPA" }],
    view_as: null,
    ...overrides,
  };
}

export const ORGS: PortalOrganisation[] = [
  { id: BIRCH, name: "Birch Dental", status: "active", role: "admin", role_label: "Admin" },
  {
    id: ORG,
    name: "Maple & Pine Supply Co.",
    status: "active",
    role: "owner",
    role_label: "Owner",
  },
];

/** Answer `fetch` from a `"METHOD url" → () => Response` map; anything else is a 500. */
export function mockFetch(answers: Record<string, () => Response>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.includes("/auth/csrf")) return json({ csrfToken: "tok" });
    const method = (init?.method ?? "GET").toUpperCase();
    const answer = answers[`${method} ${url}`] ?? answers[`${method} ${url.split("?")[0]}`];
    return answer ? answer() : json({ detail: "unexpected " + method + " " + url }, 500);
  });
}
