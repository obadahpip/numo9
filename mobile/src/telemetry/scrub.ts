/**
 * Y-01-T30: PII scrubbing for everything the app sends to Sentry (errors, transactions,
 * breadcrumbs). Pure functions, no SDK import, so the rules are unit-tested on realistic events.
 *
 * What never leaves the phone:
 *   - money: "$1,017.00", "1 017,00 $", "CAD 25", API decimal strings "1250.00"     → [amount]
 *   - email addresses                                                                  → [email]
 *   - phone numbers (North American, any punctuation)                                  → [phone]
 *   - SIN: 9 digits with or without spaces / dashes                                    → [sin]
 *   - bank / card numbers: transit-institution-account, any run of 7–19 digits         → [number]
 *   - Canadian postal codes                                                            → [postal]
 *   - tokens: "Bearer …", JWTs, `token=` / `password=` style pairs                     → [token]
 *   - query strings and fragments of every URL (request, breadcrumbs, spans, text)
 *   - values under sensitive keys (`email`, `firstName`, `amount`, `sin`, `bankAccount`…)
 *   - exact values registered with `setKnownPii` (the signed-in person's name and email)
 *   - the user: only the hashed id is kept (no email, username, IP address)
 *   - the device name ("Obadah's iPhone") and the server name
 *
 * Record ids are kept on purpose (UUIDs, `mob-…` request ids): they are not personal data and
 * they let support find the request behind a crash.
 */
import type { Breadcrumb, Event } from "@sentry/react-native";

export const FILTERED = "[Filtered]";

type Json = unknown;
type Rule = readonly [RegExp, string];

