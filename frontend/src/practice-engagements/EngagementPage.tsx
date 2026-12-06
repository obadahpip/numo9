"use client";

import { EngagementDetail } from "./EngagementDetail";

/** The engagement page's client part (O-02-T14; the cancel flow joins with O-02-T15). */
export function EngagementPage({ engagementId }: { engagementId: string }) {
  return <EngagementDetail engagementId={engagementId} />;
}
