/**
 * Client for the client portal API (O-05): `/api/v1/o/:org/portal/…` and
 * `/api/v1/me/portal-organisations`. Every call resolves (never throws on an HTTP error): screens
 * branch on `status`; a person without portal access to the organisation gets 404.
 */
import { apiRequest } from "@/auth/client";
import type { MiniCalendarData } from "@/deadlines/api";
import type { PortalTaxData } from "@/tax/payments/PortalTaxPayments";

export const PORTAL_ORGS_URL = "/api/v1/me/portal-organisations";

export const portalUrl = (org: string, path: string) => `/api/v1/o/${org}/portal/${path}`;

export interface PortalOrganisation {
  id: string;
  name: string;
  status: string;
  role: string;
  role_label: string;
}

export interface PortalSession {
  organisation: { id: string; name: string; status: string; time_zone: string; locale: string };
  person: {
    id: string;
    name: string;
    role: string | null;
    role_label: string | null;
    /** The person's language (en-ca / fr-ca, O-05-T18). */
    locale?: string;
  };
  practices: { id: string; name: string }[];
  state: PortalState;
  view_as: { practice: string | null; read_only: boolean } | null;
}

export interface PortalState {
  mode: "full" | "read_only" | "none" | string;
  reason: string;
  since: string | null;
  package: string | null;
  package_name: string | null;
  status: string | null;
  trial_ends_at: string | null;
  trial_days_left: number | null;
  grace_until: string | null;
}

/** The 402 body of a feature outside the package (U-01-T05). */
export interface GateBody {
  code?: string;
  feature?: string;
  product?: string;
  product_name?: string;
  packages?: { code: string; name: string }[];
}

export function isGate(status: number, body: unknown): body is GateBody {
  return (
    status === 402 &&
    typeof body === "object" &&
    body !== null &&
    (body as GateBody).code === "entitlement.feature_not_in_package"
  );
}

export interface FeedItem {
  kind: string;
  source: string;
  id: string;
  title: string;
  subtitle: string;
  action: string;
  href: string;
  priority: number;
  amount: string | null;
  due_date: string | null;
  overdue: boolean;
  can_act: boolean;
  blocked: string | null;
  [extra: string]: unknown;
}

export interface Kpi {
  key: "cash" | "owed_to_you" | "to_pay" | "next_deadline";
  state: "available" | "gated" | "forbidden";
  amount?: string;
  overdue?: string;
  count?: number;
  href?: string | null;
  deadline?: {
    id: string;
    type: string;
    label: string;
    due_date: string;
    status: string;
    amount: string | null;
  } | null;
  product?: string;
  product_name?: string;
  packages?: { code: string; name: string }[];
}

export interface PortalHome {
  as_of: string;
  feed: { items: FeedItem[]; count: number; actionable: number };
  kpis: Kpi[];
  calendar: MiniCalendarData | null;
  counts: { approvals: number; messages?: number };
}

export interface PortalInvoiceRow {
  id: string;
  number: string;
  original_number: string;
  revision: number;
  revised: boolean;
  superseded: { revision: number; number: string; superseded_at: string | null }[];
  customer: string;
  date: string | null;
  due_date: string | null;
  total: string | null;
  amount_due: string | null;
  currency: string;
  status: string;
  status_label: string;
  can_share_link: boolean;
}

export interface PortalInvoiceVersion {
  id: string;
  revision: number;
  number: string;
  current: boolean;
  superseded: boolean;
  current_number: string;
  replaced_by: string | null;
  superseded_at: string | null;
  reason: string;
  issued_on: string | null;
  customer: string;
  due_date: string | null;
  currency: string;
  lines: {
    description: string;
    quantity: string;
    unit: string | null;
    tax_code: string;
    amount: string | null;
  }[];
  subtotal: string | null;
  taxes: { name: string; amount: string | null }[];
  total: string | null;
  tax_total: string | null;
  revisions: { revision: number; number: string; current: boolean }[];
  note: string;
}

export interface PortalTaxes extends PortalTaxData {
  may_approve: boolean;
  may_pay: boolean;
}

export interface PortalLoan {
  id: string;
  label: string;
  direction: string;
  currency: string;
  balance: string;
  rate: string;
  next_date: string | null;
  next_payment: string | null;
  maturity: string | null;
  interest_ytd: string;
  interest_paid_ytd: string;
  href: string;
}

export interface PortalLoans {
  as_of: string;
  year_start: string;
  loans: PortalLoan[];
  report_href: string;
}

export interface MatrixProduct {
  code: string;
  name: string;
  kind: string;
  included: boolean;
  read_only: boolean;
  packages: { code: string; name: string }[];
  features: { key: string; description: string; included: boolean }[];
}

export interface PortalAccount {
  entitlements: {
    mode: string;
    reason: string;
    since: string | null;
    package: string | null;
    package_name: string | null;
    status: string | null;
    founding: boolean;
    products: string[];
    read_products: string[];
    trial_ends_at: string | null;
    trial_days_left: number | null;
    grace_until: string | null;
  };
  product_names: Record<string, string>;
  subscription: {
    status: string;
    package: { code: string; name: string } | null;
    interval: string;
    amount_cents: number | null;
    current_period_end: string | null;
    cancel_at_period_end: boolean;
    payment_method_type: string;
    grace_until: string | null;
    paying: boolean;
  } | null;
  pending_change: {
    package: { code: string; name: string };
    interval: string;
    effective_at: string;
  } | null;
  invoices: {
    id: string;
    number: string;
    status: string;
    issued_at: string | null;
    total_cents: number;
    currency: string;
    pdf_url: string;
    hosted_url: string;
  }[];
  billing_available: boolean;
  founding: { slot: number } | null;
  matrix: MatrixProduct[];
  compare_href: string;
}

