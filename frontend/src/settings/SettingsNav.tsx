"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import { cn } from "@numo9/ui";

import { defineMessages, useFormatMessage, type MessageDescriptor } from "@/i18n";
import { orgModuleUrl, settingsSections, type OrgModule } from "@/routing/routes";

const messages = defineMessages({
  navLabel: {
    id: "settings.nav.label",
    defaultMessage: "Settings sections",
    description: "Accessible name of the settings navigation (left column of every settings page)",
  },
  groupOrganisation: {
    id: "settings.nav.group.organisation",
    defaultMessage: "Organisation",
    description:
      "Settings navigation group: general, users, notifications, subscription (Z-02-T05)",
  },
  groupAccounting: {
    id: "settings.nav.group.accounting",
    defaultMessage: "Accounting",
    description:
      "Settings navigation group: currencies, lock dates, numbering, templates (Z-02-T05)",
  },
  groupTax: {
    id: "settings.nav.group.tax",
    defaultMessage: "Tax",
    description:
      "Settings navigation group: tax registrations, tax codes, payment route (Z-02-T05)",
  },
  groupConnections: {
    id: "settings.nav.group.connections",
    defaultMessage: "Payments and connections",
    description:
      "Settings navigation group: online payments, email domain, apps, developers (Z-02-T05)",
  },
  groupData: {
    id: "settings.nav.group.data",
    defaultMessage: "Data",
    description: "Settings navigation group: data import and migration (Z-02-T05)",
  },
  groupOther: {
    id: "settings.nav.group.other",
    defaultMessage: "More",
    description: "Settings navigation group for sections not in another group (Z-02-T05)",
  },
});

/**
 * Settings groups (Z-02-T05): sections by what the person is configuring. A section the registry
 * adds without a group here still shows, under "More" — never dropped.
 */
export const SETTINGS_GROUPS: readonly { id: string; label: MessageDescriptor; paths: string[] }[] =
  [
    {
      id: "organisation",
      label: messages.groupOrganisation,
      paths: [
        "settings/general",
        "settings/users-roles",
        "settings/notifications",
        "settings/subscription",
        "settings/package-features",
        "settings/audit-log",
      ],
    },
    {
      id: "accounting",
      label: messages.groupAccounting,
      paths: [
        "settings/currencies",
        "settings/lock-dates",
        "settings/numbering",
        "settings/payment-terms",
        "settings/custom-fields",
        "settings/document-templates",
        "settings/formulas",
      ],
    },
    {
      id: "tax",
      label: messages.groupTax,
      paths: ["settings/registrations", "settings/tax-codes", "settings/tax-payment-route"],
    },
    {
      id: "connections",
      label: messages.groupConnections,
      paths: ["settings/payments", "settings/email-domain", "settings/apps", "settings/developers"],
    },
    { id: "data", label: messages.groupData, paths: ["settings/data/move-to-numo9"] },
  ];

/** The registry's settings sections, grouped (unknown sections last, under "More"). */
export function groupedSettingsSections(): {
  id: string;
  label: MessageDescriptor;
  sections: OrgModule[];
}[] {
  const all = settingsSections();
  const byPath = new Map(all.map((section) => [section.path, section]));
  const used = new Set<string>();
  const groups = SETTINGS_GROUPS.map((group) => ({
    id: group.id,
    label: group.label,
    sections: group.paths.flatMap((path) => {
      const section = byPath.get(path);
      if (!section) return [];
      used.add(path);
      return [section];
    }),
  })).filter((group) => group.sections.length > 0);
  const rest = all.filter((section) => !used.has(section.path));
  if (rest.length) groups.push({ id: "other", label: messages.groupOther, sections: rest });
  return groups;
}

interface SettingsNavProps {
  org: string;
  /** The section shown (`settings/lock-dates`); marked as the current page. */
  current: string;
}

/**
 * Settings navigation (A-05-T10, grouped in Z-02-T05): every settings section as a deep link
 * `/o/:org/settings/<section>`, grouped, the current one marked. A sticky left column from
 * 768 px; above the content as one horizontally scrolling row of chips on phones, scrolled to the
 * current section.
 */
export function SettingsNav({ org, current }: Readonly<SettingsNavProps>) {
  const fm = useFormatMessage();
  const currentLink = useRef<HTMLAnchorElement>(null);
  // Phones: one scrolling row — bring the current section into view (no-op on wide screens).
  useEffect(() => {
    currentLink.current?.scrollIntoView?.({ block: "nearest", inline: "center" });
  }, [current]);
  return (
    <nav
      aria-label={fm(messages.navLabel)}
      data-settings-nav=""
      className="md:sticky md:top-[calc(var(--n9-size-top-nav)+1.5rem)] md:max-h-[calc(100vh-var(--n9-size-top-nav)-3rem)] md:overflow-y-auto md:pe-1"
    >
      <div className="-mx-4 flex gap-1.5 overflow-x-auto px-4 pb-1 md:mx-0 md:flex-col md:gap-5 md:overflow-visible md:px-0 md:pb-0">
        {groupedSettingsSections().map((group) => (
          <div key={group.id} data-settings-group={group.id}>
            <p
              className="mb-1 hidden text-xs font-medium text-fg-subtle md:block md:px-3"
              aria-hidden
            >
              {fm(group.label)}
            </p>
            <ul className="flex gap-1.5 md:flex-col md:gap-0.5">
              {group.sections.map((section) => {
                const isCurrent = section.path === current;
                return (
                  <li key={section.path}>
                    <Link
                      ref={isCurrent ? currentLink : undefined}
                      href={orgModuleUrl(org, section.path)}
                      aria-current={isCurrent ? "page" : undefined}
                      className={cn(
                        "inline-flex min-h-touch-target items-center rounded-md text-sm whitespace-nowrap max-md:border max-md:px-3 md:flex md:min-h-9 md:px-3",
                        isCurrent
                          ? "font-medium text-fg max-md:border-border-strong max-md:bg-surface md:bg-surface md:shadow-elevation-1 md:ring-1 md:ring-border"
                          : "text-fg-muted hover:bg-surface-muted hover:text-fg max-md:border-border",
                      )}
                    >
                      {fm(section.sectionLabel ?? section.label)}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>
    </nav>
  );
}
