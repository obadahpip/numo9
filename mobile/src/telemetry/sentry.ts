/**
 * Y-01-T30: Sentry React Native — errors, performance and release health, with every event,
 * transaction and breadcrumb scrubbed of PII (./scrub.ts) before it leaves the phone.
 *
 *   initTelemetry();                          // once, at module scope of app/_layout.tsx
 *   await setTelemetryUser({ id, name, email }); // after sign-in: hashed id only
 *   clearTelemetryUser();                     // on sign-out
 *   const eventId = reportError(error, { screen: "InvoiceDetail" });
 *
 * - DSN: EXPO_PUBLIC_SENTRY_DSN → app config `extra.sentryDsn`; none → telemetry is off
 *   (local development, tests) and every call here is a no-op.
 * - release: `currentReleaseName()` (src/config/release.ts, `ca.numo9.app@<version>+<build>`),
 *   the SDK's own default written down — never anything else (docs/mobile/versioning.md).
 * - environment: APP_VARIANT (`development` / `preview` / `production`).
 */
import * as Application from "expo-application";
import Constants from "expo-constants";
import * as Crypto from "expo-crypto";
import * as Sentry from "@sentry/react-native";

import { ApiError } from "@/api";
import { currentReleaseName } from "@/config/release";

import { scrubBreadcrumb, scrubEvent, scrubString, setKnownPii } from "./scrub";

type EventHint = Parameters<NonNullable<Sentry.ReactNativeOptions["beforeSend"]>>[1];

export type TelemetryEnvironment = "development" | "preview" | "production";

/** Share of sessions traced for performance, per environment. */
export const TRACES_SAMPLE_RATES: Record<TelemetryEnvironment, number> = {
  development: 0,
  preview: 1,
  production: 0.2,
};

interface Extra {
  variant?: unknown;
  sentryDsn?: unknown;
}

function nonEmpty(value: unknown): string | null {
  return typeof value === "string" && value.trim() !== "" ? value.trim() : null;
}

/** The DSN: EXPO_PUBLIC_SENTRY_DSN (inlined by Metro) → app config `extra.sentryDsn` → null. */
export function resolveSentryDsn(
  env: string | undefined = process.env.EXPO_PUBLIC_SENTRY_DSN,
  extra: Extra | undefined = Constants.expoConfig?.extra as Extra | undefined,
): string | null {
  return nonEmpty(env) ?? nonEmpty(extra?.sentryDsn);
}

/** APP_VARIANT as copied into app config `extra.variant` (app.config.ts). */
export function resolveEnvironment(
  extra: Extra | undefined = Constants.expoConfig?.extra as Extra | undefined,
): TelemetryEnvironment {
  return extra?.variant === "development" || extra?.variant === "preview"
    ? extra.variant
    : "production";
}

/** For ApiErrors only the status, code and request id are sent: their message is user text. */
function describeApiError(event: Sentry.ErrorEvent, error: ApiError): Sentry.ErrorEvent {
  const value = `${error.name} ${error.status}${error.code ? ` ${error.code}` : ""}`;
  return {
    ...event,
    tags: {
      ...event.tags,
      "api.status": String(error.status),
      ...(error.code ? { "api.code": error.code } : {}),
      ...(error.reference ? { request_id: error.reference } : {}),
    },
    exception: event.exception?.values
      ? {
          ...event.exception,
          values: event.exception.values.map((ex, index, all) =>
            index === all.length - 1 ? { ...ex, value } : ex,
          ),
        }
      : event.exception,
  };
}

/** `beforeSend`: typed API errors described by code, then everything scrubbed. */
export function beforeSend(event: Sentry.ErrorEvent, hint: EventHint): Sentry.ErrorEvent {
  const original = hint.originalException;
  return scrubEvent(original instanceof ApiError ? describeApiError(event, original) : event);
}

export function beforeSendTransaction(event: Sentry.TransactionEvent): Sentry.TransactionEvent {
  return scrubEvent(event);
}

