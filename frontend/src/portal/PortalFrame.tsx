"use client";

import type { ReactNode } from "react";

import { PortalShell } from "./PortalShell";
import { StateNotice } from "./StateNotice";
import { ViewAsNotice } from "./ViewAsNotice";

/**
 * The shell as the route group mounts it (client boundary), with the state notices under the
 * header: "view as client" (O-05-T16) and trial / grace / read-only (O-05-T15).
 */
export function PortalFrame({ org, children }: { org: string; children: ReactNode }) {
  return (
    <PortalShell
      org={org}
      banners={(session) => (
        <>
          <ViewAsNotice session={session} />
          <StateNotice session={session} />
        </>
      )}
    >
      {children}
    </PortalShell>
  );
}
