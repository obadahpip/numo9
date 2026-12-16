/**
 * Y-01-T30: PII scrubbing on realistic Sentry payloads — nothing personal or financial survives,
 * ids support needs (UUIDs, request ids, status codes) do.
 */
import type { Breadcrumb, ErrorEvent, TransactionEvent } from "@sentry/react-native";

import {
  FILTERED,
  isSensitiveKey,
  scrubBreadcrumb,
  scrubEvent,
  scrubString,
  setKnownPii,
  stripUrl,
} from "../scrub";

const ORG = "3f2a9c1e-7b4d-4e8f-9a01-5c6d7e8f9012";
const REQUEST_ID = "mob-1234567890123456";

afterEach(() => setKnownPii([]));

describe("scrubString", () => {
  test.each([
    ["Invoice total $1,017.00 overdue", "Invoice total [amount] overdue"],
    ["Solde : 1 017,00 $", "Solde : [amount]"],
    ["Solde : 1 017,00 $", "Solde : [amount]"],
    ["Petty Cash goes to -$994.17", "Petty Cash goes to [amount]"],
    ["refund ($25.50) issued", "refund [amount] issued"],
    ["paid CAD 25.00 today", "paid [amount] today"],
    ['{"amount":"1250.00","currency":"CAD"}', '{"amount":"[amount]","currency":"CAD"}'],
    ["net 1,017.00 for the period", "net [amount] for the period"],
    ["contact jane.doe+pay@example.co.uk now", "contact [email] now"],
    ["SIN 046 454 286 on file", "SIN [sin] on file"],
    ["SIN 046-454-286", "SIN [sin]"],
    ["sin=046454286", "sin=[sin]"],
    ["call +1 (416) 555-0199", "call [phone]"],
    ["call 416.555.0199 or 4165550199", "call [phone] or [phone]"],
    ["deposit to 00012-003-1234567", "deposit to [number]"],
    ["account 1234567890123", "account [number]"],
    ["card 4111 1111 1111 1111", "card [number]"],
    ["Authorization: Bearer abc.def-ghi_123", "Authorization: Bearer [token]"],
    ["jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.sig_part", "jwt [token]"],
    ['refresh_token: "r-123secret"', 'refresh_token: "[token]"'],
    ["lives at M5V 2T6", "lives at [postal]"],
    [
      "GET https://app.numo9.ca/api/v1/me?email=a@b.ca&token=x#frag failed",
      "GET https://app.numo9.ca/api/v1/me failed",
    ],
  ])("%s", (input, expected) => {
    expect(scrubString(input)).toBe(expected);
  });

  test("keeps ids support needs: UUIDs, request ids, versions, status codes", () => {
    const text = `org ${ORG} request ${REQUEST_ID} HTTP 503 app 1.2.0 build 42 invoice 101-1`;
    expect(scrubString(text)).toBe(text);
  });

  test("known values (the signed-in person's name) are removed wherever they appear", () => {
    setKnownPii(["Obadah Abuodeh", "Obadah", "Abuodeh", "ob@example.com", "Al"]);
    expect(scrubString("Hello Obadah ABUODEH, also obadah; Al stays")).toBe(
      `Hello ${FILTERED}, also ${FILTERED}; Al stays`,
    );
  });
});

test("stripUrl drops query string and fragment and scrubs the path", () => {
  expect(stripUrl(`https://app.numo9.ca/api/v1/o/${ORG}/invoices?search=Acme#x`)).toBe(
    `https://app.numo9.ca/api/v1/o/${ORG}/invoices`,
  );
  expect(stripUrl("/invitations/jane@example.com?code=1")).toBe("/invitations/[email]");
});

test.each([
  ["email", true],
  ["firstName", true],
  ["customer_name", true],
  ["name", true],
  ["netPay", true],
  ["grossAmount", true],
  ["bankAccount", true],
  ["account_number", true],
  ["sin", true],
  ["postalCode", true],
  ["accessToken", true],
  ["productName", false],
  ["status_code", false],
  ["accountId", false],
  ["business_id", false],
  ["method", false],
  ["screen", false],
])("isSensitiveKey(%s) = %s", (key, expected) => {
  expect(isSensitiveKey(key)).toBe(expected);
});

