import type { ReactNode } from "react";

import { SettingsHelpLink } from "@/help/SettingsHelpLink";

import { SettingsNav } from "./SettingsNav";

interface SettingsLayoutProps {
  org: string;
  /** The section shown, e.g. `settings/general`. */
  section: string;
  children: ReactNode;
}

/**
 * Two-column frame of every settings page (A-05-T10, Z-02-T05): the grouped settings navigation
 * on the left (above the content below 768 px) and the section's own screen on the right, kept to a
 * readable width.
 */
export function SettingsLayout({ org, section, children }: Readonly<SettingsLayoutProps>) {
  return (
    <div className="flex flex-col gap-6 md:grid md:grid-cols-[13rem_minmax(0,1fr)] md:items-start lg:grid-cols-[14rem_minmax(0,1fr)] lg:gap-10">
      <SettingsNav org={org} current={section} />
      <div data-settings-section={section} className="min-w-0 max-w-5xl">
        {/* T-04-T14: the page's section of the admin guide. */}
        <SettingsHelpLink section={section} />
        {children}
      </div>
    </div>
  );
}
