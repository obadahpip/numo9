// Y-01-T28: links into the app — one parser for every source:
//
//   numo9://org/<org>/<kind>/<id>                 the app scheme (push `link`, other apps)
//   https://app.numo9.ca/org/<org>/<kind>/<id>    universal / App Links (Needs-you deep_link)
//   https://app.numo9.ca/o/<org>/purchases/bills/<id>, …/sales/invoices/<id>, …
//                                                 the web app's addresses (emails, notification
//                                                 `link`s) — the same records open in the app
//
// Every record link becomes the app route "/org/<org>/<kind>/<id>" (app/org/[orgId]/[kind]/[id]),
// which checks the organisation (asks "Switch to <Org>?" first) and opens the record's screen.
import Constants from "expo-constants";

import type { Experience } from "@/shell/prefs";

/** The kinds the backend's Needs-you links use, plus the employee records. */
export const LINK_KINDS = [
  "bills",
  "expense-claims",
  "tax-payments",
  "invoices",
  "capture",
  "pay-stubs",
  "slips",
  "leave",
] as const;
export type LinkKind = (typeof LINK_KINDS)[number];

export interface RecordLink {
  orgId: string;
  kind: LinkKind;
  id: string;
}

/** Web domains whose links open in the app (Associated Domains / App Links, app.config.ts). */
export const LINK_HOSTS = ["app.numo9.ca", "staging.numo9.ca"] as const;

/** App route of each kind's record screen (placeholders until the feature lands — README). */
const RECORD_ROUTES: Record<LinkKind, (id: string) => string> = {
  bills: (id) => `/bills/${id}`,
  "expense-claims": (id) => `/expense-claims/${id}`,
  "tax-payments": (id) => `/tax-payments/${id}`,
  invoices: (id) => `/invoices/${id}`,
  capture: (id) => `/captures/${id}`,
  "pay-stubs": (id) => `/pay-stubs/${id}`,
  slips: (id) => `/slips/${id}`,
  leave: (id) => `/leave/${id}`,
};

const EMPLOYEE_KINDS: ReadonlySet<LinkKind> = new Set(["pay-stubs", "slips", "leave"]);

/** Web app paths → kinds (frontend/src/app/o/[org]/…). */
const WEB_PATHS: readonly [RegExp, LinkKind][] = [
  [/^purchases\/bills\/([^/]+)/, "bills"],
  [/^purchases\/expense-claims\/([^/]+)/, "expense-claims"],
  [/^purchases\/capture\/([^/]+)/, "capture"],
  [/^tax\/payments\/([^/]+)/, "tax-payments"],
  [/^sales\/invoices\/([^/]+)/, "invoices"],
];

const ID = /^[0-9A-Za-z][0-9A-Za-z-]{0,63}$/;

export function isLinkKind(value: unknown): value is LinkKind {
  return typeof value === "string" && (LINK_KINDS as readonly string[]).includes(value);
}

export function isLinkId(value: unknown): value is string {
  return typeof value === "string" && ID.test(value);
}

function linkHosts(): string[] {
  const extra = Constants.expoConfig?.extra as { linkHost?: unknown } | undefined;
  const configured = typeof extra?.linkHost === "string" ? [extra.linkHost] : [];
  return [...LINK_HOSTS, ...configured];
}

/** The path of a link (scheme and allowed host removed), or null for a foreign link. */
export function linkPathOf(input: string): string | null {
  const raw = input.trim();
  if (raw.startsWith("/")) return raw;
  const scheme = /^numo9:\/\/\/?(.*)$/i.exec(raw);
  if (scheme) return `/${scheme[1] ?? ""}`;
  try {
    const url = new URL(raw);
    if (url.protocol !== "https:" || !linkHosts().includes(url.hostname)) return null;
    return url.pathname + url.search;
  } catch {
    return null;
  }
}

/** A record link from any supported form, else null. */
export function parseRecordLink(input: string | null | undefined): RecordLink | null {
  if (!input) return null;
  const path = linkPathOf(input);
  if (path === null) return null;
  const clean = path.split(/[?#]/)[0]?.replace(/\/+$/, "") ?? "";
  const app = /^\/org\/([^/]+)\/([^/]+)\/([^/]+)$/.exec(clean);
  if (app) {
    const [, orgId, kind, id] = app;
    return isLinkId(orgId) && isLinkKind(kind) && isLinkId(id) ? { orgId, kind, id } : null;
  }
  const web = /^\/o\/([^/]+)\/(.+)$/.exec(clean);
  if (web) {
    const [, orgId, rest] = web;
    if (!isLinkId(orgId) || !rest) return null;
    for (const [pattern, kind] of WEB_PATHS) {
      const match = pattern.exec(rest);
      if (match && isLinkId(match[1])) return { orgId, kind, id: match[1] };
    }
  }
  return null;
}

/** The app route that resolves a record link: "/org/<org>/<kind>/<id>". */
export function linkRoute({ orgId, kind, id }: RecordLink): string {
  return `/org/${orgId}/${kind}/${id}`;
}

/** The screen of the record ("/bills/<id>"…). */
export function recordRoute(kind: LinkKind, id: string): string {
  return RECORD_ROUTES[kind](id);
}

/** The experience a record belongs to (pay stubs, slips, leave → employee). */
export function linkExperience(kind: LinkKind): Experience {
  return EMPLOYEE_KINDS.has(kind) ? "employee" : "owner";
}