// Prefix group `(^|[^\w])` instead of a look-behind: digits inside an identifier are left alone.
const RULES: readonly Rule[] = [
  // Query strings and fragments of absolute and relative URLs inside free text.
  [/((?:https?:\/\/|\/)[^\s?#"'<>]*)[?#][^\s"'<>]*/g, "$1"],
  [/\b(Bearer|Token|Basic)\s+[A-Za-z0-9._~+/=-]+/gi, "$1 [token]"],
  [/\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*/g, "[token]"],
  [
    /\b(access_token|refresh_token|id_token|token|password|passcode|secret|api_key|apikey|otp|signature)(["']?\s*[=:]\s*["']?)[^\s&"',}]+/gi,
    "$1$2[token]",
  ],
  [/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, "[email]"],
  // Money with a currency sign: $1,017.00 · -$5 · CA$12.50 · ($994.17) · 1 017,00 $ · CAD 25.
  [/\(?-?(?:CA|US|C)?\$\s?-?\d{1,3}(?:[,   ]\d{3})*(?:[.,]\d{1,2})?\)?/g, "[amount]"],
  [/-?\d{1,3}(?:[   .]\d{3})*(?:,\d{1,2})?[   ]?\$/g, "[amount]"],
  [/\b(?:CAD|USD|EUR|GBP)[  ]?-?\d[\d,]*(?:\.\d{1,2})?/g, "[amount]"],
  [/(^|[^\w.])-?\d[\d,]*(?:\.\d{1,2})?[  ](?:CAD|USD|EUR|GBP)\b/g, "$1[amount]"],
  // Canadian bank account: transit (5) - institution (3) - account (5–12).
  [/(^|[^\w])\d{5}[\s-]\d{3}[\s-]\d{5,12}(?!\w)/g, "$1[number]"],
  // Phone: +1 (416) 555-1234 · 416.555.1234 · 4165551234.
  [/(^|[^\w+])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\w)/g, "$1[phone]"],
  // SIN: 9 digits, grouped 3-3-3 with spaces or dashes, or not at all.
  [/(^|[^\w])\d{3}[\s-]?\d{3}[\s-]?\d{3}(?![\w-])/g, "$1[sin]"],
  // Other account / card numbers: any remaining run of 7–19 digits (spaces allowed for cards).
  [/(^|[^\w])\d{4}(?:[\s-]?\d{4}){2,3}(?:[\s-]?\d{1,3})?(?!\w)/g, "$1[number]"],
  [/(^|[^\w])\d{7,19}(?!\w)/g, "$1[number]"],
  // Plain amounts as the API sends them ("1250.00", "-994.17", "1,017.00").
  [/(^|[^\w.,])-?\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?(?![\w.])/g, "$1[amount]"],
  [/(^|[^\w.])-?\d+\.\d{2}(?![\w.])/g, "$1[amount]"],
  [/\b[ABCEGHJ-NPRSTVXY]\d[ABCEGHJ-NPRSTV-Z][ -]?\d[ABCEGHJ-NPRSTV-Z]\d\b/gi, "[postal]"],
];

/** Ids kept verbatim (not personal data, needed by support): UUIDs and mobile request ids. */
const KEEP =
  /\b(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|mob-[0-9a-f]{16})\b/gi;

let knownPii: string[] = [];

/**
 * Exact strings to remove wherever they appear (case-insensitive), e.g. the signed-in person's
 * name and email — names can't be recognised by a pattern. Values shorter than 3 characters are
 * ignored (they would blank ordinary words).
 */
export function setKnownPii(values: readonly (string | null | undefined)[]): void {
  knownPii = values
    .filter((v): v is string => typeof v === "string")
    .map((v) => v.trim())
    .filter((v) => v.length >= 3)
    .sort((a, b) => b.length - a.length);
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** Scrub one free-text string (messages, exception values, URLs). */
export function scrubString(input: string): string {
  const kept: string[] = [];
  let text = input.replace(KEEP, (match) => {
    kept.push(match);
    return `\u0000${kept.length - 1}\u0000`;
  });
  for (const [pattern, replacement] of RULES) text = text.replace(pattern, replacement);
  for (const value of knownPii) {
    text = text.replace(new RegExp(escapeRegExp(value), "gi"), FILTERED);
  }
  return text.replace(/\u0000(\d+)\u0000/g, (_, index: string) => kept[Number(index)] ?? "");
}

/** A URL without query string or fragment, its path scrubbed (`/invites/a@b.ca` → `[email]`). */
export function stripUrl(url: string): string {
  const cut = url.search(/[?#]/);
  return scrubString(cut === -1 ? url : url.slice(0, cut));
}

const SENSITIVE_WORDS = new Set([
  "email",
  "emails",
  "phone",
  "telephone",
  "sin",
  "ssn",
  "nas",
  "amount",
  "amounts",
  "total",
  "totals",
  "subtotal",
  "balance",
  "salary",
  "wage",
  "wages",
  "gross",
  "net",
  "bank",
  "iban",
  "swift",
  "transit",
  "institution",
  "password",
  "passcode",
  "secret",
  "token",
  "tokens",
  "authorization",
  "cookie",
  "cookies",
  "address",
  "street",
  "postal",
  "postcode",
  "birth",
  "birthday",
  "birthdate",
  "dob",
  "card",
  "pin",
  "otp",
  "signature",
]);

/** `name` is sensitive alone or after these words (firstName, customer_name…), not `productName`. */
const NAME_OWNERS = new Set([
  "first",
  "last",
  "full",
  "given",
  "family",
  "middle",
  "display",
  "legal",
  "contact",
  "customer",
  "supplier",
  "employee",
  "payee",
  "user",
  "person",
  "org",
  "organisation",
  "organization",
  "company",
  "business",
]);

function keyWords(key: string): string[] {
  return key
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter(Boolean);
}

/** Does a field of this name hold personal or financial data? */
export function isSensitiveKey(key: string): boolean {
  const words = keyWords(key);
  if (words.some((w) => SENSITIVE_WORDS.has(w))) return true;
  if (words.length === 1 && (words[0] === "name" || words[0] === "username")) return true;
  const i = words.indexOf("name");
  if (i > 0 && NAME_OWNERS.has(words[i - 1] ?? "")) return true;
  if (words.includes("account") && (words.includes("number") || words.includes("no"))) {
    return true;
  }
  return false;
}

const MAX_DEPTH = 8;

/** Query strings and fragments are dropped wherever the SDK puts them on their own. */
const DROPPED_KEYS = new Set(["query_string", "http.query", "http.fragment", "cookies"]);

/** Scrub any JSON-like value: strings by pattern, fields by key, recursively. */
export function scrubValue(value: Json, depth = 0): Json {
  if (typeof value === "string") return scrubString(value);
  if (value === null || typeof value !== "object") return value;
  if (depth >= MAX_DEPTH) return FILTERED;
  if (Array.isArray(value)) return value.map((item) => scrubValue(item, depth + 1));
  const out: Record<string, Json> = {};
  for (const [key, entry] of Object.entries(value as Record<string, Json>)) {
    if (DROPPED_KEYS.has(key)) continue;
    if (/url$/i.test(key) && typeof entry === "string") out[key] = stripUrl(entry);
    else if (isSensitiveKey(key) && entry !== null && entry !== undefined) out[key] = FILTERED;
    else out[key] = scrubValue(entry, depth + 1);
  }
  return out;
}

const URL_DATA_KEYS = ["url", "from", "to", "http.url"];

/** Scrub a breadcrumb (console, fetch/xhr, navigation, touch). */
export function scrubBreadcrumb(breadcrumb: Breadcrumb): Breadcrumb {
  const out: Breadcrumb = { ...breadcrumb };
  if (typeof out.message === "string") out.message = scrubString(out.message);
  if (out.data) {
    const data = scrubValue(out.data) as Record<string, Json>;
    for (const key of URL_DATA_KEYS) {
      const entry = out.data[key];
      if (typeof entry === "string") data[key] = stripUrl(entry);
    }
    // Touch breadcrumbs: `path[].name` is the component's name (code, not a person) — kept.
    const path: unknown = out.data.path;
    if (out.category === "touch" && Array.isArray(path)) {
      data.path = path.map((element: unknown) => {
        if (!element || typeof element !== "object") return scrubValue(element);
        const { name, ...rest } = element as Record<string, unknown>;
        return { ...(scrubValue(rest) as Record<string, unknown>), ...(name ? { name } : {}) };
      });
    }
    out.data = data;
  }
  return out;
}

/** Contexts the SDK fills with technical facts (OS, app version, trace ids): kept as they are. */
const TECHNICAL_CONTEXTS = new Set([
  "os",
  "app",
  "runtime",
  "trace",
  "culture",
  "device",
  "react_native_context",
  "expo",
  "expo_updates",
  "otel",
]);

/** Scrub an error or transaction event in place of what Sentry would send. */
export function scrubEvent<T extends Event>(event: T): T {
  const out: T = { ...event };
  if (typeof out.message === "string") out.message = scrubString(out.message);
  if (out.logentry) {
    out.logentry = {
      ...out.logentry,
      ...(out.logentry.message ? { message: scrubString(out.logentry.message) } : {}),
      ...(out.logentry.params ? { params: scrubValue(out.logentry.params) as unknown[] } : {}),
    };
  }
  if (typeof out.transaction === "string") out.transaction = stripUrl(out.transaction);
  if (out.exception?.values) {
    out.exception = {
      ...out.exception,
      values: out.exception.values.map((ex) => ({
        ...ex,
        ...(typeof ex.value === "string" ? { value: scrubString(ex.value) } : {}),
        ...(ex.stacktrace?.frames
          ? {
              stacktrace: {
                ...ex.stacktrace,
                frames: ex.stacktrace.frames.map(({ vars: _vars, ...frame }) => frame),
              },
            }
          : {}),
      })),
    };
  }
  if (out.request) {
    const { query_string: _query, cookies: _cookies, data, headers, url, ...request } = out.request;
    out.request = {
      ...request,
      ...(typeof url === "string" ? { url: stripUrl(url) } : {}),
      ...(data !== undefined ? { data: scrubValue(data) } : {}),
      ...(headers ? { headers: scrubValue(headers) as Record<string, string> } : {}),
    };
  }
  if (out.user) {
    out.user = out.user.id !== undefined ? { id: out.user.id } : {};
  }
  delete out.server_name;
  if (out.breadcrumbs) out.breadcrumbs = out.breadcrumbs.map(scrubBreadcrumb);
  if (out.extra) out.extra = scrubValue(out.extra) as Record<string, unknown>;
  if (out.tags) out.tags = scrubValue(out.tags) as NonNullable<Event["tags"]>;
  if (out.contexts) {
    const contexts: Record<string, unknown> = {};
    for (const [name, context] of Object.entries(out.contexts)) {
      if (!TECHNICAL_CONTEXTS.has(name)) contexts[name] = scrubValue(context);
      else if (name === "device" && context && typeof context === "object") {
        const { name: _deviceName, ...device } = context as Record<string, unknown>;
        contexts[name] = device;
      } else contexts[name] = context;
    }
    out.contexts = contexts as NonNullable<Event["contexts"]>;
  }
  if (out.spans) {
    out.spans = out.spans.map((span) => ({
      ...span,
      ...(typeof span.description === "string"
        ? { description: scrubString(span.description) }
        : {}),
      ...(span.data ? { data: scrubValue(span.data) as typeof span.data } : {}),
    }));
  }
  return out;
}
