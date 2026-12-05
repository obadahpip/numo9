"use client";

/** The leave calendar page's client part (M-03-T11). */
import { LeaveCalendar } from "./LeaveCalendar";

export function LeaveCalendarScreen({ org }: { org: string }) {
  return <LeaveCalendar org={org} />;
}
