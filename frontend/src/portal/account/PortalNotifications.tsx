"use client";

/**
 * Notification settings of a portal user (O-05-T17): per event type — messages, engagement
 * letters, document requests, approvals, tax payments, the Numo9 subscription — a switch for in
 * the app and one for email, saved at once (`PUT o/<org>/portal/notifications`). The opt-out is
 * respected by A-07 for every event of the type (and by the direct emails of requests and
 * letters); security and payment problems always arrive.
 */
import { ErrorState, Skeleton, Switch } from "@numo9/ui";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { portalApi, type PortalPreference } from "../api";
import { usePortal } from "../PortalShell";
import { pa } from "./messages";

export function PortalNotifications() {
  const fm = useFormatMessage();
  const { org } = usePortal();
  const [rows, setRows] = useState<PortalPreference[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [status, setStatus] = useState("");

  const load = useCallback(() => {
    setFailed(false);
    void portalApi.preferences(org).then((answer) => {
      if (answer.status !== 200) return setFailed(true);
      setRows(answer.body.preferences);
    });
  }, [org]);
  useEffect(load, [load]);

  async function change(row: PortalPreference, channel: "in_app" | "email", value: boolean) {
    setRows((current) =>
      (current ?? []).map((r) =>
        r.event_type === row.event_type ? { ...r, [channel]: value } : r,
      ),
    );
    const answer = await portalApi.setPreference(org, {
      event_type: row.event_type,
      [channel]: value,
    });
    if (answer.status === 200) {
      setStatus(fm(pa.saved));
      setRows((current) =>
        (current ?? []).map((r) => (r.event_type === row.event_type ? answer.body : r)),
      );
    } else {
      setStatus(fm(pa.saveFailed));
      load();
    }
  }

  if (failed) {
    return (
      <ErrorState title={fm(pa.notificationsFailed)} retryLabel={fm(pa.retry)} onRetry={load} />
    );
  }
  if (rows === null) {
    return (
      <div aria-busy="true">
        <p role="status" className="sr-only">
          {fm(pa.loading)}
        </p>
        <Skeleton className="h-24 w-full" />
      </div>
    );
  }
  return (
    <section aria-labelledby="portal-notifications" className="flex flex-col gap-3">
      <h2 id="portal-notifications" className="text-lg font-semibold">
        {fm(pa.notificationsTitle)}
      </h2>
      <p className="text-sm text-fg-muted">{fm(pa.notificationsIntro)}</p>
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-fg-muted">
              <th scope="col" className="py-2">
                {fm(pa.colEvent)}
              </th>
              <th scope="col">{fm(pa.colInApp)}</th>
              <th scope="col">{fm(pa.colEmail)}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={row.event_type}
                className="border-t border-border"
                data-preference={row.event_type}
              >
                <th scope="row" className="py-3 pr-2 text-left font-medium">
                  {row.label}
                </th>
                <td>
                  <Switch
                    checked={row.in_app}
                    aria-label={fm(pa.inAppFor, { event: row.label })}
                    onCheckedChange={(value) => void change(row, "in_app", value)}
                  />
                </td>
                <td>
                  <Switch
                    checked={row.email}
                    aria-label={fm(pa.emailFor, { event: row.label })}
                    onCheckedChange={(value) => void change(row, "email", value)}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p role="status" className="text-sm text-fg-muted">
        {status}
      </p>
    </section>
  );
}
