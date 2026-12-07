import { describe, expect, expectTypeOf, it, vi } from "vitest";

import { createPublicClient, PublicApiError } from "./publicClient";

/** W-01-T33 — the typed public API client: URLs, path parameters, query, bearer token,
 * automatic Idempotency-Key on POST, problem+json errors, response types from the schema. */
function respond(status: number, body: unknown) {
  return vi.fn<typeof fetch>(
    async () =>
      new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      }),
  );
}

describe("createPublicClient (W-01-T33)", () => {
  it("builds the request and types the answer", async () => {
    const fetcher = respond(200, {
      data: [{ id: "i1", number_display: "101-1" }],
      has_more: false,
      next_cursor: null,
    });
    const api = createPublicClient({
      baseUrl: "https://app.numo9.ca/",
      token: "n9_live_x_y",
      fetcher,
    });
    const page = await api.get("/api/public/v1/invoices", {
      query: { limit: 10, status: undefined },
    });
    expectTypeOf(page.has_more).toEqualTypeOf<boolean>();
    expect(page.data[0]?.number_display).toBe("101-1");
    const [url, init] = fetcher.mock.calls[0] ?? [];
    expect(String(url)).toBe("https://app.numo9.ca/api/public/v1/invoices?limit=10");
    expect((init?.headers as Record<string, string>).Authorization).toBe("Bearer n9_live_x_y");
  });

  it("fills path parameters and adds an Idempotency-Key to POST", async () => {
    const fetcher = respond(201, { id: "c1" });
    const api = createPublicClient({ baseUrl: "", token: "t", fetcher, newKey: () => "key-1" });
    await api.post("/api/public/v1/invoices/{public_id}/approve", { params: { public_id: "a b" } });
    const [url, init] = fetcher.mock.calls[0] ?? [];
    expect(String(url)).toBe("/api/public/v1/invoices/a%20b/approve");
    expect((init?.headers as Record<string, string>)["Idempotency-Key"]).toBe("key-1");
    expect(init?.method).toBe("POST");
  });

  it("throws PublicApiError with the problem", async () => {
    const problem = {
      type: "x",
      title: "Product not in package",
      status: 402,
      detail: "No Payroll.",
      code: "product_not_in_package",
    };
    const api = createPublicClient({ baseUrl: "", token: "t", fetcher: respond(402, problem) });
    const error = await api.get("/api/public/v1/organisation").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(PublicApiError);
    expect((error as PublicApiError).problem?.code).toBe("product_not_in_package");
    expect((error as PublicApiError).status).toBe(402);
  });
});
