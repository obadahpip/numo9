"use client";

/** The GIFI page (G-07-T09, T10): the mapper with the T2 export dialog in its header. */
import { ExportDialog } from "./ExportDialog";
import { GifiMapper } from "./GifiMapper";

export function GifiScreen({ org }: { org: string }) {
  return (
    <GifiMapper
      org={org}
      exportDialog={(yearEnd) => <ExportDialog org={org} yearEnd={yearEnd} />}
    />
  );
}
