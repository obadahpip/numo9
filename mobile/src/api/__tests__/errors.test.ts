// Y-01-T13: each HTTP status becomes the right typed error (MSW, bodies as the backend sends).
import {
  ApiError,
  ConflictError,
  GatedError,
  NotFoundError,
  parseRetryAfter,
  PermissionError,
  RateLimitedError,
  RetryableError,
  UnauthenticatedError,
  unwrap,
  ValidationError,
  type Schema,
} from "@/api";
import { createTestApiClient, fakeTokens } from "@/test/api";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";

const ORG = "6f1c2b0e-5d4a-4c3b-9a8e-7f6d5c4b3a21";
const ME: Schema<"Me"> = { email: "ava@example.ca", name: "Ava Tremblay" };
const INVOICES = apiUrl("/api/v1/o/:org/invoices");

/** Answer every call of `url` with the next response of the list (the last one repeats). */
function respond(method: "get" | "patch", url: string, ...responses: (() => Response)[]) {
  const seen: Request[] = [];
  server.use(
    http[method](url, ({ request }) => {
      seen.push(request.clone());
      const next = responses[Math.min(seen.length - 1, responses.length - 1)]!;
      return next();
    }),
  );
  return seen;
}

async function failure(call: Promise<unknown>): Promise<ApiError> {
  try {
    await call;
  } catch (error) {
    if (error instanceof ApiError) return error;
    throw error;
  }
  throw new Error("expected the call to fail");
}

const listInvoices = (api = createTestApiClient()) =>
  unwrap(api.GET("/api/v1/o/{org}/invoices", { params: { path: { org: ORG } } }));

test("200: unwrap returns the typed data", async () => {
  respond("get", apiUrl("/api/v1/me"), () => HttpResponse.json(ME));
  const me = await unwrap(createTestApiClient().GET("/api/v1/me"));
  expect(me.name).toBe("Ava Tremblay");
});

test("400 field errors → ValidationError with form paths and whole-form errors", async () => {
  respond("patch", apiUrl("/api/v1/me"), () =>
    HttpResponse.json(
      {
        locale: ['"xx" is not a valid choice.'],
        lines: [{}, { amount: ["Enter a valid amount."], tax_code: ["Unknown tax code."] }],
        non_field_errors: ["The invoice date is in a locked period."],
      },
      { status: 400, headers: { "X-Request-ID": "mob-0123456789abcdef" } },
    ),
  );
  const error = await failure(
    unwrap(createTestApiClient().PATCH("/api/v1/me", { body: { locale: "en-ca" } })),
  );
  expect(error).toBeInstanceOf(ValidationError);
  const validation = error as ValidationError;
  expect(validation.fieldErrors).toEqual({
    locale: ['"xx" is not a valid choice.'],
    "lines.1.amount": ["Enter a valid amount."],
    "lines.1.tax_code": ["Unknown tax code."],
  });
  expect(validation.formErrors).toEqual(["The invoice date is in a locked period."]);
  expect(validation.reference).toBe("mob-0123456789abcdef");
});

test("400 request-level {detail, code} → ValidationError with a form error and the code", async () => {
  respond("get", INVOICES, () =>
    HttpResponse.json(
      { detail: "The organisation in the URL and the header differ.", code: "org.mismatch" },
      { status: 400 },
    ),
  );
  const error = (await failure(listInvoices())) as ValidationError;
  expect(error).toBeInstanceOf(ValidationError);
  expect(error.code).toBe("org.mismatch");
  expect(error.formErrors).toEqual(["The organisation in the URL and the header differ."]);
  expect(error.fieldErrors).toEqual({});
});

test("401 → one refresh, the call is retried with the new token (same body, same key)", async () => {
  const seen = respond(
    "patch",
    apiUrl("/api/v1/me"),
    () => HttpResponse.json({ detail: "Expired", code: "not_authenticated" }, { status: 401 }),
    () => HttpResponse.json(ME),
  );
  const tokens = fakeTokens("old", "new");
  const api = createTestApiClient({ tokens });

  const me = await unwrap(api.PATCH("/api/v1/me", { body: { locale: "fr-ca" } }));

  expect(me.name).toBe("Ava Tremblay");
  expect(tokens.refresh).toHaveBeenCalledTimes(1);
  expect(tokens.onAuthFailure).not.toHaveBeenCalled();
  expect(seen.map((r) => r.headers.get("authorization"))).toEqual(["Bearer old", "Bearer new"]);
  const keys = seen.map((r) => r.headers.get("idempotency-key"));
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
  expect(await seen[1]!.json()).toEqual({ locale: "fr-ca" });
});

