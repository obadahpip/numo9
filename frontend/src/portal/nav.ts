import type { MessageDescriptor } from "@/i18n";

import { ps } from "./shellMessages";

/** The portal's six navigation items (O-05-T02; never more — card UI note "max 6 nav items"). */
export type PortalSection = "home" | "approvals" | "money" | "documents" | "messages" | "account";

export interface PortalNavItem {
  section: PortalSection;
  label: MessageDescriptor;
}

export const PORTAL_NAV: readonly PortalNavItem[] = [
  { section: "home", label: ps.navHome },
  { section: "approvals", label: ps.navApprovals },
  { section: "money", label: ps.navMoney },
  { section: "documents", label: ps.navDocuments },
  { section: "messages", label: ps.navMessages },
  { section: "account", label: ps.navAccount },
];

export const PORTAL_ROOT = "/portal";

export function portalHref(org: string, section: PortalSection | string = "home"): string {
  return `${PORTAL_ROOT}/${org}/${section}`;
}

/** The section a portal path is in (`/portal/<org>/<section>/…`), `home` by default. */
export function sectionOf(pathname: string): PortalSection {
  const part = pathname.split("/")[3] ?? "home";
  return (PORTAL_NAV.find((item) => item.section === part)?.section ?? "home") as PortalSection;
}
