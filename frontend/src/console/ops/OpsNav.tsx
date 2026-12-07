"use client";

/** Sub-navigation of the console's Operations pages (S-04-T12, S-05-T09). */
import Link from "next/link";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import { m } from "./messages";

export const OPS_PAGES: { href: string; label: MessageDescriptor }[] = [
  { href: "/console/operations/monitoring", label: m.monitoringTab },
  { href: "/console/operations/backups", label: m.backupsTab },
];

export function OpsNav({ current }: { current: string }) {
  const fm = useFormatMessage();
  return (
    <nav aria-label={fm(m.sections)} className="flex gap-4 border-b border-border">
      {OPS_PAGES.map((page) => {
        const active = current === page.href;
        return (
          <Link
            key={page.href}
            href={page.href}
            aria-current={active ? "page" : undefined}
            className={`-mb-px border-b-2 px-1 pb-2 text-sm font-semibold ${
              active ? "border-fg-link text-fg" : "border-transparent text-fg-muted hover:text-fg"
            }`}
          >
            {fm(page.label)}
          </Link>
        );
      })}
    </nav>
  );
}
