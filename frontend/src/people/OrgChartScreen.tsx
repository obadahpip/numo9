"use client";

/** The org chart page's client part (M-02-T10). */
import { OrgChart } from "./OrgChart";

export function OrgChartScreen({ org }: { org: string }) {
  return <OrgChart org={org} />;
}
