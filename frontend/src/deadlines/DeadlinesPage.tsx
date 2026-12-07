"use client";

import { DeadlineCalendarScreen } from "./DeadlineCalendarScreen";

/** The calendar screen of the practice page (the side panel joins it in O-04-T15). */
export function DeadlinesPage({ practice }: { practice: string }) {
  return <DeadlineCalendarScreen practice={practice} />;
}
