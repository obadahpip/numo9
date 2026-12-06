"use client";

/** The Tax payments page (G-09-T28): the list with its review panel. */
import { TaxPaymentsScreen } from "./TaxPaymentsScreen";

export function TaxPaymentsPage({
  org,
  obligation,
}: Readonly<{ org: string; obligation?: string }>) {
  return <TaxPaymentsScreen org={org} initialObligation={obligation} />;
}
