"use client";

/**
 * Assignment panel (M-02-T11, wireframe m02-306) on the profile's Job & pay tab: the current
 * primary position (department, manager, since) and secondary (matrix) assignments, a form to
 * change position / manager from a date (primary or secondary; the server closes the current
 * primary the day before and refuses overlaps, back-dating and manager loops — the reason shows
 * under the field), and the history with effective dates.
 */
import { Button, formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { workersApi, type Worker, type WorkerRow } from "./api";
import { apm } from "./messages";
import { structureApi, type Assignment, type Position } from "./structureApi";

type Errors = Record<string, string[]>;

export function AssignmentPanel({ org, worker }: { org: string; worker: Worker }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = { position: useId(), manager: useId(), from: useId() };
  const [rows, setRows] = useState<Assignment[]>([]);
  const [positions, setPositions] = useState<Position[]>([]);
  const [people, setPeople] = useState<WorkerRow[]>([]);
  const [failed, setFailed] = useState(false);
  const [form, setForm] = useState({ position: "", manager: "", from: "", primary: true });
  const [errors, setErrors] = useState<Errors>({});
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    const result = await structureApi.assignments(org, worker.id);
    if (result.status === 200) setRows(result.body.results);
    else setFailed(true);
  }, [org, worker.id]);

  useEffect(() => {
    void load();
    void structureApi.positions(org).then((r) => r.status === 200 && setPositions(r.body.results));
    void workersApi
      .list(org, { statuses: ["active", "on_leave"], limit: 1000 })
      .then((r) => r.status === 200 && setPeople(r.body.results.filter((p) => p.id !== worker.id)));
  }, [load, org, worker.id]);

  const today = new Date().toISOString().slice(0, 10);
  const inForce = rows.filter(
    (a) => a.effective_from <= today && (!a.effective_to || a.effective_to >= today),
  );
  const primary = inForce.find((a) => a.primary);
  const secondary = inForce.filter((a) => !a.primary);
  const date = (value: string) => formatDate(value, { locale });

  const save = async () => {
    const result = await structureApi.assign(org, {
      worker: worker.id,
      position: form.position,
      manager: form.manager || null,
      effective_from: form.from,
      primary: form.primary,
    });
    if (result.status === 201) {
      setErrors({});
      setNotice(fm(apm.saved));
      setForm({ position: "", manager: "", from: "", primary: true });
      await load();
    } else {
      setNotice("");
      setErrors((result.body ?? {}) as unknown as Errors);
    }
  };

  const error = (field: string) =>
    errors[field]?.length ? (
      <p className="text-sm font-medium text-fg-danger">{errors[field]?.join(" ")}</p>
    ) : null;

  return (
    <section className="flex flex-col gap-4" aria-label={fm(apm.title)} data-assignment-panel="">
      <h2 className="text-base font-semibold text-fg">{fm(apm.title)}</h2>
      {failed ? <p role="alert">{fm(apm.failed)}</p> : null}
      <div className="rounded-md border border-border bg-surface-muted p-4 text-sm">
        <p className="font-semibold">{fm(apm.current)}</p>
        {primary ? (
          <>
            <p data-current-position="">
              {fm(apm.summary, {
                position: primary.position.title,
                department: `${primary.position.department_name} (${primary.position.department})`,
              })}
            </p>
            <p className="text-fg-muted">
              {fm(apm.reportsTo, {
                manager: primary.manager?.name ?? "none",
                since: date(primary.effective_from),
              })}
            </p>
          </>
        ) : (
          <p className="text-fg-muted">{fm(apm.none)}</p>
        )}
        {secondary.map((a) => (
          <p key={a.id} className="text-fg-muted">
            {fm(apm.secondary, {
              position: a.position.title,
              department: a.position.department,
              manager: a.manager?.name ?? fm(apm.noManager),
            })}
          </p>
        ))}
      </div>
      <form
        className="grid gap-3 rounded-md border border-border p-4 sm:grid-cols-2"
        aria-label={fm(apm.change)}
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <h3 className="text-sm font-semibold sm:col-span-2">{fm(apm.change)}</h3>
        <div className="grid gap-1">
          <label htmlFor={ids.position} className="text-sm font-medium">
            {fm(apm.position)}
          </label>
          <select
            id={ids.position}
            value={form.position}
            onChange={(event) => setForm((f) => ({ ...f, position: event.target.value }))}
            className="min-h-11 rounded-md border border-border-strong bg-surface px-2 text-sm"
          >
            <option value="">{fm(apm.choosePosition)}</option>
            {positions.map((p) => (
              <option key={p.id} value={p.id}>
                {fm(apm.summary, { position: p.title, department: p.department_code })}
              </option>
            ))}
          </select>
          {error("position")}
        </div>
        <div className="grid gap-1">
          <label htmlFor={ids.manager} className="text-sm font-medium">
            {fm(apm.manager)}
          </label>
          <select
            id={ids.manager}
            value={form.manager}
            onChange={(event) => setForm((f) => ({ ...f, manager: event.target.value }))}
            className="min-h-11 rounded-md border border-border-strong bg-surface px-2 text-sm"
          >
            <option value="">{fm(apm.noManager)}</option>
            {people.map((p) => (
              <option key={p.id} value={p.id}>
                {p.display_name}
              </option>
            ))}
          </select>
          {error("manager")}
        </div>
        <div className="grid gap-1">
          <label htmlFor={ids.from} className="text-sm font-medium">
            {fm(apm.from)}
          </label>
          <input
            id={ids.from}
            type="date"
            value={form.from}
            onChange={(event) => setForm((f) => ({ ...f, from: event.target.value }))}
            className="min-h-11 rounded-md border border-border-strong bg-surface px-3 text-sm"
          />
          {error("effective_from")}
        </div>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={form.primary}
            onChange={(event) => setForm((f) => ({ ...f, primary: event.target.checked }))}
          />
          {fm(apm.primary)}
        </label>
        <div className="flex items-center gap-3 sm:col-span-2">
          <Button variant="primary" type="submit" disabled={!form.position || !form.from}>
            {fm(apm.save)}
          </Button>
          <span role="status" aria-live="polite" className="text-sm">
            {notice}
          </span>
        </div>
      </form>
      <section aria-label={fm(apm.history)} className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold">{fm(apm.history)}</h3>
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="text-sm" data-assignment-history="">
            <thead>
              <tr>
                {[apm.colFrom, apm.colTo, apm.colPosition, apm.colManager, apm.colKind].map((m) => (
                  <th key={m.id} scope="col" className="pe-3 text-start">
                    {fm(m)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((a) => (
                <tr key={a.id} className="border-t border-border">
                  <td className="py-1 pe-3">{date(a.effective_from)}</td>
                  <td className="py-1 pe-3">
                    {a.effective_to ? date(a.effective_to) : fm(apm.open)}
                  </td>
                  <td className="py-1 pe-3">
                    {fm(apm.summary, {
                      position: a.position.title,
                      department: a.position.department,
                    })}
                  </td>
                  <td className="py-1 pe-3">{a.manager?.name ?? fm(apm.noManager)}</td>
                  <td className="py-1 pe-3">{fm(apm.kind, { primary: String(a.primary) })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </section>
  );
}
