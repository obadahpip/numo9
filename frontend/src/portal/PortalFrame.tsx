"use client";

import type { ReactNode } from "react";

import { PortalShell } from "./PortalShell";

/**
 * The shell as the route group mounts it (client boundary): later tasks add the state banners
 * (O-05-T15) and the "view as client" banner (O-05-T16) here.
 */
export function PortalFrame({ org, children }: { org: string; children: ReactNode }) {
  return <PortalShell org={org}>{children}</PortalShell>;
}
