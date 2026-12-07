"use client";

import { DeadlineCalendarScreen } from "./DeadlineCalendarScreen";
import { AddDeadline, DeadlinePanel, IcalFeed } from "./DeadlinePanel";

/** The practice page (O-04-T14 … T15): the calendar, its side panel, "Add a deadline" and the
 * personal iCal feed. */
export function DeadlinesPage({ practice }: { practice: string }) {
  return (
    <div className="flex flex-col gap-6">
      <DeadlineCalendarScreen
        practice={practice}
        renderActions={(reload) => <AddDeadline practice={practice} onAdded={reload} />}
        renderPanel={(props) => <DeadlinePanel practice={practice} {...props} />}
      />
      <IcalFeed practice={practice} />
    </div>
  );
}
