"use client";

/** The GIFI page (G-07-T09): the mapper with its export dialog. */
import { GifiMapper } from "./GifiMapper";

export function GifiScreen({ org }: { org: string }) {
  return <GifiMapper org={org} />;
}
