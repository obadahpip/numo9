"use client";

/**
 * Versions of a working paper (L-03-T08, wireframes l03-241 / 242):
 *
 * - `SignOffChips` — Prepared by / Reviewed by with the person and the time, in words, and the
 *   Prepare / Review buttons (the server refuses a self-review; the reason is shown);
 * - `VersionPanel` — the timeline (newest first: sign-off snapshots, save points, created from a
 *   template), Save point with a required reason, and Restore as a copy on each version (a new
 *   sheet; the current one is untouched).
 */
import { Button, Dialog } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { refusalMessage, sheetsApi, type SheetVersion, type Workbook } from "./api";
import { sm } from "./messages";
import { tm } from "./templateMessages";

const when = (iso: string) => iso.replace("T", " ").slice(0, 16);

export function SignOffChips({
  org,
  workbook,
  onChange,
}: {
  org: string;
  workbook: Workbook;
  onChange: (next: Workbook) => void;
}) {
  const fm = useFormatMessage();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const signoffs = workbook.signoffs ?? { prepared: null, reviewed: null };
  const sign = async (role: "prepared" | "reviewed") => {
    setBusy(true);
    setError("");
    const result = await sheetsApi.signOff(org, workbook.id, role);
    setBusy(false);
    if (result.status !== 200) {
      setError(refusalMessage(result.body) ?? fm(tm.signFailed));
      return;
    }
    onChange(result.body);
  };
  const chip = (role: "prepared" | "reviewed") => {
    const done = signoffs[role];
    return (
      <span
        className={`rounded-full border px-3 py-0.5 text-xs font-semibold ${
          done
            ? "border-border-success bg-surface-success-subtle"
            : "border-border bg-surface-subtle"
        }`}
        data-signoff={role}
      >
        {done
          ? fm(tm.signed, { role, name: done.by, when: when(done.at) })
          : fm(tm.notSigned, { role })}
      </span>
    );
  };
  const next: "prepared" | "reviewed" | null = !signoffs.prepared
    ? "prepared"
    : !signoffs.reviewed
      ? "reviewed"
      : null;
  return (
    <div className="flex flex-wrap items-center gap-2" aria-label={fm(tm.signoffs)} role="group">
      {chip("prepared")}
      {chip("reviewed")}
      {next && !workbook.read_only ? (
        <Button variant="secondary" disabled={busy} onClick={() => void sign(next)}>
          {fm(tm.signAction, { role: next })}
        </Button>
      ) : null}
      {error ? (
        <p role="alert" className="w-full text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export function VersionPanel({
  org,
  workbook,
  onClose,
}: {
  org: string;
  workbook: Workbook;
  onClose: () => void;
}) {
  const fm = useFormatMessage();
  const [versions, setVersions] = useState<SheetVersion[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [saving, setSaving] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [copy, setCopy] = useState<Workbook | null>(null);

  const load = useCallback(async () => {
    const result = await sheetsApi.versions(org, workbook.id);
    if (result.status === 200) setVersions(result.body.results);
    else setFailed(true);
  }, [org, workbook.id]);
  useEffect(() => {
    void load();
  }, [load]);

  const savePoint = async () => {
    if (saving === null) return;
    const result = await sheetsApi.savePoint(org, workbook.id, saving.trim());
    if (result.status !== 201) {
      setError(refusalMessage(result.body) ?? fm(tm.saveFailed));
      return;
    }
    setSaving(null);
    setError("");
    await load();
  };
  const restore = async (version: SheetVersion) => {
    setError("");
    const result = await sheetsApi.restore(org, workbook.id, version.id);
    if (result.status !== 201) {
      setError(refusalMessage(result.body) ?? fm(tm.restoreFailed));
      return;
    }
    setCopy(result.body);
  };

  return (
    <aside
      aria-labelledby="versions-title"
      className="flex w-full flex-col gap-3 rounded-md border border-surface-inverse p-4 lg:w-96"
      data-versions=""
    >
      <div className="flex items-center justify-between gap-2">
        <h2 id="versions-title" className="text-lg font-bold">
          {fm(tm.versions)}
        </h2>
        <Button variant="secondary" onClick={onClose}>
          {fm(sm.close)}
        </Button>
      </div>
      <Button onClick={() => setSaving("")}>{fm(tm.savePoint)}</Button>
      {copy ? (
        <p role="status" className="flex flex-wrap gap-1 text-sm">
          <span>{fm(tm.restored, { name: copy.name })}</span>
          <Link className="font-semibold text-fg-link underline" href={copy.url}>
            {fm(tm.openCopy)}
          </Link>
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      {failed ? <p className="text-sm text-fg-danger">{fm(tm.versionsFailed)}</p> : null}
      {versions && versions.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(tm.noVersions)}</p>
      ) : null}
      <ol className="flex flex-col gap-3">
        {(versions ?? []).map((version) => (
          <li
            key={version.id}
            className="border-s-2 border-border ps-3"
            data-version={version.number}
          >
            <p className="text-sm font-bold">
              {fm(tm.versionTitle, {
                number: version.number,
                reason: version.reason,
                name: version.by || "none",
              })}
            </p>
            <p className="text-xs text-fg-muted">{when(version.at)}</p>
            {version.note ? <p className="text-sm">{version.note}</p> : null}
            <Button variant="secondary" onClick={() => void restore(version)}>
              {fm(tm.restore)}
            </Button>
          </li>
        ))}
      </ol>
      <Dialog
        open={saving !== null}
        onOpenChange={(open) => {
          if (!open) setSaving(null);
        }}
        title={fm(tm.savePointTitle)}
        closeLabel={fm(sm.close)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setSaving(null)}>
              {fm(tm.cancel)}
            </Button>
            <Button disabled={!saving?.trim()} onClick={() => void savePoint()}>
              {fm(tm.savePoint)}
            </Button>
          </>
        }
      >
        <label className="flex flex-col gap-1 text-sm font-medium">
          {fm(tm.reason)}
          <input
            className="min-h-9 rounded-sm border border-border bg-surface px-2"
            maxLength={200}
            value={saving ?? ""}
            onChange={(event) => setSaving(event.target.value)}
          />
        </label>
      </Dialog>
    </aside>
  );
}
