"use client";

/**
 * A run's pay stubs (N-05-T09, frame n05-501), `/o/:org/payroll/runs/:id/stubs`: the generation
 * status (made in the background after posting; failed stubs with **Make failed stubs again**),
 * the list — employee, net pay, version (a re-issued stub shows its version), language, status —
 * with a search box, and the stub viewer of the chosen employee beside it (below on a phone).
 * A run that isn't posted says stubs come after posting; people who may post can start the
 * generation by hand when none was made.
 */
import { Button } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useMemo, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { formatMoney } from "../runs/format";
import { sm } from "./messages";
import { stubApi, type RunStubs, type StubDetail } from "./stubApi";
import { StubViewer } from "./StubViewer";

const SEP = " \u00B7 ";

interface Props {
  org: string;
  runId: string;
  initialStub?: string;
  /** The viewer's extra actions for a stub (re-issue, N-05-T10). */
  renderActions?: (stub: StubDetail, reload: () => Promise<void>) => ReactNode;
}

export function RunStubsScreen({ org, runId, initialStub, renderActions }: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [data, setData] = useState<RunStubs | null>(null);
  const [failed, setFailed] = useState(false);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(initialStub ?? "");
  const [stub, setStub] = useState<StubDetail | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const answer = await stubApi.runStubs(org, runId);
    if (answer.status === 200) setData(answer.body);
    else setFailed(true);
  }, [org, runId]);

  const loadStub = useCallback(async () => {
    if (!selected) return setStub(null);
    const answer = await stubApi.stub(org, selected);
    setStub(answer.status === 200 ? answer.body : null);
  }, [org, selected]);

  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    void loadStub();
  }, [loadStub]);

  const shown = useMemo(() => {
    const text = query.trim().toLowerCase();
    return (data?.stubs ?? []).filter(
      (row) =>
        !text ||
        row.worker.name.toLowerCase().includes(text) ||
        row.worker.employee_number.toLowerCase().includes(text),
    );
  }, [data, query]);

  if (failed)
    return (
      <p role="alert" className="text-sm text-fg-danger">
        {fm(sm.unavailable)}
      </p>
    );
  if (!data) return <p className="text-sm text-fg-muted">{fm(sm.loading)}</p>;

  const generate = async (retry: boolean) => {
    setBusy(true);
    const answer = await stubApi.generate(org, runId, retry);
    setBusy(false);
    if (answer.status === 202) setData(answer.body);
    else await load();
  };

  const reload = async () => {
    await load();
    await loadStub();
  };

  const batch = data.batch;
  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-col gap-1">
        <Link href={`/o/${org}/payroll/runs/${runId}`} className="text-sm text-fg-link underline">
          {fm(sm.backToRun, { number: data.run.number })}
        </Link>
        <h1 id={`${id}-title`} className="text-2xl font-semibold tracking-tight text-fg">
          {fm(sm.title, { number: data.run.number })}
        </h1>
        {batch && (
          <p role="status" className="text-sm text-fg-muted" data-batch>
            {fm(sm.batch, { status: batch.status_label, ready: batch.ready, total: batch.total })}
            {batch.failed > 0 && SEP + fm(sm.batchFailed, { failed: batch.failed })}
          </p>
        )}
      </header>
      {!data.run.posted ? (
        <p className="text-sm text-fg-muted">{fm(sm.notPosted)}</p>
      ) : (
        <div className="flex flex-wrap gap-2">
          {!batch && data.can.generate && (
            <Button variant="primary" disabled={busy} onClick={() => void generate(false)}>
              {fm(sm.generate)}
            </Button>
          )}
          {batch && batch.failed > 0 && data.can.generate && (
            <Button disabled={busy} onClick={() => void generate(true)}>
              {fm(sm.retry)}
            </Button>
          )}
          <Button onClick={() => void reload()}>{fm(sm.refresh)}</Button>
        </div>
      )}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <div className="flex flex-col gap-2">
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-semibold text-fg">{fm(sm.search)}</span>
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              className="min-h-11 rounded-md border border-border bg-surface px-3"
            />
          </label>
          {data.run.posted && data.stubs.length === 0 ? (
            <p className="text-sm text-fg-muted">{fm(sm.none)}</p>
          ) : (
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm" aria-labelledby={`${id}-title`}>
                <thead>
                  <tr className="text-left text-xs text-fg-muted">
                    <th scope="col">{fm(sm.colEmployee)}</th>
                    <th scope="col" className="text-right">
                      {fm(sm.colNet)}
                    </th>
                    <th scope="col">{fm(sm.colVersion)}</th>
                    <th scope="col">{fm(sm.colLanguage)}</th>
                    <th scope="col">{fm(sm.colStatus)}</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((row) => (
                    <tr
                      key={row.id}
                      className={`border-t border-border ${row.id === selected ? "bg-surface-raised" : ""}`}
                      aria-selected={row.id === selected}
                    >
                      <th scope="row" className="py-2 text-left">
                        <button
                          type="button"
                          className="min-h-11 text-left font-semibold text-fg-link underline"
                          aria-label={fm(sm.open, { name: row.worker.name })}
                          onClick={() => setSelected(row.id)}
                        >
                          {row.worker.name}
                        </button>
                      </th>
                      <td className="py-2 text-right tabular-nums">
                        {formatMoney(locale, row.net)}
                      </td>
                      <td className="py-2">
                        {row.version > 1
                          ? fm(sm.reissued, { version: row.version })
                          : fm(sm.version, { version: row.version })}
                      </td>
                      <td className="py-2 uppercase">{row.language.slice(0, 2)}</td>
                      <td className="py-2" title={row.error || undefined}>
                        {row.status_label}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <div>
          {stub ? (
            <StubViewer
              org={org}
              stub={stub}
              actions={renderActions ? renderActions(stub, reload) : undefined}
            />
          ) : (
            <p className="text-sm text-fg-muted">{fm(sm.pickOne)}</p>
          )}
        </div>
      </div>
    </div>
  );
}
