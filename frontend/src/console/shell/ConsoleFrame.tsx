"use client";

/**
 * Platform console frame (U-06-T02): every `/console/*` page renders inside it. It is the route
 * guard — it asks `GET /api/v1/platform/me` first and shows the console only to platform staff
 * with two-factor authentication: anyone else sees the **404 page** (the console doesn't exist for
 * them, nothing leaks), a platform user without 2FA is sent to set it up.
 *
 * The console's navigation lives in the application shell's left sidebar (`consoleNav`, grouped:
 * Overview, Customers, Catalogue, Operations, Compliance) with the areas the person's permissions
 * open; the shell applies the same guard before it draws any chrome, so the 404 page and the
 * two-factor step are plain full pages. On its own (tests, embedded use) the frame still guards
 * and names the console with a slim accent bar, so staff never confuse it with an organisation.
 */
import { BUTTON_BASE, ExplainPanel, type NavIconName } from "@numo9/ui";
import Link from "next/link";
import { createContext, useContext, type ReactNode } from "react";

import {
  defineMessages,
  useFormatMessage,
  type FormatMessage,
  type MessageDescriptor,
} from "@/i18n";

import { useConsoleGuard, type PlatformMe } from "./api";

const messages = defineMessages({
  nav: {
    id: "console.shell.nav",
    defaultMessage: "Platform console",
    description: "Accessible name of the console navigation; also its visible label",
  },
  metrics: { id: "console.shell.metrics", defaultMessage: "Metrics", description: "Console nav" },
  practices: {
    id: "console.shell.practices",
    defaultMessage: "Practices",
    description: "Console nav",
  },
  organisations: {
    id: "console.shell.organisations",
    defaultMessage: "Organisations",
    description: "Console nav",
  },
  packages: {
    id: "console.shell.packages",
    defaultMessage: "Packages and prices",
    description: "Console nav",
  },
  founding: {
    id: "console.shell.founding",
    defaultMessage: "Founding offer",
    description: "Console nav",
  },
  companionApps: {
    id: "console.shell.companionApps",
    defaultMessage: "Companion apps",
    description: "Console nav (W-02-T23): the registry of Numo9-owned apps",
  },
  flags: { id: "console.shell.flags", defaultMessage: "Feature flags", description: "Console nav" },
  leads: {
    id: "console.shell.leads",
    defaultMessage: "Leads",
    description: "Console nav (Q-02-T08): website enquiries",
  },
  taxRates: {
    id: "console.shell.taxRates",
    defaultMessage: "Corporate tax rates",
    description: "Console nav (G-08-T17)",
  },
  jobs: { id: "console.shell.jobs", defaultMessage: "Jobs", description: "Console nav" },
  uat: { id: "console.shell.uat", defaultMessage: "UAT", description: "Console nav (T-02-T04)" },
  support: {
    id: "console.shell.support",
    defaultMessage: "Support",
    description: "Console nav (T-05H-T09): hypercare support queue and SLA dashboard",
  },
  operations: {
    id: "console.shell.operations",
    defaultMessage: "Operations",
    description: "Console nav (S-04-T12): monitoring, alerts, backups",
  },
  translations: {
    id: "console.shell.translations",
    defaultMessage: "Translations",
    description: "Console nav (X-01-T23 translator workbench)",
  },
  payrollEditions: {
    id: "console.shell.payrollEditions",
    defaultMessage: "CRA payroll tables",
    description: "Console nav (N-12-T14)",
  },
  cutover: {
    id: "console.shell.cutover",
    defaultMessage: "Cut-over",
    description: "Console nav (T-05-T02)",
  },
  loading: {
    id: "console.shell.loading",
    defaultMessage: "Opening the console…",
    description: "While the console checks who is signed in",
  },
  notFoundTitle: {
    id: "console.shell.notFoundTitle",
    defaultMessage: "We can't find that page",
    description: "The console's 404 for anyone who isn't platform staff",
  },
  notFoundBody: {
    id: "console.shell.notFoundBody",
    defaultMessage:
      "The address may be mistyped, or the page may have moved. Search for the page or go to Home.",
    description: "Explanation on the console's 404",
  },
  home: { id: "console.shell.home", defaultMessage: "Go to Home", description: "Link Home" },
  twoFactorTitle: {
    id: "console.shell.twoFactorTitle",
    defaultMessage: "Turn on two-factor authentication",
    description: "Console refused: 2FA required",
  },
  twoFactorBody: {
    id: "console.shell.twoFactorBody",
    defaultMessage: "The platform console needs two-factor authentication. It takes a minute.",
    description: "Console refused: 2FA required",
  },
  twoFactorAction: {
    id: "console.shell.twoFactorAction",
    defaultMessage: "Set it up",
    description: "Link to Security settings",
  },
});

export type ConsoleGroup = "overview" | "customers" | "catalogue" | "operations" | "compliance";

interface Area {
  href: string;
  label: MessageDescriptor;
  permission: string;
  group: ConsoleGroup;
}

