"use client";

import type { ReactNode } from "react";

import { useAccess } from "./access";

/**
 * Renders its children only when the person holds `permission` in the organisation (any one of
 * them when a list is given) — action buttons a role can't use are not shown. While the
 * permissions are unknown the children show (the API still refuses).
 */
export function Can({
  org,
  permission,
  children,
}: {
  org: string;
  permission: string | readonly string[];
  children: ReactNode;
}) {
  const access = useAccess(org);
  const allowed =
    typeof permission === "string" ? access.can(permission) : access.canAny(permission);
  return allowed ? <>{children}</> : null;
}
