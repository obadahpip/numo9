"use client";

/**
 * Policy library (M-05-T09, wireframe m05-482), `/o/:org/people/policies`:
 *
 * - the organisation's policies: current version (and a waiting draft), publication date, and
 *   **acknowledged** — "37 of 42 (88 %)" with a bar that carries the number and the word (never
 *   colour alone), ✓ at 100 %; **Remind n** sends one reminder to each employee who hasn't
 *   acknowledged the current version (A-07, in their language);
 * - the selected policy: version history (what each version got before the next one), who hasn't
 *   acknowledged yet (reminded, on leave, hired after the publication), "Send reminder to n";
 * - drafts: **New version** starts one from the current text; edit the text and "what changed";
 *   **Publish…** asks for confirmation and warns that publishing resets acknowledgements (history
 *   kept);
 * - **New policy**: title, description, who it applies to (all employees or some departments) and
 *   the text — created as draft v1.
 *
 * Percent = employees who acknowledged the current version ÷ active employees the policy applies
 * to, computed by the server (`numo9.hrdocs.policies.summary`).
 */
import { Button, Dialog, formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { structureApi, type Department } from "@/people/structureApi";

import {
  errorText,
  policyApi,
  type NewPolicy,
  type Outstanding,
  type Policy,
  type PolicyDetail,
} from "./api";
import { pol } from "./messages";

const FIELD = "min-h-11 rounded-md border border-border-strong bg-surface px-3 text-sm";

export function PolicyLibrary({ org, initial }: { org: string; initial?: string | null }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [rows, setRows] = useState<Policy[]>([]);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState<string | null>(initial ?? null);
  const [detail, setDetail] = useState<PolicyDetail | null>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState<PolicyDetail | null>(null);
  const [creating, setCreating] = useState(false);
  const [draftText, setDraftText] = useState({ body: "", change_note: "" });
  const ids = { body: useId(), note: useId(), heading: useId() };

  const day = useCallback(
    (value: string | null) => (value ? formatDate(new Date(value), { locale }) : ""),
    [locale],
  );

  useEffect(() => {
    let live = true;
    void policyApi.list(org).then((result) => {
      if (!live) return;
      if (result.status !== 200) {
        setLoadState("error");
        return;
      }
      setRows(result.body.results);
      setSelected((s) => s ?? result.body.results[0]?.id ?? null);
      setLoadState("ready");
    });
    return () => {
      live = false;
    };
  }, [org, attempt]);

  useEffect(() => {
    if (!selected) return;
    let live = true;
    void policyApi.detail(org, selected).then((result) => {
      if (live && result.status === 200) setDetail(result.body);
    });
    return () => {
      live = false;
    };
  }, [org, selected]);

  useEffect(() => {
    setDraftText({
      body: detail?.draft?.body ?? "",
      change_note: detail?.draft?.change_note ?? "",
    });
  }, [detail?.draft?.id, detail?.draft?.body, detail?.draft?.change_note]);

  /** Put a fresh policy (detail) into the list and the panel. */
  const show = (next: PolicyDetail) => {
    setRows((list) =>
      list.some((r) => r.id === next.id)
        ? list.map((r) => (r.id === next.id ? next : r))
        : [...list, next].sort((a, b) => a.title.localeCompare(b.title)),
    );
    setSelected(next.id);
    setDetail(next);
  };

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
    } finally {
      setBusy(false);
    }
  };

  const remind = (policy: Policy) =>
    run(async () => {
      const result = await policyApi.remind(org, policy.id);
      if (result.status === 200) {
        show(result.body.policy);
        setNotice(fm(pol.reminded, { count: result.body.reminded }));
      } else setNotice(fm(pol.refused, { reason: errorText(result.body) }));
    });

  const newVersion = (policy: Policy) =>
    run(async () => {
      const result = await policyApi.draft(org, policy.id);
      if (result.status === 201) {
        const fresh = await policyApi.detail(org, policy.id);
        if (fresh.status === 200) show(fresh.body);
      } else setNotice(fm(pol.refused, { reason: errorText(result.body) }));
    });

  const saveDraft = () =>
    run(async () => {
      if (!detail?.draft) return;
      const result = await policyApi.updateVersion(org, detail.draft.id, draftText);
      if (result.status === 200) {
        show({ ...detail, draft: result.body });
        setNotice(fm(pol.draftSaved));
      } else setNotice(fm(pol.refused, { reason: errorText(result.body) }));
    });

  const publish = () =>
    run(async () => {
      const target = confirming;
      if (!target?.draft) return;
      const version = target.draft.version;
      if (target.id === detail?.id && detail.draft) {
        const saved = await policyApi.updateVersion(org, detail.draft.id, draftText);
        if (saved.status !== 200) {
          setNotice(fm(pol.refused, { reason: errorText(saved.body) }));
          setConfirming(null);
          return;
        }
      }
      const result = await policyApi.publish(org, target.draft.id);
      setConfirming(null);
      if (result.status === 200) {
        show(result.body);
        setNotice(fm(pol.published, { version }));
      } else setNotice(fm(pol.refused, { reason: errorText(result.body) }));
    });

  const openPublish = async (policy: Policy) => {
    const full =
      detail?.id === policy.id
        ? detail
        : await policyApi.detail(org, policy.id).then((r) => (r.status === 200 ? r.body : null));
    if (full) setConfirming(full);
  };

  if (loadState === "loading") return <p role="status">{fm(pol.loading)}</p>;
  if (loadState === "error")
    return (
      <div role="alert" className="grid gap-2">
        <p>{fm(pol.error)}</p>
        <Button onClick={() => setAttempt((n) => n + 1)}>{fm(pol.retry)}</Button>
      </div>
    );

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="grid gap-1">
          <h1 className="page-title">{fm(pol.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(pol.intro)}</p>
        </div>
        <div className="ms-auto">
          <Button variant="primary" onClick={() => setCreating(true)}>
            {fm(pol.newPolicy)}
          </Button>
        </div>
      </div>
      <p role="status" className="min-h-5 text-sm">
        {notice}
      </p>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <section className="grid content-start gap-2">
          {rows.length === 0 ? (
            <p className="n9-none" data-size="page">
              {fm(pol.empty)}
            </p>
          ) : (
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full border-collapse text-sm">
                <caption className="sr-only">{fm(pol.title)}</caption>
                <thead>
                  <tr className="border-b text-start">
                    <th scope="col" className="py-2 text-start">
                      {fm(pol.colPolicy)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(pol.colVersion)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(pol.colPublished)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(pol.colAcknowledged)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(pol.colActions)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((p) => (
                    <tr
                      key={p.id}
                      data-policy={p.id}
                      aria-current={p.id === selected ? "true" : undefined}
                      className={`border-b ${p.id === selected ? "bg-surface-subtle" : ""}`}
                    >
                      <th scope="row" className="py-2 text-start font-medium">
                        <button
                          type="button"
                          onClick={() => setSelected(p.id)}
                          className="text-start text-fg-link underline-offset-2 hover:underline"
                        >
                          {p.title}
                        </button>
                      </th>
                      <td className="py-2">
                        {fm(pol.versionCell, {
                          current: p.current ? String(p.current.version) : "none",
                          draft: p.draft ? String(p.draft.version) : "none",
                        })}
                      </td>
                      <td className="py-2">
                        {p.current ? day(p.current.published_at) : fm(pol.notPublished)}
                      </td>
                      <td className="py-2">{p.current ? <Acknowledged policy={p} /> : null}</td>
                      <td className="py-2">
                        <div className="flex flex-wrap gap-2">
                          {p.current && p.outstanding > 0 ? (
                            <Button
                              size="sm"
                              variant="secondary"
                              disabled={busy}
                              onClick={() => void remind(p)}
                              aria-label={fm(pol.remindFor, {
                                count: p.outstanding,
                                title: p.title,
                              })}
                            >
                              {fm(pol.remind, { count: p.outstanding })}
                            </Button>
                          ) : null}
                          {p.draft ? (
                            <Button
                              size="sm"
                              variant="primary"
                              disabled={busy}
                              onClick={() => void openPublish(p)}
                              aria-label={fm(pol.publishFor, {
                                version: p.draft.version,
                                title: p.title,
                              })}
                            >
                              {fm(pol.publishDraft, { version: p.draft.version })}
                            </Button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="text-xs text-fg-muted">{fm(pol.footnote)}</p>
        </section>

        {detail ? (
          <section
            aria-labelledby={ids.heading}
            className="grid content-start gap-3 rounded-md border p-4"
          >
            <h2 id={ids.heading} className="text-lg font-semibold">
              {detail.title}
            </h2>
            {detail.current ? (
              <p className="text-sm text-fg-muted">
                {fm(pol.detailMeta, {
                  version: detail.current.version,
                  date: day(detail.current.published_at),
                  person: detail.current.published_by,
                })}
              </p>
            ) : null}

            <h3 className="text-sm font-semibold">{fm(pol.versions)}</h3>
            <ul className="grid gap-1 text-sm" aria-label={fm(pol.versions)}>
              {detail.versions.map((v) => (
                <li key={v.id}>
                  {fm(pol.versionRow, {
                    version: v.version,
                    status: v.status,
                    acknowledged: v.acknowledged,
                    date: v.published_at ? day(v.published_at) : "none",
                  })}
                </li>
              ))}
            </ul>

            {detail.current ? (
              <Waiting detail={detail} busy={busy} day={day} onRemind={() => void remind(detail)} />
            ) : null}

            {detail.draft ? (
              <div className="grid gap-2 rounded-md border border-dashed p-3">
                <h3 className="text-sm font-semibold">
                  {fm(pol.draftHeading, { version: detail.draft.version })}
                </h3>
                <label htmlFor={ids.body} className="text-sm font-medium">
                  {fm(pol.text)}
                </label>
                <textarea
                  id={ids.body}
                  rows={8}
                  value={draftText.body}
                  onChange={(e) => setDraftText((d) => ({ ...d, body: e.target.value }))}
                  className="rounded-md border border-border-strong bg-surface p-3 text-sm"
                />
                <label htmlFor={ids.note} className="text-sm font-medium">
                  {fm(pol.changeNote)}
                </label>
                <input
                  id={ids.note}
                  value={draftText.change_note}
                  onChange={(e) => setDraftText((d) => ({ ...d, change_note: e.target.value }))}
                  className={FIELD}
                />
                <div className="flex gap-2">
                  <Button variant="secondary" disabled={busy} onClick={() => void saveDraft()}>
                    {fm(pol.saveDraft)}
                  </Button>
                  <Button variant="primary" disabled={busy} onClick={() => setConfirming(detail)}>
                    {fm(pol.publishDraft, { version: detail.draft.version })}
                  </Button>
                </div>
              </div>
            ) : (
              <div>
                <Button variant="secondary" disabled={busy} onClick={() => void newVersion(detail)}>
                  {fm(pol.newVersion)}
                </Button>
              </div>
            )}
          </section>
        ) : null}
      </div>

      <Dialog
        open={confirming !== null}
        onOpenChange={(open) => (open ? null : setConfirming(null))}
        title={
          confirming?.draft
            ? fm(pol.publishTitle, { version: confirming.draft.version, title: confirming.title })
            : ""
        }
        closeLabel={fm(pol.close)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirming(null)}>
              {fm(pol.cancel)}
            </Button>
            <Button variant="primary" disabled={busy} onClick={() => void publish()}>
              {fm(pol.publish)}
            </Button>
          </>
        }
      >
        {confirming ? (
          <p data-reset-warning="" className="text-sm">
            {fm(pol.resetWarning, {
              first: confirming.current ? "no" : "yes",
              count: confirming.audience_size,
            })}
          </p>
        ) : null}
      </Dialog>

      <NewPolicyDialog
        org={org}
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(made) => {
          setCreating(false);
          show(made);
          setNotice(fm(pol.created, { title: made.title }));
        }}
      />
    </div>
  );
}

/** "37 of 42 (88 %)" with a bar carrying the same number and word; ✓ at 100 %. */
function Acknowledged({ policy }: { policy: Policy }) {
  const fm = useFormatMessage();
  const complete = policy.audience_size > 0 && policy.acknowledged >= policy.audience_size;
  return (
    <div className="grid gap-1">
      <span data-acknowledged="">
        {fm(pol.acknowledgedCell, {
          done: policy.acknowledged,
          total: policy.audience_size,
          percent: policy.percent,
          complete: complete ? "yes" : "no",
        })}
      </span>
      <div
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={policy.percent}
        aria-label={fm(pol.barLabel, { title: policy.title, percent: policy.percent })}
        className="h-2 w-32 overflow-hidden rounded-full bg-surface-subtle"
      >
        <div className="h-full bg-tone-deep" style={{ width: `${policy.percent}%` }} />
      </div>
    </div>
  );
}

function waitingState(row: Outstanding): string {
  if (row.worker_status === "on_leave") return "onLeave";
  if (row.last_reminded_at) return "reminded";
  if (!row.requested_at) return "notAsked";
  return "asked";
}

function Waiting({
  detail,
  busy,
  day,
  onRemind,
}: {
  detail: PolicyDetail;
  busy: boolean;
  day: (value: string | null) => string;
  onRemind: () => void;
}) {
  const fm = useFormatMessage();
  const rows = detail.not_acknowledged;
  return (
    <div className="grid gap-2">
      <h3 className="text-sm font-semibold">{fm(pol.waiting, { count: rows.length })}</h3>
      {rows.length === 0 ? (
        <p className="text-sm">{fm(pol.everyone)}</p>
      ) : (
        <>
          <ul className="grid gap-1 text-sm">
            {rows.map((r) => {
              const state = waitingState(r);
              const date =
                state === "reminded"
                  ? day(r.last_reminded_at)
                  : state === "notAsked"
                    ? day(`${r.hire_date}T12:00:00Z`)
                    : day(r.requested_at);
              return (
                <li key={r.worker.id} className="flex justify-between gap-2">
                  <span>{r.worker.name}</span>
                  <span className="text-fg-muted">{fm(pol.waitingNote, { state, date })}</span>
                </li>
              );
            })}
          </ul>
          <div>
            <Button variant="secondary" disabled={busy} onClick={onRemind}>
              {fm(pol.remindAll, { count: rows.length })}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}

function NewPolicyDialog({
  org,
  open,
  onClose,
  onCreated,
}: {
  org: string;
  open: boolean;
  onClose: () => void;
  onCreated: (made: PolicyDetail) => void;
}) {
  const fm = useFormatMessage();
  const [form, setForm] = useState<Required<NewPolicy>>({
    title: "",
    description: "",
    audience: "all_employees",
    departments: [],
    body: "",
  });
  const [departments, setDepartments] = useState<Department[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const ids = { title: useId(), description: useId(), body: useId(), audience: useId() };

  useEffect(() => {
    if (!open) return;
    let live = true;
    void structureApi.departments(org).then((r) => {
      if (live && r.status === 200) setDepartments(r.body.results);
    });
    return () => {
      live = false;
    };
  }, [org, open]);

  const submit = async () => {
    setBusy(true);
    setError("");
    const body: NewPolicy = { ...form };
    if (form.audience === "all_employees") body.departments = [];
    const result = await policyApi.create(org, body);
    setBusy(false);
    if (result.status === 201) {
      setForm({ title: "", description: "", audience: "all_employees", departments: [], body: "" });
      onCreated(result.body);
    } else setError(fm(pol.refused, { reason: errorText(result.body) }));
  };

  const toggle = (id: string) =>
    setForm((f) => ({
      ...f,
      departments: f.departments.includes(id)
        ? f.departments.filter((d) => d !== id)
        : [...f.departments, id],
    }));

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => (next ? null : onClose())}
      title={fm(pol.formTitle)}
      closeLabel={fm(pol.close)}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {fm(pol.cancel)}
          </Button>
          <Button
            variant="primary"
            disabled={busy || !form.title.trim()}
            onClick={() => void submit()}
          >
            {fm(pol.create)}
          </Button>
        </>
      }
    >
      <div className="grid gap-3">
        <div className="grid gap-1">
          <label htmlFor={ids.title} className="text-sm font-medium">
            {fm(pol.fieldTitle)}
          </label>
          <input
            id={ids.title}
            value={form.title}
            onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
            className={FIELD}
          />
        </div>
        <div className="grid gap-1">
          <label htmlFor={ids.description} className="text-sm font-medium">
            {fm(pol.fieldDescription)}
          </label>
          <input
            id={ids.description}
            value={form.description}
            onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
            className={FIELD}
          />
        </div>
        <fieldset className="grid gap-1">
          <legend className="text-sm font-medium">{fm(pol.appliesTo)}</legend>
          {(["all_employees", "departments"] as const).map((value) => (
            <label key={value} className="flex items-center gap-2 text-sm">
              <input
                type="radio"
                name={ids.audience}
                checked={form.audience === value}
                onChange={() => setForm((f) => ({ ...f, audience: value }))}
              />
              {fm(value === "all_employees" ? pol.audienceAll : pol.audienceDepartments)}
            </label>
          ))}
          {form.audience === "departments" ? (
            <div className="grid gap-1 ps-6">
              {departments.map((d) => (
                <label key={d.id} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={form.departments.includes(d.id)}
                    onChange={() => toggle(d.id)}
                  />
                  {d.name}
                </label>
              ))}
            </div>
          ) : null}
        </fieldset>
        <div className="grid gap-1">
          <label htmlFor={ids.body} className="text-sm font-medium">
            {fm(pol.text)}
          </label>
          <textarea
            id={ids.body}
            rows={6}
            value={form.body}
            onChange={(e) => setForm((f) => ({ ...f, body: e.target.value }))}
            className="rounded-md border border-border-strong bg-surface p-3 text-sm"
          />
        </div>
        {error ? (
          <p role="alert" className="text-sm text-fg-danger">
            {error}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
