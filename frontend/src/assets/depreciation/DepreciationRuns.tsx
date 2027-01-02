"use client";

/**
 * Depreciation runs (I-02-T12), `/o/:org/accounting/fixed-assets/depreciation-runs` — wireframes I-02.1 / I-02.2.
 *
 * The wizard: 1) choose the period end (a month end, defaults to the last one), 2) preview — the
 * totals by asset type (with the journal's two accounts) and every asset's charge in a
 * **virtualised** `DataGrid` (5,000 assets render only the visible rows; search by number or
 * name, filter by asset type), catch-up months badged, 3) Post — one click labelled with the
 * amount, disabled while posting; the success line links the journal. Refusals (the GL lock named
 * — "GL locked to 30 Jun 2026", already run, not a month end) are shown where the step is, from
 * the API's own message; nothing posts.
 *
 * Below: the "last run" badge, the monthly auto-run switch (off by default), the runs history
 * with status chips (text, not colour only) and "Roll back…" on the latest posted run only — a
 * dialog with a required reason (10 characters). A 402 shows the gated panel (Accounting).
 */
import {
  Badge,
  Button,
  DataGrid,
  Dialog,
  ErrorState,
  Input,
  SkeletonTable,
  Switch,
  formatDate,
  formatMoney,
  type AppLocale,
  type DataGridColumn,
  type DataGridLabels,
  type FeatureDecision,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { lm } from "@/contacts/listMessages";
import { useFormatMessage } from "@/i18n";

import {
  continuityUrl,
  depreciationApi,
  journalUrl,
  refusalMessage,
  type PreviewLine,
  type Run,
  type RunList,
  type RunPreview,
} from "./api";
import { runMessages as m } from "./messages";

/** Rows of the per-asset grid (the grid's own virtualiser renders only the visible ones). */
export const GRID_HEIGHT = 480;
export const MIN_REASON = 10;

type Step = "period" | "preview";

function useMoney(): (amount: string) => string {
  const locale = useLocale() as AppLocale;
  return useCallback(
    (amount: string) => formatMoney(amount, { locale, currency: "CAD" }),
    [locale],
  );
}

function useDay(): (iso: string) => string {
  const locale = useLocale() as AppLocale;
  return useCallback((iso: string) => formatDate(iso.slice(0, 10), { locale }), [locale]);
}

function useGridLabels(): DataGridLabels {
  const fm = useFormatMessage();
  return {
    grid: fm(m.linesCaption),
    search: fm(m.searchAssets),
    columns: fm(lm.columns),
    density: fm(lm.density),
    comfortable: fm(lm.comfortable),
    compact: fm(lm.compact),
    filterAll: fm(lm.all),
    filterChip: (column, value) => fm(lm.chip, { column, value }),
    clearFilters: fm(lm.clear),
    selectAll: fm(lm.selectAll),
    selectRow: (row) => fm(lm.selectRow, { row }),
    selectedCount: (count) => fm(lm.selected, { count }),
    clearSelection: fm(lm.clearSelection),
    resultCount: (shown, total) => fm(m.results, { shown, total }),
    loading: fm(m.loading),
  };
}

export function usePreviewColumns(preview: RunPreview | null): DataGridColumn<PreviewLine>[] {
  const fm = useFormatMessage();
  const money = useMoney();
  return useMemo<DataGridColumn<PreviewLine>[]>(() => {
    const types = new Map((preview?.by_type ?? []).map((t) => [t.asset_type_id, t.asset_type]));
    return [
      {
        id: "asset",
        header: fm(m.colAsset),
        accessor: (row) => `${row.number} ${row.name}`,
        hideable: false,
        sortable: true,
        cell: (row) => (
          <span className="inline-flex items-center gap-2">
            <span className="font-semibold">{row.number}</span>
            <span>{row.name}</span>
            {row.catch_up ? <Badge tone="info">{fm(m.catchUpBadge)}</Badge> : null}
          </span>
        ),
      },
      {
        id: "type",
        header: fm(m.colType),
        accessor: (row) => types.get(row.asset_type_id) ?? "",
        width: 200,
        searchable: false,
        filterOptions: [...types.values()].map((name) => ({ value: name, label: name })),
      },
      {
        id: "months",
        header: fm(m.colMonths),
        accessor: (row) => row.months,
        align: "end",
        width: 90,
        sortable: true,
      },
      {
        id: "opening",
        header: fm(m.colOpening),
        accessor: (row) => Number(row.opening_accumulated),
        cell: (row) => money(row.opening_accumulated),
        align: "end",
        width: 140,
      },
      {
        id: "charge",
        header: fm(m.colCharge),
        accessor: (row) => Number(row.amount),
        cell: (row) => money(row.amount),
        align: "end",
        width: 130,
        sortable: true,
      },
      {
        id: "closing",
        header: fm(m.colClosing),
        accessor: (row) => Number(row.closing_accumulated),
        cell: (row) => money(row.closing_accumulated),
        align: "end",
        width: 140,
      },
      {
        id: "nbv",
        header: fm(m.colNbv),
        accessor: (row) => Number(row.closing_nbv),
        cell: (row) => money(row.closing_nbv),
        align: "end",
        width: 140,
      },
    ];
  }, [fm, money, preview]);
}

function Steps({ step }: { step: Step }) {
  const fm = useFormatMessage();
  const items = [
    { key: "period", label: fm(m.stepPeriod), done: step === "preview" },
    { key: "preview", label: fm(m.stepPreview), done: false },
    { key: "post", label: fm(m.stepPost), done: false },
  ];
  return (
    <ol aria-label={fm(m.steps)} className="flex gap-3">
      {items.map((item) => (
        <li
          key={item.key}
          aria-current={item.key === step ? "step" : undefined}
          className={
            item.key === step
              ? "rounded-full border border-border bg-tone-note text-tone-ink px-4 py-1 font-semibold"
              : "rounded-full border border-border px-4 py-1"
          }
        >
          {item.done ? fm(m.stepDone, { label: item.label }) : item.label}
        </li>
      ))}
    </ol>
  );
}

function PreviewStep({
  preview,
  posting,
  onBack,
  onPost,
}: {
  preview: RunPreview;
  posting: boolean;
  onBack: () => void;
  onPost: () => void;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  const columns = usePreviewColumns(preview);
  const labels = useGridLabels();
  const empty = preview.lines.length === 0;
  return (
    <section aria-labelledby="dep-preview-heading" className="flex flex-col gap-4">
      <h2 id="dep-preview-heading" className="text-lg font-semibold">
        {fm(m.previewHeading, { date: day(preview.period_end), count: preview.asset_count })}
      </h2>
      {preview.catch_up_count > 0 ? (
        <p className="text-sm text-fg-muted">{fm(m.catchUp, { count: preview.catch_up_count })}</p>
      ) : null}
      {preview.skipped.map((skip) => (
        <p key={skip.number} className="text-sm text-fg-warning">
          {fm(m.skipped, { number: skip.number, missing: skip.missing.join(", ") })}
        </p>
      ))}
      {empty ? (
        <p role="status" className="n9-none" data-size="page">
          {fm(m.nothing, { date: day(preview.period_end) })}
        </p>
      ) : (
        <>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" data-testid="dep-by-type">
              <caption className="text-start font-semibold">{fm(m.byType)}</caption>
              <thead>
                <tr className="text-fg-muted">
                  <th scope="col" className="text-start">
                    {fm(m.colType)}
                  </th>
                  <th scope="col" className="text-end">
                    {fm(m.colAssets)}
                  </th>
                  <th scope="col" className="text-end">
                    {fm(m.colOpening)}
                  </th>
                  <th scope="col" className="text-end">
                    {fm(m.colCharge)}
                  </th>
                  <th scope="col" className="text-end">
                    {fm(m.colClosing)}
                  </th>
                  <th scope="col" className="text-end">
                    {fm(m.colNbv)}
                  </th>
                  <th scope="col" className="ps-4 text-start">
                    {fm(m.colAccounts)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {preview.by_type.map((total) => (
                  <tr key={total.asset_type_id} className="border-t border-border">
                    <th scope="row" className="text-start font-semibold">
                      {total.asset_type}
                    </th>
                    <td className="text-end">{total.assets}</td>
                    <td className="text-end">{money(total.opening_accumulated)}</td>
                    <td className="text-end font-semibold">{money(total.amount)}</td>
                    <td className="text-end">{money(total.closing_accumulated)}</td>
                    <td className="text-end">{money(total.closing_nbv)}</td>
                    <td className="ps-4 text-fg-muted">
                      {fm(m.accountPair, {
                        expense: total.expense_account.code,
                        accum: total.accum_account.code,
                      })}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="border-t-2 border-border font-bold">
                  <th scope="row" className="text-start">
                    {fm(m.total)}
                  </th>
                  <td className="text-end">{preview.asset_count}</td>
                  <td />
                  <td className="text-end" data-testid="dep-total">
                    {money(preview.total)}
                  </td>
                  <td colSpan={3} />
                </tr>
              </tfoot>
            </table>
          </div>
          <DataGrid<PreviewLine>
            data={preview.lines}
            columns={columns}
            getRowId={(row) => row.asset_id}
            getRowLabel={(row) => `${row.number} ${row.name}`}
            labels={labels}
            searchPlaceholder={fm(m.searchAssets)}
            height={GRID_HEIGHT}
          />
        </>
      )}
      <div className="flex items-center justify-between gap-4">
        <Button variant="secondary" onClick={onBack}>
          {fm(m.back)}
        </Button>
        <span className="flex items-center gap-4">
          <span className="text-sm text-fg-muted">{fm(m.postNote)}</span>
          <Button onClick={onPost} disabled={posting || empty} aria-busy={posting}>
            {posting ? fm(m.posting) : fm(m.post, { amount: money(preview.total) })}
          </Button>
        </span>
      </div>
    </section>
  );
}

function RollbackDialog({
  org,
  run,
  onClose,
  onDone,
}: {
  org: string;
  run: Run;
  onClose: () => void;
  onDone: (run: Run) => void;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const short = reason.trim().length < MIN_REASON;

  async function confirm() {
    setBusy(true);
    setError(null);
    const result = await depreciationApi.rollback(org, run.id, reason.trim());
    setBusy(false);
    if (result.status === 200) {
      onDone(result.body);
      return;
    }
    setError(refusalMessage(result.body) ?? fm(m.failed));
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={fm(m.rollbackTitle, { date: day(run.period_end) })}
      closeLabel={fm(m.close)}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {fm(m.cancel)}
          </Button>
          <Button variant="danger" onClick={confirm} disabled={short || busy}>
            {fm(m.confirmRollback)}
          </Button>
        </>
      }
    >
      <p>
        {fm(m.rollbackBody, {
          journal: run.journal?.number ?? "",
          amount: money(run.total),
          date: day(run.period_end),
        })}
      </p>
      <div className="mt-4 flex flex-col gap-1">
        <label htmlFor="dep-reason" className="text-sm font-semibold">
          {fm(m.reason)}
        </label>
        <textarea
          id="dep-reason"
          className="min-h-20 rounded-md border border-border p-2"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          aria-describedby="dep-reason-hint"
        />
        <span id="dep-reason-hint" className="text-sm text-fg-muted">
          {fm(m.reasonHint)}
        </span>
      </div>
      {error ? (
        <p role="alert" className="mt-3 text-fg-danger">
          {error}
        </p>
      ) : null}
    </Dialog>
  );
}

function History({
  org,
  runs,
  onRollback,
}: {
  org: string;
  runs: Run[];
  onRollback: (run: Run) => void;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  if (runs.length === 0) return <p className="n9-none">{fm(m.historyEmpty)}</p>;
  return (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table className="w-full text-sm" data-testid="dep-history">
        <thead>
          <tr className="text-fg-muted">
            <th scope="col" className="text-start">
              {fm(m.colPeriod)}
            </th>
            <th scope="col" className="text-start">
              {fm(m.colStatus)}
            </th>
            <th scope="col" className="text-start">
              {fm(m.colJournal)}
            </th>
            <th scope="col" className="text-end">
              {fm(m.colCharge)}
            </th>
            <th scope="col" className="ps-4 text-start">
              {fm(m.colPosted)}
            </th>
            <th scope="col">
              <span className="sr-only">{fm(m.rollback)}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.id} className="border-t border-border" data-run={run.id}>
              <td>{day(run.period_end)}</td>
              <td>
                <Badge tone={run.status === "posted" ? "success" : "neutral"}>
                  {fm(m.status, { status: run.status })}
                </Badge>
              </td>
              <td>
                {run.journal ? (
                  <Link className="underline" href={journalUrl(org, run.journal.id)}>
                    {run.journal.number}
                  </Link>
                ) : null}
                {run.reversal_journal ? (
                  <>
                    {fm(m.reversedBy)}
                    <Link className="underline" href={journalUrl(org, run.reversal_journal.id)}>
                      {run.reversal_journal.number}
                    </Link>
                  </>
                ) : null}
              </td>
              <td className="text-end">{money(run.total)}</td>
              <td className="ps-4 text-fg-muted">
                {run.posted_at
                  ? fm(m.postedBy, {
                      date: day(run.posted_at),
                      name: run.posted_by?.name ?? fm(m.scheduler),
                    })
                  : null}
              </td>
              <td className="text-end">
                {run.can_roll_back ? (
                  <Button variant="link" onClick={() => onRollback(run)}>
                    {fm(m.rollback)}
                  </Button>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function DepreciationRuns({ org }: { org: string }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  const [list, setList] = useState<RunList | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [step, setStep] = useState<Step>("period");
  const [periodEnd, setPeriodEnd] = useState("");
  const [preview, setPreview] = useState<RunPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [posting, setPosting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ text: string; journal?: string } | null>(null);
  const [rollingBack, setRollingBack] = useState<Run | null>(null);

  const load = useCallback(async () => {
    setLoadFailed(false);
    const result = await depreciationApi.list(org);
    if (result.status === 402) {
      setGated(decisionFromError(result.body));
      return;
    }
    if (result.status !== 200) {
      setLoadFailed(true);
      return;
    }
    setList(result.body);
    setPeriodEnd((current) => current || result.body.default_period_end);
  }, [org]);

  useEffect(() => {
    void load();
  }, [load]);

  async function runPreview() {
    setBusy(true);
    setError(null);
    setNotice(null);
    const result = await depreciationApi.preview(org, periodEnd);
    setBusy(false);
    if (result.status === 200) {
      setPreview(result.body);
      setStep("preview");
      return;
    }
    setError(refusalMessage(result.body) ?? fm(m.failed));
  }

  async function post() {
    if (!preview) return;
    setPosting(true);
    setError(null);
    const result = await depreciationApi.post(org, preview.period_end);
    setPosting(false);
    if (result.status === 201) {
      setNotice({
        text: fm(m.posted, {
          journal: result.body.journal?.number ?? "",
          amount: money(result.body.total),
        }),
        journal: result.body.journal?.id,
      });
      setStep("period");
      setPreview(null);
      setPeriodEnd("");
      await load();
      return;
    }
    setError(refusalMessage(result.body) ?? fm(m.failed));
  }

  async function toggleAutoRun(value: boolean) {
    const result = await depreciationApi.setAutoRun(org, value);
    if (result.status === 200 && list) setList({ ...list, auto_run: result.body.auto_run });
    else setError(refusalMessage(result.body) ?? fm(m.failed));
  }

  if (gated) return <GatedPanel decision={gated} headingLevel={1} />;
  if (loadFailed) {
    return <ErrorState title={fm(m.failed)} retryLabel={fm(m.retry)} onRetry={() => void load()} />;
  }
  if (!list) {
    return (
      <div aria-busy="true">
        <p className="sr-only" role="status">
          {fm(m.loading)}
        </p>
        <SkeletonTable rows={6} columns={5} />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="page-title">{fm(m.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
        </div>
        <span className="flex items-center gap-4">
          <Badge tone={list.last_run ? "success" : "neutral"} data-testid="dep-last-run">
            {list.last_run
              ? fm(m.lastRun, {
                  date: day(list.last_run.period_end),
                  journal: list.last_run.journal?.number ?? "",
                })
              : fm(m.noRun)}
          </Badge>
          <Link className="underline" href={continuityUrl(org)}>
            {fm(m.continuity)}
          </Link>
        </span>
      </header>

      <Steps step={step} />

      {notice ? (
        <p role="status" className="rounded-md bg-tone-note p-3 text-tone-ink">
          {fm(m.done, { text: notice.text })}
          {notice.journal ? (
            <Link className="ms-2 underline" href={journalUrl(org, notice.journal)}>
              {fm(m.viewJournal)}
            </Link>
          ) : null}
        </p>
      ) : null}
      {error ? (
        <p
          role="alert"
          className="rounded-md border border-border-danger bg-surface-danger p-3 text-fg-danger"
        >
          {fm(m.refused, { text: error })}
        </p>
      ) : null}

      {step === "period" ? (
        <section className="flex flex-col gap-2">
          <label className="flex max-w-xs flex-col gap-1">
            <span className="text-sm font-semibold">{fm(m.periodEnd)}</span>
            <Input
              type="date"
              value={periodEnd}
              onChange={(event) => setPeriodEnd(event.target.value)}
              aria-describedby="dep-period-hint"
            />
          </label>
          <p id="dep-period-hint" className="text-sm text-fg-muted">
            {fm(m.periodHint)}
          </p>
          <div>
            <Button onClick={runPreview} disabled={busy || !periodEnd} aria-busy={busy}>
              {fm(m.preview)}
            </Button>
          </div>
          {busy ? (
            <p role="status" className="text-sm text-fg-muted">
              {fm(m.previewing)}
            </p>
          ) : null}
        </section>
      ) : preview ? (
        <PreviewStep
          preview={preview}
          posting={posting}
          onBack={() => {
            setStep("period");
            setError(null);
          }}
          onPost={post}
        />
      ) : null}

      <section className="flex flex-col gap-3">
        <Switch
          checked={list.auto_run}
          onCheckedChange={(value) => void toggleAutoRun(value)}
          label={fm(m.autoRun)}
          description={fm(m.autoRunHint)}
        />
      </section>

      <section aria-labelledby="dep-history-heading" className="flex flex-col gap-3">
        <h2 id="dep-history-heading" className="text-lg font-semibold">
          {fm(m.history)}
        </h2>
        <History org={org} runs={list.results} onRollback={setRollingBack} />
      </section>

      {rollingBack ? (
        <RollbackDialog
          org={org}
          run={rollingBack}
          onClose={() => setRollingBack(null)}
          onDone={(run) => {
            setRollingBack(null);
            setNotice({
              text: fm(m.rolledBack, {
                date: day(run.period_end),
                journal: run.reversal_journal?.number ?? "",
              }),
              journal: run.reversal_journal?.id,
            });
            void load();
          }}
        />
      ) : null}
    </div>
  );
}