export const CONSOLE_AREAS: Area[] = [
  {
    href: "/console",
    label: messages.metrics,
    permission: "platform.console.view",
    group: "overview",
  },
  {
    href: "/console/practices",
    label: messages.practices,
    permission: "platform.console.view",
    group: "customers",
  },
  {
    href: "/console/organisations",
    label: messages.organisations,
    permission: "platform.console.view",
    group: "customers",
  },
  {
    href: "/console/founding",
    label: messages.founding,
    permission: "platform.console.view",
    group: "customers",
  },
  {
    href: "/console/leads",
    label: messages.leads,
    permission: "platform.leads.manage",
    group: "customers",
  },
  {
    href: "/console/packages",
    label: messages.packages,
    permission: "platform.catalogue.manage",
    group: "catalogue",
  },
  {
    href: "/console/companion-apps",
    label: messages.companionApps,
    permission: "platform.apps.manage",
    group: "catalogue",
  },
  {
    href: "/console/flags",
    label: messages.flags,
    permission: "platform.flags.manage",
    group: "catalogue",
  },
  {
    href: "/console/tax-rates",
    label: messages.taxRates,
    permission: "platform.tax_rates.manage",
    group: "compliance",
  },
  {
    href: "/console/jobs",
    label: messages.jobs,
    permission: "platform.jobs.view",
    group: "operations",
  },
  {
    href: "/console/operations",
    label: messages.operations,
    permission: "platform.ops.view",
    group: "operations",
  },
  {
    href: "/console/translations",
    label: messages.translations,
    permission: "platform.console.view",
    group: "compliance",
  },
  {
    href: "/console/payroll-editions",
    label: messages.payrollEditions,
    permission: "platform.console.view",
    group: "compliance",
  },
  { href: "/console/uat", label: messages.uat, permission: "uat.test", group: "operations" },
  {
    href: "/console/support",
    label: messages.support,
    permission: "platform.support.view",
    group: "operations",
  },
  {
    href: "/console/cutover",
    label: messages.cutover,
    permission: "platform.console.view",
    group: "operations",
  },
];

const MeContext = createContext<PlatformMe | null>(null);

/** The signed-in platform user (inside `ConsoleFrame`). */
export function usePlatformMe(): PlatformMe | null {
  return useContext(MeContext);
}

export interface ConsoleFrameProps {
  /** The current console path (`/console/organisations`…), for the active nav item. */
  current: string;
  children: ReactNode;
}

export function ConsoleFrame({ current, children }: ConsoleFrameProps) {
  const fm = useFormatMessage();
  const guard = useConsoleGuard();
  const state = guard.state;
  const me = guard.state === "ok" ? guard.me : null;

  if (state === "loading") {
    return <p className="text-sm text-fg-muted">{fm(messages.loading)}</p>;
  }
  if (state === "missing") {
    return (
      <ExplainPanel
        kind="notFound"
        headingLevel={1}
        title={fm(messages.notFoundTitle)}
        body={fm(messages.notFoundBody)}
        actions={[
          <Link
            key="home"
            href="/"
            className={`${BUTTON_BASE} min-h-touch-target border border-border-strong px-4 text-sm`}
          >
            {fm(messages.home)}
          </Link>,
        ]}
      />
    );
  }
  if (state === "two_factor") return <ConsoleTwoFactorStep />;
  return (
    <MeContext.Provider value={me}>
      <div className="flex flex-col gap-4" data-console="" data-console-area={current}>
        {children}
      </div>
    </MeContext.Provider>
  );
}

/** "Turn on two-factor authentication" — the only thing a platform user without 2FA sees. */
export function ConsoleTwoFactorStep() {
  const fm = useFormatMessage();
  return (
    <ExplainPanel
      kind="permission"
      headingLevel={1}
      title={fm(messages.twoFactorTitle)}
      body={fm(messages.twoFactorBody)}
      actions={[
        <Link
          key="2fa"
          href="/account/security"
          className={`${BUTTON_BASE} min-h-touch-target border border-border-strong px-4 text-sm`}
        >
          {fm(messages.twoFactorAction)}
        </Link>,
      ]}
    />
  );
}

export const consoleMessages = messages;

const GROUP_LABELS = defineMessages({
  overview: {
    id: "console.shell.group.overview",
    defaultMessage: "Overview",
    description: "Console sidebar group",
  },
  customers: {
    id: "console.shell.group.customers",
    defaultMessage: "Customers",
    description: "Console sidebar group",
  },
  catalogue: {
    id: "console.shell.group.catalogue",
    defaultMessage: "Catalogue",
    description: "Console sidebar group",
  },
  operations: {
    id: "console.shell.group.operations",
    defaultMessage: "Operations",
    description: "Console sidebar group",
  },
  compliance: {
    id: "console.shell.group.compliance",
    defaultMessage: "Compliance",
    description: "Console sidebar group",
  },
});

const GROUPS: readonly { id: ConsoleGroup; icon: NavIconName }[] = [
  { id: "overview", icon: "reports" },
  { id: "customers", icon: "contacts" },
  { id: "catalogue", icon: "inventory" },
  { id: "operations", icon: "settings" },
  { id: "compliance", icon: "tax" },
];

export interface ConsoleNavSection {
  id: string;
  label: string;
  icon: NavIconName;
  items: { id: string; label: string; href: string; current: boolean }[];
}

/** The console's sidebar: grouped areas the person's permissions open, the current one marked. */
export function consoleNav(
  fm: FormatMessage,
  permissions: readonly string[],
  currentPath: string,
): ConsoleNavSection[] {
  const allowed = new Set(permissions);
  const path = currentPath.replace(/\/+$/, "") || "/console";
  // The catalogue's sub-pages (products, promo codes) belong to "Packages and prices".
  const owner = (href: string) =>
    href === "/console"
      ? path === "/console"
      : path === href ||
        path.startsWith(`${href}/`) ||
        (href === "/console/packages" &&
          (path.startsWith("/console/products") || path.startsWith("/console/promo-codes")));
  return GROUPS.map((group) => ({
    id: `console-${group.id}`,
    label: fm(GROUP_LABELS[group.id]),
    icon: group.icon,
    items: CONSOLE_AREAS.filter(
      (area) => area.group === group.id && allowed.has(area.permission),
    ).map((area) => ({
      id: `console${area.href.replace(/\//g, "-")}`,
      label: fm(area.label),
      href: area.href,
      current: owner(area.href),
    })),
  })).filter((section) => section.items.length > 0);
}
