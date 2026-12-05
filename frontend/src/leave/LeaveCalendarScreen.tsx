"use client";

/**
 * The leave calendar page's client part (M-03-T11): the calendar, with the Request leave button
 * and `N` opening the request modal (M-03-T12); a filed request reloads the calendar.
 */
import { Button } from "@numo9/ui";
import { useState } from "react";

import { useFormatMessage } from "@/i18n";

import type { LeaveRequest } from "./api";
import { LeaveCalendar } from "./LeaveCalendar";
import { lrm } from "./messages";
import { RequestModal } from "./RequestModal";

export function LeaveCalendarScreen({ org, initialDate }: { org: string; initialDate?: string }) {
  const fm = useFormatMessage();
  const [open, setOpen] = useState(false);
  const [reload, setReload] = useState(0);
  const [notice, setNotice] = useState("");
  const filed = (request: LeaveRequest) => {
    setReload((n) => n + 1);
    setNotice(
      fm(lrm.filed, {
        name: request.worker.name,
        days: request.days,
        count: Number(request.days),
      }),
    );
  };
  return (
    <div className="flex flex-col gap-3">
      <p role="status" aria-live="polite" className="text-sm text-fg">
        {notice}
      </p>
      <LeaveCalendar
        org={org}
        initialDate={initialDate}
        reloadKey={reload}
        onNewRequest={() => setOpen(true)}
        actions={
          <Button variant="primary" onClick={() => setOpen(true)} aria-keyshortcuts="N">
            {fm(lrm.open)}
          </Button>
        }
      />
      <RequestModal org={org} open={open} onOpenChange={setOpen} onFiled={filed} />
    </div>
  );
}