test("401 again after the refresh → onAuthFailure (logout) and UnauthenticatedError", async () => {
  const seen = respond("get", apiUrl("/api/v1/me"), () =>
    HttpResponse.json({ detail: "Invalid token", code: "not_authenticated" }, { status: 401 }),
  );
  const tokens = fakeTokens("old", "new");

  const error = await failure(unwrap(createTestApiClient({ tokens }).GET("/api/v1/me")));

  expect(error).toBeInstanceOf(UnauthenticatedError);
  expect(error.code).toBe("not_authenticated");
  expect(tokens.refresh).toHaveBeenCalledTimes(1);
  expect(tokens.onAuthFailure).toHaveBeenCalledTimes(1);
  expect(seen).toHaveLength(2);
});

test("401 and the refresh fails → no retry, onAuthFailure", async () => {
  const seen = respond("get", apiUrl("/api/v1/me"), () =>
    HttpResponse.json({ detail: "Expired", code: "not_authenticated" }, { status: 401 }),
  );
  const tokens = fakeTokens("old", null);

  const error = await failure(unwrap(createTestApiClient({ tokens }).GET("/api/v1/me")));

  expect(error).toBeInstanceOf(UnauthenticatedError);
  expect(seen).toHaveLength(1);
  expect(tokens.onAuthFailure).toHaveBeenCalledTimes(1);
});

test("concurrent 401s share one refresh", async () => {
  server.use(
    http.get(apiUrl("/api/v1/me"), ({ request }) =>
      request.headers.get("authorization") === "Bearer new"
        ? HttpResponse.json(ME)
        : HttpResponse.json({ detail: "Expired", code: "not_authenticated" }, { status: 401 }),
    ),
  );
  const tokens = fakeTokens("old", "new");
  tokens.refresh.mockImplementation(
    () => new Promise((resolve) => setTimeout(() => resolve("new"), 20)),
  );
  const api = createTestApiClient({ tokens });

  const results = await Promise.all([1, 2, 3].map(() => unwrap(api.GET("/api/v1/me"))));

  expect(results.map((me) => me.name)).toEqual(["Ava Tremblay", "Ava Tremblay", "Ava Tremblay"]);
  expect(tokens.refresh).toHaveBeenCalledTimes(1);
});

test("402 feature not in package → GatedError naming the product and packages", async () => {
  respond("get", INVOICES, () =>
    HttpResponse.json(
      {
        code: "entitlement.feature_not_in_package",
        detail: "Invoices are part of Accounting.",
        feature: "accounting.sales_invoices.read",
        product: "accounting",
        product_name: "Accounting",
        packages: [{ code: "complete", name: "Complete" }],
      },
      { status: 402 },
    ),
  );
  const error = (await failure(listInvoices())) as GatedError;
  expect(error).toBeInstanceOf(GatedError);
  expect(error.kind).toBe("feature");
  expect(error.product).toBe("accounting");
  expect(error.productName).toBe("Accounting");
  expect(error.feature).toBe("accounting.sales_invoices.read");
  expect(error.packages).toEqual([{ code: "complete", name: "Complete" }]);
  expect(error.message).toBe("Invoices are part of Accounting.");
});

test("402 organisation read-only → GatedError kind read_only with reason and since", async () => {
  respond("patch", apiUrl("/api/v1/me"), () =>
    HttpResponse.json(
      {
        code: "entitlement.organisation_read_only",
        detail: "This organisation is read-only.",
        reason: "payment_failed",
        since: "2026-11-20T05:00:00+00:00",
      },
      { status: 402 },
    ),
  );
  const error = (await failure(
    unwrap(createTestApiClient().PATCH("/api/v1/me", { body: {} })),
  )) as GatedError;
  expect(error).toBeInstanceOf(GatedError);
  expect(error.kind).toBe("read_only");
  expect(error.product).toBeNull();
  expect(error.readOnlyReason).toBe("payment_failed");
  expect(error.since).toBe("2026-11-20T05:00:00+00:00");
});

test("403 → PermissionError with the reason code and the explain payload", async () => {
  const explain = { permission: "sales.invoice.view", granted_by: ["Owner"] };
  respond("get", INVOICES, () =>
    HttpResponse.json(
      { code: "permission.denied", detail: "You can't view invoices.", explain },
      { status: 403 },
    ),
  );
  const error = (await failure(listInvoices())) as PermissionError;
  expect(error).toBeInstanceOf(PermissionError);
  expect(error.reason).toBe("permission.denied");
  expect(error.explain).toEqual(explain);
});

