"use client";

/** The Tax payments page (G-09-T28 / T29): the list with its review panel. */
import { PayReview } from "./PayReview";
import { TaxPaymentsScreen } from "./TaxPaymentsScreen";

export function TaxPaymentsPage({
  org,
  obligation,
}: Readonly<{ org: string; obligation?: string }>) {
  return (
    <TaxPaymentsScreen
      org={org}
      initialObligation={obligation}
      renderReview={(props) => <PayReview org={org} {...props} />}
    />
  );
}
