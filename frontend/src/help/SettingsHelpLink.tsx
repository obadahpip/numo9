"use client";

/**
 * Deep link from a settings page to its section of the organisation admin guide (T-04-T14).
 * The anchors are the guide's explicit `{ #id }` section ids, so they survive heading edits;
 * `SettingsHelpLink.test.tsx` checks every one exists in the guides index.
 */
import { useFormatMessage } from "@/i18n";

import { m } from "./messages";
import { docsUrl } from "./search";

const ADMIN = "guides/organisation-admin/";

/** Settings section (route under `/o/:org/`) → guide section. */
export const SETTINGS_HELP: Readonly<Record<string, string>> = {
  "settings/general": `${ADMIN}#general`,
  "settings/payment-terms": `${ADMIN}#general`,
  "settings/registrations": `${ADMIN}#registrations`,
  "settings/lock-dates": `${ADMIN}#lock-dates`,
  "settings/users-roles": `${ADMIN}#users-roles`,
  "settings/email-domain": `${ADMIN}#email-domain`,
  "settings/notifications": `${ADMIN}#notifications`,
  "settings/subscription": `${ADMIN}#subscription`,
  "settings/currencies": "user-guide/currencies-and-exchange-rates/",
  "settings/payments": "user-guide/accept-online-payments/",
  "settings/tax-payment-route": "user-guide/pay-your-taxes/",
  "settings/developers": "api/reference/",
  "settings/apps": `${ADMIN}#numo9-apps`, // W-02 Numo9 apps (detail pages too: settings/apps/…)
};

export function helpPathFor(section: string): string | undefined {
  const exact = SETTINGS_HELP[section];
  if (exact) return exact;
  const parent = Object.keys(SETTINGS_HELP).find((key) => section.startsWith(`${key}/`));
  return parent ? SETTINGS_HELP[parent] : undefined;
}

export function SettingsHelpLink({ section }: { section: string }) {
  const fm = useFormatMessage();
  const path = helpPathFor(section);
  if (!path) return null;
  return (
    <p className="mb-3 flex justify-end text-sm">
      <a
        href={docsUrl(path)}
        target="_blank"
        rel="noopener noreferrer"
        className="underline underline-offset-2"
        data-help-link={path}
      >
        {fm(m.settingsLink)}
        <span className="sr-only"> {fm(m.newTab)}</span>
      </a>
    </p>
  );
}