test("404 → NotFoundError", async () => {
  respond("get", INVOICES, () =>
    HttpResponse.json({ detail: "Not found.", code: "not_found" }, { status: 404 }),
  );
  const error = await failure(listInvoices());
  expect(error).toBeInstanceOf(NotFoundError);
  expect(error.status).toBe(404);
});

test("409 → ConflictError carrying the latest server state and ETag", async () => {
  respond("get", INVOICES, () =>
    HttpResponse.json(
      {
        code: "sales.invoice.stale",
        detail: "Someone else saved this invoice: reload it to see their changes.",
        version: 7,
      },
      { status: 409, headers: { ETag: '"v7"' } },
    ),
  );
  const error = (await failure(listInvoices())) as ConflictError;
  expect(error).toBeInstanceOf(ConflictError);
  expect(error.code).toBe("sales.invoice.stale");
  expect(error.latest).toEqual({ version: 7 });
  expect(error.etag).toBe('"v7"');
});

test("429 → waits Retry-After and retries; success reaches the caller", async () => {
  const seen = respond(
    "get",
    apiUrl("/api/v1/me"),
    () =>
      HttpResponse.json(
        { detail: "Slow down.", code: "request.rate_limited" },
        { status: 429, headers: { "Retry-After": "2" } },
      ),
    () => HttpResponse.json(ME),
  );
  const sleep = jest.fn(async () => undefined);

  const me = await unwrap(createTestApiClient({ sleep }).GET("/api/v1/me"));

  expect(me.email).toBe("ava@example.ca");
  expect(sleep).toHaveBeenCalledWith(2000);
  expect(seen).toHaveLength(2);
  expect(seen[1]!.headers.get("x-request-id")).toBe(seen[0]!.headers.get("x-request-id"));
});

test("429 without Retry-After → exponential backoff, then RateLimitedError", async () => {
  const seen = respond("get", apiUrl("/api/v1/me"), () =>
    HttpResponse.json({ detail: "Slow down.", code: "request.rate_limited" }, { status: 429 }),
  );
  const sleep = jest.fn(async () => undefined);

  const error = await failure(unwrap(createTestApiClient({ sleep }).GET("/api/v1/me")));

  expect(error).toBeInstanceOf(RateLimitedError);
  expect(error).toBeInstanceOf(RetryableError);
  expect(sleep.mock.calls).toEqual([[1000], [2000]]);
  expect(seen).toHaveLength(3);
});

test("429 asking for a longer wait than allowed → no retry, retryAfterMs for the caller", async () => {
  const seen = respond("get", apiUrl("/api/v1/me"), () =>
    HttpResponse.json(
      { detail: "Slow down.", code: "request.rate_limited" },
      { status: 429, headers: { "Retry-After": "120" } },
    ),
  );
  const sleep = jest.fn(async () => undefined);

  const error = (await failure(
    unwrap(createTestApiClient({ sleep }).GET("/api/v1/me")),
  )) as RateLimitedError;

  expect(error.retryAfterMs).toBe(120_000);
  expect(sleep).not.toHaveBeenCalled();
  expect(seen).toHaveLength(1);
});

test("5xx → RetryableError, not retried by the client; reference = the request id", async () => {
  const seen = respond("get", INVOICES, () => new HttpResponse("Bad gateway", { status: 502 }));
  const error = (await failure(listInvoices())) as RetryableError;
  expect(error).toBeInstanceOf(RetryableError);
  expect(error.status).toBe(502);
  expect(error.message).toBe("Bad gateway");
  expect(seen).toHaveLength(1);
  expect(error.reference).toBe(seen[0]!.headers.get("x-request-id"));
  expect(error.reference).toMatch(/^mob-[0-9a-f]{16}$/);
});

test("network failure → RetryableError status 0 with the request id as reference", async () => {
  server.use(http.get(apiUrl("/api/v1/me"), () => HttpResponse.error()));
  const error = (await failure(
    unwrap(createTestApiClient({ newRequestId: () => "mob-feedfacecafebeef" }).GET("/api/v1/me")),
  )) as RetryableError;
  expect(error).toBeInstanceOf(RetryableError);
  expect(error.status).toBe(0);
  expect(error.code).toBe("network");
  expect(error.reference).toBe("mob-feedfacecafebeef");
});

test("Retry-After parsing: seconds, HTTP date, junk", () => {
  const now = Date.parse("2026-12-16T10:00:00Z");
  expect(parseRetryAfter("3", now)).toBe(3000);
  expect(parseRetryAfter("Wed, 16 Dec 2026 10:00:05 GMT", now)).toBe(5000);
  expect(parseRetryAfter("soon", now)).toBeNull();
  expect(parseRetryAfter(null, now)).toBeNull();
});
