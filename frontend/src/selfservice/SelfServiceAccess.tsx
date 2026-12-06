"use client";

/**
 * Self-service access of a worker, on the employee profile's Overview (M-06-T11), for HR:
 * `GET …/people/workers/<id>/self-service` — none / invited (to whom, pending / expired /
 * withdrawn) / linked (the sign-in email, first-login tour done or not). With `hr.worker.edit`
 * (from my-permissions; the API enforces it): **Invite to self-service** (an invitation with the
 * Employee role to the worker's email — accepting it links the sign-in to this record and opens
 * self-service), **Send a new invitation** (replaces a pending one) and **Remove access**.
 * Refusals (no email on the record, already linked) are shown as the server words them.
 */
import { Button } from "@numo9/ui";
import { useCallback, useEffect, useState } from "react";

import { apiRequest } from "@/auth/client";
import { useFormatMessage } from "@/i18n";
import { myPermissions } from "@/search/api";

import { meError } from "./api";
import { sam } from "./tourMessages";

export type AccessState =
  | { state: "none"; email: string }
  | {
      state: "invited";
      email: string;
      invitation: { status: string; sent_at: string; expires_at: string } | null;
    }
  | {
      state: "linked";
      user: { name: string; email: string };
      linked_at: string | null;
      tour_completed: boolean;
    };

const url = (org: string, worker: string) =>
  `/api/v1/o/${encodeURIComponent(org)}/people/workers/${worker}/self-service`;

export function SelfServiceAccess({
  org,
  worker,
}: Readonly<{ org: string; worker: { id: string; display_name: string } }>) {
  const fm = useFormatMessage();
  const [access, setAccess] = useState<AccessState | null>(null);
  const [canEdit, setCanEdit] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const result = await apiRequest<AccessState>(url(org, worker.id));
    if (result.status === 200) setAccess(result.body);
  }, [org, worker.id]);

  useEffect(() => {
    void load();
    void myPermissions(org).then((keys) => setCanEdit(Boolean(keys?.has("hr.worker.edit"))));
  }, [load, org]);

  const invite = async () => {
    setBusy(true);
    setError("");
    const result = await apiRequest<AccessState>(url(org, worker.id), { method: "POST", body: {} });
    setBusy(false);
    if (result.status === 201) {
      setAccess(result.body);
      if (result.body.state === "invited") setNotice(fm(sam.sent, { email: result.body.email }));
    } else setError(meError(result.body) || String(result.status));
  };

  const unlink = async () => {
    setBusy(true);
    const result = await apiRequest(url(org, worker.id), { method: "DELETE" });
    setBusy(false);
    if (result.status === 204) {
      setNotice(fm(sam.removed));
      void load();
    } else setError(meError(result.body) || String(result.status));
  };

  if (access === null) return null;
  return (
    <section className="flex flex-col gap-2" data-self-service-access={access.state}>
      <h2 className="text-base font-semibold text-fg">{fm(sam.title)}</h2>
      {access.state === "none" ? (
        <p className="text-sm">{fm(sam.none, { name: worker.display_name })}</p>
      ) : null}
      {access.state === "invited" ? (
        <p className="text-sm">
          {fm(sam.invited, {
            email: access.email,
            status: access.invitation?.status ?? "pending",
          })}
        </p>
      ) : null}
      {access.state === "linked" ? (
        <>
          <p className="text-sm">{fm(sam.linked, { email: access.user.email })}</p>
          <p className="text-sm text-fg-muted">
            {fm(sam.tourDone, { done: access.tour_completed ? "yes" : "no" })}
          </p>
        </>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      <p role="status" aria-live="polite" className="text-sm">
        {notice}
      </p>
      {canEdit ? (
        <div className="flex flex-wrap gap-2">
          {access.state !== "linked" ? (
            <Button variant="secondary" onClick={() => void invite()} disabled={busy}>
              {fm(access.state === "invited" ? sam.resend : sam.invite)}
            </Button>
          ) : (
            <Button variant="secondary" onClick={() => void unlink()} disabled={busy}>
              {fm(sam.unlink)}
            </Button>
          )}
        </div>
      ) : null}
    </section>
  );
}