describe("scrubEvent", () => {
  const event: ErrorEvent = {
    type: undefined,
    event_id: "e1",
    message: "Payment of $1,250.00 to jane@example.com failed",
    server_name: "Obadah's iPhone",
    user: { id: "a1b2", email: "jane@example.com", username: "jane", ip_address: "10.0.0.1" },
    request: {
      url: `https://app.numo9.ca/api/v1/o/${ORG}/bills?supplier=Acme&amount=10`,
      query_string: "supplier=Acme&amount=10",
      cookies: { session: "s" },
      headers: { Authorization: "Bearer abc", "X-Request-ID": REQUEST_ID },
      data: { amount: "1250.00", memo: "SIN 046 454 286", lines: [{ total: "10.00", qty: 2 }] },
    },
    exception: {
      values: [
        {
          type: "TypeError",
          value: "Cannot read property 'amount' of undefined (jane@example.com)",
          stacktrace: {
            frames: [
              {
                filename: "app:///index.bundle",
                function: "renderBill",
                lineno: 10,
                vars: { email: "jane@example.com" },
              },
            ],
          },
        },
      ],
    },
    breadcrumbs: [
      {
        category: "fetch",
        type: "http",
        data: {
          method: "GET",
          url: "https://app.numo9.ca/api/v1/me?email=a@b.ca",
          status_code: 200,
        },
      },
      { category: "console", message: "employee Jane Roe net pay 2,345.67 SIN 046454286" },
      { category: "navigation", data: { from: "/invoices?search=Roe", to: "/invoices/7" } },
    ],
    extra: { employee: { firstName: "Jane", lastName: "Roe", id: 7 }, screen: "PayStub" },
    tags: { route: "/pay/stubs", note: "call 416-555-0199" },
    contexts: {
      device: { name: "Obadah's iPhone", model: "iPhone16,1", family: "iOS" },
      os: { name: "iOS", version: "18.2" },
      app: { app_version: "1.2.0", app_build: "42" },
      form: { email: "jane@example.com", status: "draft" },
    },
  };

  // Free-text names match no pattern: the signed-in person's name is registered at sign-in
  // (setTelemetryUser); other names only go out where code logs them as text (don't).
  setKnownPii(["Jane Roe", "Jane", "Roe"]);
  const out = scrubEvent(event);
  setKnownPii([]);
  const json = JSON.stringify(out);

  test("no PII anywhere in the payload", () => {
    for (const secret of [
      "jane@example.com",
      "1,250.00",
      "1250.00",
      "046 454 286",
      "046454286",
      "2,345.67",
      "Acme",
      "416-555-0199",
      "Obadah",
      "Bearer abc",
      "10.0.0.1",
      '"Jane"',
      "Roe",
      "supplier=",
      "session",
    ]) {
      expect(json).not.toContain(secret);
    }
  });

  test("user reduced to the (hashed) id; device name and server name dropped", () => {
    expect(out.user).toEqual({ id: "a1b2" });
    expect(out.server_name).toBeUndefined();
    expect(out.contexts?.device).toEqual({ model: "iPhone16,1", family: "iOS" });
    expect(out.contexts?.os).toEqual({ name: "iOS", version: "18.2" });
  });

  test("request: URL without query, no cookies, bodies scrubbed, ids kept", () => {
    expect(out.request?.url).toBe(`https://app.numo9.ca/api/v1/o/${ORG}/bills`);
    expect(out.request?.query_string).toBeUndefined();
    expect(out.request?.cookies).toBeUndefined();
    expect(out.request?.headers).toEqual({ Authorization: FILTERED, "X-Request-ID": REQUEST_ID });
    expect(out.request?.data).toEqual({
      amount: FILTERED,
      memo: "SIN [sin]",
      lines: [{ total: FILTERED, qty: 2 }],
    });
  });

  test("exception value scrubbed, stack frame vars dropped, function names kept", () => {
    const value = out.exception?.values?.[0];
    expect(value?.value).toBe("Cannot read property 'amount' of undefined ([email])");
    expect(value?.stacktrace?.frames?.[0]).toEqual({
      filename: "app:///index.bundle",
      function: "renderBill",
      lineno: 10,
    });
  });

  test("breadcrumbs: URLs stripped, console text scrubbed", () => {
    expect(out.breadcrumbs?.[0]?.data).toEqual({
      method: "GET",
      url: "https://app.numo9.ca/api/v1/me",
      status_code: 200,
    });
    expect(out.breadcrumbs?.[2]?.data).toEqual({ from: "/invoices", to: "/invoices/7" });
    expect(out.extra).toEqual({
      employee: { firstName: FILTERED, lastName: FILTERED, id: 7 },
      screen: "PayStub",
    });
    expect(out.contexts?.form).toEqual({ email: FILTERED, status: "draft" });
  });

  test("the input event is not mutated", () => {
    expect(event.message).toContain("jane@example.com");
  });
});

test("transactions: span descriptions and http data lose query strings", () => {
  const tx: TransactionEvent = {
    type: "transaction",
    transaction: "/invoices/[id]",
    spans: [
      {
        span_id: "1",
        trace_id: "t",
        start_timestamp: 0,
        description: "GET https://app.numo9.ca/api/v1/o/x/invoices?search=jane@example.com",
        data: {
          "http.query": "search=jane",
          url: "https://app.numo9.ca/a?b=c",
          "http.method": "GET",
        },
      },
    ],
  };
  const out = scrubEvent(tx);
  expect(out.spans?.[0]?.description).toBe("GET https://app.numo9.ca/api/v1/o/x/invoices");
  expect(out.spans?.[0]?.data).toEqual({ url: "https://app.numo9.ca/a", "http.method": "GET" });
});

test("scrubBreadcrumb on a touch breadcrumb keeps the component path", () => {
  const crumb: Breadcrumb = {
    category: "touch",
    message: "Touch event within element: Button",
    data: { path: [{ name: "Button", label: "Approve $1,250.00" }] },
  };
  expect(scrubBreadcrumb(crumb)).toEqual({
    category: "touch",
    message: "Touch event within element: Button",
    data: { path: [{ label: "Approve [amount]", name: "Button" }] },
  });
});