export function beforeBreadcrumb(breadcrumb: Sentry.Breadcrumb): Sentry.Breadcrumb | null {
  return scrubBreadcrumb(breadcrumb);
}

export interface TelemetryOptions {
  dsn?: string | null;
  environment?: TelemetryEnvironment;
  tracesSampleRate?: number;
  /** Extra integrations (tests); the Expo Router integration is always added. */
  integrations?: Sentry.ReactNativeOptions["integrations"];
}

let enabled = false;

/** The `Sentry.init` options (exported so tests check the PII-related switches). */
export function telemetryOptions(options: TelemetryOptions = {}): Sentry.ReactNativeOptions {
  const dsn = options.dsn === undefined ? resolveSentryDsn() : options.dsn;
  const environment = options.environment ?? resolveEnvironment();
  const release = currentReleaseName();
  return {
    dsn: dsn ?? undefined,
    enabled: Boolean(dsn),
    environment,
    ...(release ? { release, dist: Application.nativeBuildVersion ?? undefined } : {}),
    tracesSampleRate: options.tracesSampleRate ?? TRACES_SAMPLE_RATES[environment],
    enableAutoSessionTracking: true,
    // No PII by default: no IP address, no request bodies, no screenshots or view hierarchy
    // (they show amounts and names), no session replay.
    sendDefaultPii: false,
    attachScreenshot: false,
    attachViewHierarchy: false,
    replaysSessionSampleRate: 0,
    replaysOnErrorSampleRate: 0,
    maxBreadcrumbs: 50,
    integrations: options.integrations ?? [Sentry.expoRouterIntegration()],
    beforeSend,
    beforeSendTransaction,
    beforeBreadcrumb,
  };
}

/** Start Sentry once. Returns false (and does nothing) without a DSN. */
export function initTelemetry(options: TelemetryOptions = {}): boolean {
  if (enabled) return true;
  const config = telemetryOptions(options);
  if (!config.dsn) return false;
  Sentry.init(config);
  enabled = true;
  return true;
}

/** Test hook: forget that Sentry was started. */
export function resetTelemetryForTests(): void {
  enabled = false;
  setKnownPii([]);
}

/** SHA-256 of the user id (hex) — the only user field Sentry receives. */
export async function hashUserId(id: string): Promise<string> {
  return Crypto.digestStringAsync(Crypto.CryptoDigestAlgorithm.SHA256, `numo9:${id}`);
}

export interface TelemetryUser {
  id: string;
  /** Never sent: removed from every event wherever it appears (names match no pattern). */
  name?: string | null;
  email?: string | null;
}

/** After sign-in: Sentry gets the hashed id; the name and email are scrubbed from all text. */
export async function setTelemetryUser(user: TelemetryUser): Promise<string> {
  const names = (user.name ?? "").split(/\s+/);
  setKnownPii([user.name, user.email, ...names]);
  const hashed = await hashUserId(user.id);
  if (enabled) Sentry.setUser({ id: hashed });
  return hashed;
}

/** On sign-out. */
export function clearTelemetryUser(): void {
  setKnownPii([]);
  if (enabled) Sentry.setUser(null);
}

/**
 * Report a caught error (error boundary, failed card). Returns the Sentry event id, or null when
 * telemetry is off. `context` values are scrubbed like everything else.
 */
export function reportError(error: unknown, context: Record<string, unknown> = {}): string | null {
  if (!enabled) return null;
  return Sentry.captureException(error, { extra: context });
}

/** Breadcrumb from app code (scrubbed by beforeBreadcrumb as well). */
export function addTelemetryBreadcrumb(category: string, message: string): void {
  if (enabled) Sentry.addBreadcrumb({ category, message: scrubString(message), level: "info" });
}

/** Wrap the root component (touch breadcrumbs, profiler) — the SDK's `Sentry.wrap`. */
export const wrapRoot = Sentry.wrap;