export interface ThreadRow {
  id: string;
  subject: string;
  organisation: { id: string; name: string };
  practice: { id: string; name: string } | null;
  last_message_at: string | null;
  last_message: { author: string; excerpt: string } | null;
  unread: number;
}

export interface ThreadMessage {
  id: string;
  author: { id: string; name: string; side: "organisation" | "practice" };
  body: string;
  created_at: string;
  attachments: { id: string; name: string; size: number; mime: string }[];
}

export interface ThreadDetail extends ThreadRow {
  messages: ThreadMessage[];
}

export interface ApprovalItem {
  kind: string;
  id: string;
  title: string;
  subtitle: string;
  amount: string;
  date: string | null;
  url: string;
  submitted_at: string | null;
  can_approve: boolean;
  blocked: string | null;
  limit: string | null;
  can_reject: boolean;
  portal: boolean;
  sign?: boolean;
}

export interface PortalLetter {
  id: string;
  version: number;
  status: string;
  status_label: string;
  language: string;
  text: string;
  sha256: string;
  document: string | null;
  sent_at: string | null;
  signed_at: string | null;
  signer: { name: string; email: string } | null;
  signer_ip: string | null;
  signer_user_agent: string;
  consent_text: string;
  certificate: string | null;
  certificate_sha256: string;
  consent: string;
  engagement: { id: string; number: string; title: string; status: string; practice: string };
  may_sign?: boolean;
}

export interface PortalPreference {
  event_type: string;
  label: string;
  in_app: boolean;
  email: boolean;
}

export interface ApiFailure {
  detail?: string;
  code?: string;
  [key: string]: unknown;
}

export const portalApi = {
  organisations: () => apiRequest<PortalOrganisation[]>(PORTAL_ORGS_URL),
  session: (org: string) => apiRequest<PortalSession>(portalUrl(org, "session")),
  home: (org: string) => apiRequest<PortalHome>(portalUrl(org, "home")),
  invoices: (org: string) =>
    apiRequest<{ invoices: PortalInvoiceRow[] }>(portalUrl(org, "invoices")),
  invoice: (org: string, id: string, revision?: number) =>
    apiRequest<PortalInvoiceVersion>(
      portalUrl(org, `invoices/${id}`) + (revision === undefined ? "" : `?revision=${revision}`),
    ),
  taxes: (org: string) => apiRequest<PortalTaxes>(portalUrl(org, "taxes")),
  loans: (org: string) => apiRequest<PortalLoans>(portalUrl(org, "loans")),
  account: (org: string) => apiRequest<PortalAccount>(portalUrl(org, "account")),
  threads: (org: string) =>
    apiRequest<{ threads: ThreadRow[]; unread: number; practices: { id: string; name: string }[] }>(
      portalUrl(org, "threads"),
    ),
  thread: (org: string, id: string) => apiRequest<ThreadDetail>(portalUrl(org, `threads/${id}`)),
  startThread: (org: string, body: { subject: string; body: string; attachments: string[] }) =>
    apiRequest<ThreadDetail & Record<string, unknown>>(portalUrl(org, "threads"), {
      method: "POST",
      body,
    }),
  post: (org: string, id: string, body: { body: string; attachments: string[] }) =>
    apiRequest<ThreadMessage & Record<string, unknown>>(portalUrl(org, `threads/${id}/messages`), {
      method: "POST",
      body,
    }),
  approvals: (org: string) =>
    apiRequest<{ results: ApprovalItem[]; counts: { total: number; can_approve: number } }>(
      portalUrl(org, "approvals"),
    ),
  decide: (org: string, kind: string, id: string, action: "approve" | "reject", reason = "") =>
    apiRequest<{ status?: string; detail?: string; code?: string }>(
      portalUrl(org, `approvals/${kind}/${id}/${action}`),
      { method: "POST", body: { reason } },
    ),
  signatures: (org: string) =>
    apiRequest<{ pending: PortalLetter[]; signed: PortalLetter[]; may_sign: boolean }>(
      portalUrl(org, "signatures"),
    ),
  signature: (org: string, id: string) =>
    apiRequest<PortalLetter>(portalUrl(org, `signatures/${id}`)),
  sign: (org: string, id: string, body: { consent: boolean; typed_name: string }) =>
    apiRequest<PortalLetter & { detail?: string; code?: string }>(
      portalUrl(org, `signatures/${id}/sign`),
      { method: "POST", body },
    ),
  viewAsStart: (org: string) =>
    apiRequest<PortalSession>(portalUrl(org, "view-as"), { method: "POST" }),
  viewAsStop: (org: string) =>
    apiRequest<Record<string, never>>(portalUrl(org, "view-as"), { method: "DELETE" }),
  preferences: (org: string) =>
    apiRequest<{ preferences: PortalPreference[] }>(portalUrl(org, "notifications")),
  setPreference: (org: string, body: { event_type: string; in_app?: boolean; email?: boolean }) =>
    apiRequest<PortalPreference>(portalUrl(org, "notifications"), { method: "PUT", body }),
  language: (org: string, locale: "en-ca" | "fr-ca") =>
    apiRequest<{ locale: string }>(portalUrl(org, "language"), { method: "PUT", body: { locale } }),
  /** A new P-02 pay link of the invoice (its URL is answered once). */
  payLink: (org: string, id: string) =>
    apiRequest<{ url?: string; detail?: string }>(
      `/api/v1/o/${org}/invoices/${id}/online-payments/links`,
      { method: "POST", body: {} },
    ),
};

/** The first readable message of a refusal body, if any. */
export function failureText(body: unknown): string | undefined {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as ApiFailure).detail;
    if (typeof detail === "string" && detail) return detail;
  }
  return undefined;
}
