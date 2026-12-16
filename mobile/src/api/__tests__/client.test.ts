// Y-01-T12: typed client — headers on every request, base URL, typed /api/v1/me.
import { clientHeaderValue, newRequestId, resolveApiBaseUrl, type Schema } from "@/api";
import { createTestApiClient, fakeTokens } from "@/test/api";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";

const ORG = "6f1c2b0e-5d4a-4c3b-9a8e-7f6d5c4b3a21";
const OTHER_ORG = "0a1b2c3d-4e5f-4061-8728-394a5b6c7d8e";
const ME: Schema<"Me"> = { email: "ava@example.ca", name: "Ava Tremblay", locale: "fr-ca" };

function capture(method: "get" | "post" | "patch" | "delete", path: string, body: unknown = {}) {
  const seen: Request[] = [];
  server.use(
    http[method](apiUrl(path), ({ request }) => {
      seen.push(request);
      return HttpResponse.json(body as Record<string, unknown>);
    }),
  );
  return seen;
}

test("GET /api/v1/me is typed and sends bearer, client, request id and org headers", async () => {
  const seen = capture("get", "/api/v1/me", ME);
  const api = createTestApiClient({ activeOrg: () => ORG });

  const { data } = await api.GET("/api/v1/me");

  const name: string | undefined = data?.name; // typed from the generated schema
  expect(name).toBe("Ava Tremblay");
  const headers = seen[0]!.headers;
  expect(headers.get("authorization")).toBe("Bearer access-1");
  expect(headers.get("x-client")).toBe("numo9-mobile/1.0.0 (ios 18.0)");
  expect(headers.get("x-request-id")).toMatch(/^mob-[0-9a-f]{16}$/);
  expect(headers.get("x-numo9-org")).toBe(ORG);
  expect(headers.get("idempotency-key")).toBeNull(); // reads carry none
});

test("the path is type-checked against the OpenAPI document", () => {
  const api = createTestApiClient();
  // A path the backend does not have is a type error (checked by tsc; never called).
  // @ts-expect-error -- "/api/v1/not-an-endpoint" is not in paths
  const unknownPath = () => api.GET("/api/v1/not-an-endpoint");
  expect(typeof unknownPath).toBe("function");
});

test("writes get an Idempotency-Key; a key set by the caller (write queue) is kept", async () => {
  const seen = capture("patch", "/api/v1/me", ME);
  const api = createTestApiClient({ newIdempotencyKey: () => "key-generated" });

  await api.PATCH("/api/v1/me", { body: { locale: "en-ca" } });
  await api.PATCH("/api/v1/me", {
    body: { locale: "en-ca" },
    headers: { "Idempotency-Key": "job-42" },
  });

  expect(seen.map((r) => r.headers.get("idempotency-key"))).toEqual(["key-generated", "job-42"]);
});

test("X-Numo9-Org agrees with an organisation in the URL, or is left out", async () => {
  const seen = capture("get", "/api/v1/o/:org/invoices", { results: [] });
  const api = createTestApiClient({ activeOrg: () => ORG });

  await api.GET("/api/v1/o/{org}/invoices", { params: { path: { org: ORG } } });
  await api.GET("/api/v1/o/{org}/invoices", { params: { path: { org: OTHER_ORG } } });

  expect(seen.map((r) => r.headers.get("x-numo9-org"))).toEqual([ORG, null]);
});

test("Y-02-T33: an organisation the caller names on a header-scoped URL is kept", async () => {
  const seen = capture("get", "/api/v1/me/employee", {});
  const api = createTestApiClient({ activeOrg: () => ORG });

  // The active organisation is ORG; a queued upload of OTHER_ORG names its own.
  await api.GET("/api/v1/me/employee", { params: { header: { "X-Numo9-Org": OTHER_ORG } } });
  await api.GET("/api/v1/me/employee", { params: { header: { "X-Numo9-Org": ORG } } });

  expect(seen.map((r) => r.headers.get("x-numo9-org"))).toEqual([OTHER_ORG, ORG]);
});

test("signed out: no Authorization header and no organisation", async () => {
  const seen = capture("get", "/api/v1/me", ME);
  const api = createTestApiClient({ tokens: fakeTokens(null, null) });

  await api.GET("/api/v1/me");

  expect(seen[0]!.headers.get("authorization")).toBeNull();
  expect(seen[0]!.headers.get("x-numo9-org")).toBeNull();
});

test("base URL: env, then app config extra, then the variant default; no trailing slash", () => {
  expect(resolveApiBaseUrl("https://api.example.test/", { apiBaseUrl: "https://x" })).toBe(
    "https://api.example.test",
  );
  expect(resolveApiBaseUrl("", { apiBaseUrl: "https://staging.example.test" })).toBe(
    "https://staging.example.test",
  );
  expect(resolveApiBaseUrl(undefined, { variant: "development", apiBaseUrl: null })).toBe(
    "http://localhost:8000",
  );
  expect(resolveApiBaseUrl(undefined, { variant: "preview" })).toBe("https://staging.numo9.ca");
  expect(resolveApiBaseUrl(undefined, undefined)).toBe("https://app.numo9.ca");
});

test("X-Client and request id formats", () => {
  expect(clientHeaderValue("1.2.3", "android 35")).toBe("numo9-mobile/1.2.3 (android 35)");
  expect(clientHeaderValue(null, "ios 18.2")).toBe("numo9-mobile/0.0.0 (ios 18.2)");
  expect(clientHeaderValue()).toMatch(/^numo9-mobile\/\S+ \((ios|android) .+\)$/);
  expect(newRequestId()).toMatch(/^mob-[0-9a-f]{16}$/);
  expect(newRequestId()).not.toBe(newRequestId());
});
