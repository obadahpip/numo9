"use client";

import { cn } from "@numo9/ui";
import Link from "next/link";
import type { ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { portalHref } from "../nav";
import { usePortal } from "../PortalShell";
import { pa } from "./messages";

export type AccountTab = "package" | "notifications";

const TABS = [
  { tab: "package", path: "account", label: pa.tabPackage },
  { tab: "notifications", path: "account/notifications", label: pa.tabNotifications },
] as const;

/** The Account section (O-05-T09, T17): the Numo9 package and the notification settings. */
export function AccountSection({ tab, children }: { tab: AccountTab; children: ReactNode }) {
  const fm = useFormatMessage();
  const { org } = usePortal();
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(pa.title)}</h1>
      <nav aria-label={fm(pa.tabs)}>
        <ul className="flex flex-wrap gap-2">
          {TABS.map((item) => (
            <li key={item.tab}>
              <Link
                href={portalHref(org, item.path)}
                aria-current={item.tab === tab ? "page" : undefined}
                className={cn(
                  "flex min-h-touch-target items-center rounded-full border border-border-strong px-4 text-sm font-medium",
                  item.tab === tab && "bg-surface-inverse text-fg-inverse",
                )}
              >
                {fm(item.label)}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      {children}
    </div>
  );
}
