/**
 * Y-01-T30: Sentry.init options (release, environment, sampling, PII switches), the hashed user
 * id and typed API errors reported by code — the SDK itself is mocked.
 */
import * as Application from "expo-application";
import type { ErrorEvent } from "@sentry/react-native";
import * as Sentry from "@sentry/react-native";

import { GatedError } from "@/api";

import {
  beforeSend,
  clearTelemetryUser,
  hashUserId,
  initTelemetry,
  reportError,
  resetTelemetryForTests,
  resolveEnvironment,
  resolveSentryDsn,
  setTelemetryUser,
  telemetryOptions,
} from "..";

jest.mock("@sentry/react-native", () => ({
  init: jest.fn(),
  setUser: jest.fn(),
  captureException: jest.fn(() => "event-1"),
  addBreadcrumb: jest.fn(),
  wrap: jest.fn((c: unknown) => c),
  expoRouterIntegration: jest.fn(() => ({ name: "ExpoRouter" })),
}));

jest.mock("expo-crypto", () => {
  const nodeCrypto = jest.requireActual<typeof import("node:crypto")>("node:crypto");
  return {
    CryptoDigestAlgorithm: { SHA256: "SHA-256" },
    randomUUID: () => nodeCrypto.randomUUID(),
    digestStringAsync: jest.fn(async (_alg: string, data: string) =>
      nodeCrypto.createHash("sha256").update(data).digest("hex"),
    ),
  };
});

const DSN = "https://public@o1.ingest.sentry.io/2";

const app = Application as {
  applicationId: string | null;
  nativeApplicationVersion: string | null;
  nativeBuildVersion: string | null;
};

beforeEach(() => {
  jest.clearAllMocks();
  resetTelemetryForTests();
  app.applicationId = "ca.numo9.app";
  app.nativeApplicationVersion = "1.2.0";
  app.nativeBuildVersion = "42";
});

test("DSN from env, then app config extra; none → telemetry off", () => {
  expect(resolveSentryDsn(DSN, { sentryDsn: "other" })).toBe(DSN);
  expect(resolveSentryDsn("", { sentryDsn: DSN })).toBe(DSN);
  expect(resolveSentryDsn(undefined, {})).toBeNull();
  expect(initTelemetry({ dsn: null })).toBe(false);
  expect(Sentry.init).not.toHaveBeenCalled();
  expect(reportError(new Error("x"))).toBeNull();
});

test("environment = APP_VARIANT", () => {
  expect(resolveEnvironment({ variant: "preview" })).toBe("preview");
  expect(resolveEnvironment({ variant: "development" })).toBe("development");
  expect(resolveEnvironment({})).toBe("production");
});

test("init: release = ca.numo9.app@<version>+<build>, sampling per environment, no PII switches", () => {
  expect(initTelemetry({ dsn: DSN, environment: "production" })).toBe(true);
  expect(Sentry.init).toHaveBeenCalledTimes(1);
  const options = jest.mocked(Sentry.init).mock.calls[0]?.[0];
  expect(options).toMatchObject({
    dsn: DSN,
    enabled: true,
    environment: "production",
    release: "ca.numo9.app@1.2.0+42",
    dist: "42",
    tracesSampleRate: 0.2,
    enableAutoSessionTracking: true,
    sendDefaultPii: false,
    attachScreenshot: false,
    attachViewHierarchy: false,
    replaysSessionSampleRate: 0,
    replaysOnErrorSampleRate: 0,
  });
  expect(options?.beforeSend).toBe(beforeSend);
  // Once only.
  initTelemetry({ dsn: DSN });
  expect(Sentry.init).toHaveBeenCalledTimes(1);
});

test("release left to the SDK where the native values are unknown", () => {
  app.nativeBuildVersion = null;
  const options = telemetryOptions({ dsn: DSN, environment: "preview" });
  expect(options.release).toBeUndefined();
  expect(options.tracesSampleRate).toBe(1);
});

test("user: only the SHA-256 of the id reaches Sentry; name and email scrubbed from text", async () => {
  initTelemetry({ dsn: DSN });
  const hashed = await setTelemetryUser({ id: "u-7", name: "Jane Roe", email: "jane@x.ca" });
  expect(hashed).toBe(await hashUserId("u-7"));
  expect(hashed).toMatch(/^[0-9a-f]{64}$/);
  expect(hashed).not.toContain("u-7");
  expect(Sentry.setUser).toHaveBeenCalledWith({ id: hashed });

  const event: ErrorEvent = { type: undefined, message: "Jane opened the stub" };
  expect(beforeSend(event, {}).message).toBe("[Filtered] opened the stub");

  clearTelemetryUser();
  expect(Sentry.setUser).toHaveBeenLastCalledWith(null);
  expect(beforeSend(event, {}).message).toBe("Jane opened the stub");
});

test("an ApiError is described by status, code and request id — never its message", () => {
  const error = new GatedError(
    {
      status: 402,
      code: "entitlement.feature_not_in_package",
      message: "Pay runs for Jane Roe ($1,250.00) are part of Payroll.",
      reference: "mob-00000000000000ab",
      body: {},
    },
    { product: "payroll", product_name: "Payroll" },
  );
  const event: ErrorEvent = {
    type: undefined,
    exception: { values: [{ type: "GatedError", value: error.message }] },
  };
  const out = beforeSend(event, { originalException: error });
  expect(out.exception?.values?.[0]?.value).toBe(
    "GatedError 402 entitlement.feature_not_in_package",
  );
  expect(out.tags).toEqual({
    "api.status": "402",
    "api.code": "entitlement.feature_not_in_package",
    request_id: "mob-00000000000000ab",
  });
});

test("reportError returns the Sentry event id", () => {
  initTelemetry({ dsn: DSN });
  expect(reportError(new Error("boom"), { screen: "Home" })).toBe("event-1");
  expect(Sentry.captureException).toHaveBeenCalledWith(expect.any(Error), {
    extra: { screen: "Home" },
  });
});

test("app config: Sentry Expo plugin for source maps (upload off without a token), DSN in extra", () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const buildConfig = require("../../../app.config").default as (ctx: {
    config: object;
  }) => import("expo/config").ExpoConfig;
  const previous = {
    token: process.env.SENTRY_AUTH_TOKEN,
    dsn: process.env.EXPO_PUBLIC_SENTRY_DSN,
  };
  process.env.EXPO_PUBLIC_SENTRY_DSN = DSN;
  delete process.env.SENTRY_AUTH_TOKEN;
  try {
    const cfg = buildConfig({ config: {} });
    const plugin = (cfg.plugins ?? []).find(
      (p) => Array.isArray(p) && p[0] === "@sentry/react-native/expo",
    );
    expect(plugin?.[1]).toMatchObject({ disableAutoUpload: true });
    expect(cfg.extra?.sentryDsn).toBe(DSN);
    process.env.SENTRY_AUTH_TOKEN = "t";
    const withToken = (buildConfig({ config: {} }).plugins ?? []).find(
      (p) => Array.isArray(p) && p[0] === "@sentry/react-native/expo",
    );
    expect(withToken?.[1]).toMatchObject({ disableAutoUpload: false });
  } finally {
    if (previous.token === undefined) delete process.env.SENTRY_AUTH_TOKEN;
    else process.env.SENTRY_AUTH_TOKEN = previous.token;
    if (previous.dsn === undefined) delete process.env.EXPO_PUBLIC_SENTRY_DSN;
    else process.env.EXPO_PUBLIC_SENTRY_DSN = previous.dsn;
  }
});
