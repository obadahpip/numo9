"use client";

/**
 * Console → UAT sign-off sheet (T-02-T04): the run's rows grouped by component, each group with
 * its progress ring; filters "My rows / Failed / Blocked / Not started", component and search;
 * a row opens in place with its script (steps, test data, expected result, deep link), its
 * evidence (paste a screenshot or text, upload a file, add a link) and the result buttons. A
 * failed row needs a defect link: "Create defect" opens a GitHub issue from the UAT defect
 * template pre-filled with the row's reference, the tester pastes its address back.
 * Target (Flow C): one row in under a minute — open, paste, Pass.
 */
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Input,
  formatDate,
  type BadgeTone,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { Fragment, useCallback, useEffect, useId, useState, type ReactNode } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import {
  addFileEvidence,
  addTextEvidence,
  defectIssueUrl,
  evidenceFileUrl,
  getRun,
  listRuns,
  removeEvidence,
  updateRow,
  type ApiErrorBody,
  type BlockedReason,
  type ComponentProgress,
  type Evidence,
  type RowFilters,
  type RowStatus,
  type RowUpdate,
  type UatRow,
  type UatRun,
  type UatRunDetail,
} from "./api";
import { m } from "./messages";
import { SignOffBlock } from "./SignOffBlock";

type Preset = "all" | "mine" | "failed" | "blocked" | "todo";

const PRESETS: { key: Preset; label: MessageDescriptor }[] = [
  { key: "all", label: m.filterAll },
  { key: "mine", label: m.filterMine },
  { key: "failed", label: m.filterFailed },
  { key: "blocked", label: m.filterBlocked },
  { key: "todo", label: m.filterTodo },
];

export const STATUS_LABEL: Record<RowStatus, MessageDescriptor> = {
  not_started: m.statusNotStarted,
  passed: m.statusPassed,
  failed: m.statusFailed,
  blocked: m.statusBlocked,
};

const STATUS_TONE: Record<RowStatus, BadgeTone> = {
  not_started: "neutral",
  passed: "success",
  failed: "danger",
  blocked: "warning",
};

const REASONS: { value: Exclude<BlockedReason, "">; label: MessageDescriptor }[] = [
  { value: "client_input", label: m.reasonClientInput },
  { value: "environment", label: m.reasonEnvironment },
  { value: "dependency", label: m.reasonDependency },
  { value: "other", label: m.reasonOther },
];

export function filtersFor(preset: Preset, component: string, q: string): RowFilters {
  const filters: RowFilters = { component: component || undefined, q: q || undefined };
  if (preset === "mine") filters.mine = true;
  if (preset === "failed") filters.status = ["failed"];
  if (preset === "blocked") filters.status = ["blocked"];
  if (preset === "todo") filters.status = ["not_started"];
  return filters;
}

const errorText = (body: unknown, fallback: string) =>
  (body as ApiErrorBody | undefined)?.detail ?? fallback;

export function UatScreen() {
  const fm = useFormatMessage();
  const ids = { run: useId(), component: useId(), search: useId() };
  const [runs, setRuns] = useState<UatRun[] | null>(null);
  const [runId, setRunId] = useState("");
  const [detail, setDetail] = useState<UatRunDetail | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [preset, setPreset] = useState<Preset>("all");
  const [component, setComponent] = useState("");
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");

  useEffect(() => {
    let cancelled = false;
    void listRuns().then((result) => {
      if (cancelled) return;
      if (result.status !== 200) return setFailed(true);
      setRuns(result.body.runs);
      setRunId((current) => current || result.body.runs[0]?.id || "");
    });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  const load = useCallback(() => {
    if (!runId) return;
    void getRun(runId, filtersFor(preset, component, search)).then((result) => {
      if (result.status === 200) {
        setDetail(result.body);
        setFailed(false);
      } else setFailed(true);
    });
  }, [runId, preset, component, search]);
  useEffect(load, [load, attempt]);

  if (failed) {
    return (
      <ErrorState
        title={fm(m.loadFailed)}
        retryLabel={fm(m.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
        headingLevel={2}
      />
    );
  }
  if (runs && runs.length === 0) {
    return (
      <div className="flex flex-col gap-6" data-console-uat="">
        <h1 className="page-title">{fm(m.title)}</h1>
        <EmptyState title={fm(m.noRuns)} headingLevel={2} />
      </div>
    );
  }

  const replaceRow = (row: UatRow) => {
    setDetail((current) =>
      current
        ? { ...current, rows: current.rows.map((r) => (r.id === row.id ? row : r)) }
        : current,
    );
    setStatus(fm(m.saved, { ref: row.ref, status: fm(STATUS_LABEL[row.status]) }));
    load(); // progress rings and counts
  };
  const groups = new Map<string, UatRow[]>();
  for (const row of detail?.rows ?? []) {
    groups.set(row.component, [...(groups.get(row.component) ?? []), row]);
  }
  const locked = detail ? detail.status !== "open" : false;

  return (
    <div className="flex flex-col gap-6" data-console-uat="">
      <div>
        <h1 className="page-title">{fm(m.title)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
      </div>
      <p role="status" className="sr-only">
        {status}
      </p>
      {runs && runs.length > 1 ? (
        <div className="grid max-w-sm gap-1">
          <label htmlFor={ids.run} className="text-sm font-semibold">
            {fm(m.run)}
          </label>
          <select
            id={ids.run}
            className="min-h-touch-target rounded border border-border-strong bg-surface px-2 text-sm"
            value={runId}
            onChange={(event) => setRunId(event.target.value)}
          >
            {runs.map((run) => (
              <option key={run.id} value={run.id}>
                {fm(m.runOption, { name: run.name, phase: run.phase })}
              </option>
            ))}
          </select>
        </div>
      ) : null}
      {detail ? (
        <>
          <section aria-label={detail.name} className="flex flex-col gap-3">
            <h2 className="text-lg font-semibold text-fg">{detail.name}</h2>
            <p className="text-sm text-fg" data-overall="">
              {fm(m.overall, {
                passed: detail.progress.passed,
                total: detail.progress.total,
                failed: detail.progress.failed,
                blocked: detail.progress.blocked,
                notStarted: detail.progress.not_started,
              })}
            </p>
            {locked ? <p className="text-sm font-semibold text-fg">{fm(m.locked)}</p> : null}
            <ul className="flex flex-wrap gap-3" data-rings="">
              {detail.components.map((progress) => (
                <li key={progress.component}>
                  <button
                    type="button"
                    className="rounded focus-visible:outline-2"
                    aria-pressed={component === progress.component}
                    onClick={() =>
                      setComponent((c) => (c === progress.component ? "" : progress.component))
                    }
                  >
                    <ProgressRing progress={progress} />
                  </button>
                </li>
              ))}
            </ul>
          </section>
          <Filters
            preset={preset}
            onPreset={setPreset}
            component={component}
            components={detail.components.map((c) => c.component)}
            onComponent={setComponent}
            query={query}
            onQuery={setQuery}
            onSearch={() => setSearch(query.trim())}
            ids={ids}
          />
          {detail.rows.length === 0 ? (
            <EmptyState title={fm(m.noRows)} headingLevel={2} />
          ) : (
            [...groups.entries()].map(([name, rows]) => (
              <RowGroup
                key={name}
                name={name}
                rows={rows}
                run={detail}
                locked={locked}
                onRow={replaceRow}
              />
            ))
          )}
          <SignOffBlock
            run={detail}
            filters={filtersFor(preset, component, search)}
            onChange={load}
          />
        </>
      ) : null}
    </div>
  );
}

export function ProgressRing({ progress }: { progress: ComponentProgress }) {
  const fm = useFormatMessage();
  const radius = 18;
  const length = 2 * Math.PI * radius;
  const parts: [number, string][] = [
    [progress.passed, "var(--color-fg-success, #15803d)"],
    [progress.failed, "var(--color-fg-danger, #b91c1c)"],
    [progress.blocked, "var(--color-fg-warning, #a16207)"],
  ];
  let offset = 0;
  const label = fm(m.ring, {
    component: progress.component,
    passed: progress.passed,
    total: progress.total,
  });
  return (
    <span className="flex flex-col items-center gap-1 text-xs" data-ring={progress.component}>
      <svg width="48" height="48" viewBox="0 0 48 48" role="img" aria-label={label}>
        <circle cx="24" cy="24" r={radius} fill="none" stroke="#e5e7eb" strokeWidth="6" />
        {parts.map(([count, colour], index) => {
          const dash = progress.total ? (count / progress.total) * length : 0;
          const circle = (
            <circle
              key={index}
              cx="24"
              cy="24"
              r={radius}
              fill="none"
              stroke={colour}
              strokeWidth="6"
              strokeDasharray={`${dash} ${length - dash}`}
              strokeDashoffset={-offset}
              transform="rotate(-90 24 24)"
            />
          );
          offset += dash;
          return circle;
        })}
      </svg>
      <span aria-hidden="true" className="font-semibold">
        {fm(m.ringShort, {
          component: progress.component,
          passed: progress.passed,
          total: progress.total,
        })}
      </span>
    </span>
  );
}

interface FiltersProps {
  preset: Preset;
  onPreset: (preset: Preset) => void;
  component: string;
  components: string[];
  onComponent: (component: string) => void;
  query: string;
  onQuery: (query: string) => void;
  onSearch: () => void;
  ids: { component: string; search: string };
}

function Filters(props: FiltersProps) {
  const fm = useFormatMessage();
  const groupId = useId();
  return (
    <div className="flex flex-wrap items-end gap-4">
      <div className="flex flex-col gap-1">
        <span id={groupId} className="text-sm font-semibold">
          {fm(m.filters)}
        </span>
        <div role="group" aria-labelledby={groupId} className="flex flex-wrap gap-1">
          {PRESETS.map((preset) => (
            <Button
              key={preset.key}
              size="sm"
              variant={props.preset === preset.key ? "chosen" : "secondary"}
              aria-pressed={props.preset === preset.key}
              onClick={() => props.onPreset(preset.key)}
            >
              {fm(preset.label)}
            </Button>
          ))}
        </div>
      </div>
      <div className="grid gap-1">
        <label htmlFor={props.ids.component} className="text-sm font-semibold">
          {fm(m.component)}
        </label>
        <select
          id={props.ids.component}
          className="min-h-touch-target rounded border border-border-strong bg-surface px-2 text-sm"
          value={props.component}
          onChange={(event) => props.onComponent(event.target.value)}
        >
          <option value="">{fm(m.allComponents)}</option>
          {props.components.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </div>
      <form
        className="grid gap-1"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          props.onSearch();
        }}
      >
        <label htmlFor={props.ids.search} className="text-sm font-semibold">
          {fm(m.search)}
        </label>
        <Input
          id={props.ids.search}
          type="search"
          value={props.query}
          onChange={(event) => props.onQuery(event.target.value)}
        />
      </form>
    </div>
  );
}

interface RowGroupProps {
  name: string;
  rows: UatRow[];
  run: UatRunDetail;
  locked: boolean;
  onRow: (row: UatRow) => void;
}

function RowGroup({ name, rows, run, locked, onRow }: RowGroupProps) {
  const fm = useFormatMessage();
  const headingId = useId();
  const [open, setOpen] = useState<string | null>(null);
  return (
    <section aria-labelledby={headingId} data-group={name}>
      <h2 id={headingId} className="mb-2 text-lg font-semibold text-fg">
        {name === "GAP" ? fm(m.gapRows) : fm(m.componentName, { component: name })}
      </h2>
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="border-b border-border text-start">
              <th scope="col" className="w-28 py-2 text-start">
                {fm(m.colRef)}
              </th>
              <th scope="col" className="py-2 text-start">
                {fm(m.colCriterion)}
              </th>
              <th scope="col" className="w-28 py-2 text-start">
                {fm(m.colStatus)}
              </th>
              <th scope="col" className="w-40 py-2 text-start">
                {fm(m.colTester)}
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const expanded = open === row.id;
              return (
                <Fragment key={row.id}>
                  <tr className="border-b border-border align-top" data-row={row.ref}>
                    <td className="py-2">
                      <button
                        type="button"
                        className="font-mono font-semibold text-fg-accent-strong underline-offset-2 hover:underline"
                        aria-expanded={expanded}
                        aria-label={fm(expanded ? m.close : m.open, { ref: row.ref })}
                        onClick={() => setOpen(expanded ? null : row.id)}
                      >
                        {row.ref}
                      </button>
                    </td>
                    <td className="py-2 pe-3">{row.criterion}</td>
                    <td className="py-2">
                      <span className="flex flex-col items-start gap-1">
                        <Badge tone={STATUS_TONE[row.status]} dot>
                          {fm(STATUS_LABEL[row.status])}
                        </Badge>
                        {row.automated.length ? (
                          <Badge tone={row.automated_summary.green ? "success" : "danger"}>
                            {fm(row.automated_summary.green ? m.ciGreen : m.ciRed)}
                          </Badge>
                        ) : null}
                      </span>
                    </td>
                    <td className="py-2">{row.tester?.name ?? ""}</td>
                  </tr>
                  {expanded ? (
                    <tr>
                      <td colSpan={4} className="bg-surface-muted p-4">
                        <RowPanel row={row} run={run} locked={locked} onRow={onRow} />
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

interface RowPanelProps {
  row: UatRow;
  run: UatRunDetail;
  locked: boolean;
  onRow: (row: UatRow) => void;
}

export function RowPanel({ row, run, locked, onRow }: RowPanelProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as "en-CA" | "fr-CA";
  const ids = {
    paste: useId(),
    pasteHint: useId(),
    file: useId(),
    link: useId(),
    reason: useId(),
    defect: useId(),
    notes: useId(),
    error: useId(),
  };
  const [pasted, setPasted] = useState("");
  const [link, setLink] = useState("");
  const [reason, setReason] = useState<BlockedReason>(row.blocked_reason || "client_input");
  const [defect, setDefect] = useState(row.defect_url);
  const [notes, setNotes] = useState(row.notes);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = (evidence: Evidence[]) => onRow({ ...row, evidence });
  const evidenceAdded = (result: { status: number; body: unknown }) => {
    if (result.status === 201) {
      setError(null);
      refresh([...row.evidence, result.body as Evidence]);
      return true;
    }
    setError(errorText(result.body, fm(m.failed)));
    return false;
  };
  const save = async (update: RowUpdate) => {
    setBusy(true);
    const result = await updateRow(row.id, update);
    setBusy(false);
    if (result.status === 200) {
      setError(null);
      onRow(result.body as UatRow);
    } else setError(errorText(result.body, fm(m.failed)));
  };
  const onPaste = async (event: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const file = [...event.clipboardData.files].find((item) => item.type.startsWith("image/"));
    if (!file) return; // text: lands in the box, saved with "Add text"
    event.preventDefault();
    const stamp = new Date().toISOString().replace(/[:.]/g, "-");
    const named = new File([file], `${row.ref}-${stamp}.png`, { type: file.type });
    evidenceAdded(await addFileEvidence(row.id, named));
  };

  return (
    <div className="flex flex-col gap-4" data-row-panel={row.ref}>
      <dl className="grid gap-3 md:grid-cols-3">
        <Detail label={fm(m.steps)}>
          <p className="whitespace-pre-line">{row.steps}</p>
        </Detail>
        <Detail label={fm(m.testData)}>
          <p className="whitespace-pre-line">{row.test_data}</p>
        </Detail>
        <Detail label={fm(m.expected)}>
          <p className="whitespace-pre-line">{row.expected}</p>
        </Detail>
      </dl>
      <p className="flex flex-wrap gap-4 text-sm">
        {row.deep_link ? (
          <a href={row.deep_link} target="_blank" rel="noreferrer" className="underline">
            {fm(m.deepLink)}
          </a>
        ) : null}
        {row.script_ref ? (
          <span>{fm(m.labelled, { label: fm(m.script), value: `docs/${row.script_ref}` })}</span>
        ) : null}
        {row.gap_refs ? (
          <span>{fm(m.labelled, { label: fm(m.gaps), value: row.gap_refs })}</span>
        ) : null}
        {row.criterion_source === "script" ? (
          <span className="text-fg-muted">{fm(m.fromScript)}</span>
        ) : null}
      </p>

      <section aria-label={fm(m.evidence)} className="flex flex-col gap-2">
        <h3 className="font-semibold">{fm(m.evidence)}</h3>
        {row.evidence.length === 0 ? (
          <p className="n9-none">{fm(m.noEvidence)}</p>
        ) : (
          <ul className="flex flex-col gap-1 text-sm">
            {row.evidence.map((item) => (
              <li key={item.id} className="flex items-center gap-2" data-evidence={item.kind}>
                {item.kind === "file" ? (
                  <a href={evidenceFileUrl(item.id)} className="underline">
                    {item.filename}
                  </a>
                ) : item.kind === "link" ? (
                  <a href={item.url} target="_blank" rel="noreferrer" className="underline">
                    {item.url}
                  </a>
                ) : (
                  <span className="whitespace-pre-line">{item.text}</span>
                )}
                {locked ? null : (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={async () => {
                      const result = await removeEvidence(item.id);
                      if (result.status === 204)
                        refresh(row.evidence.filter((e) => e.id !== item.id));
                      else setError(errorText(result.body, fm(m.failed)));
                    }}
                  >
                    {fm(m.removeEvidence, {
                      name: item.filename || item.url || fm(m.pastedText),
                    })}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
        {locked ? null : (
          <div className="grid gap-3 md:grid-cols-3">
            <div className="grid gap-1">
              <label htmlFor={ids.paste} className="text-sm font-semibold">
                {fm(m.paste)}
              </label>
              <textarea
                id={ids.paste}
                rows={3}
                aria-describedby={ids.pasteHint}
                className="rounded border border-border-strong bg-surface p-2 text-sm"
                value={pasted}
                onChange={(event) => setPasted(event.target.value)}
                onPaste={(event) => void onPaste(event)}
              />
              <span id={ids.pasteHint} className="text-xs text-fg-muted">
                {fm(m.pasteHint)}
              </span>
              <Button
                size="sm"
                disabled={!pasted.trim()}
                onClick={async () => {
                  if (evidenceAdded(await addTextEvidence(row.id, { text: pasted }))) setPasted("");
                }}
              >
                {fm(m.addText)}
              </Button>
            </div>
            <div className="grid content-start gap-1">
              <label htmlFor={ids.file} className="text-sm font-semibold">
                {fm(m.upload)}
              </label>
              <input
                id={ids.file}
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.heic,.xlsx,.docx,.csv"
                className="text-sm"
                onChange={async (event) => {
                  const file = event.target.files?.[0];
                  if (file) evidenceAdded(await addFileEvidence(row.id, file));
                  event.target.value = "";
                }}
              />
            </div>
            <form
              className="grid content-start gap-1"
              onSubmit={async (event) => {
                event.preventDefault();
                if (evidenceAdded(await addTextEvidence(row.id, { url: link }))) setLink("");
              }}
            >
              <label htmlFor={ids.link} className="text-sm font-semibold">
                {fm(m.link)}
              </label>
              <Input
                id={ids.link}
                type="url"
                value={link}
                onChange={(event) => setLink(event.target.value)}
              />
              <Button size="sm" type="submit" disabled={!link.trim()}>
                {fm(m.addLink)}
              </Button>
            </form>
          </div>
        )}
      </section>

      <section aria-label={fm(m.ci)} className="flex flex-col gap-1 text-sm" data-ci="">
        <h3 className="font-semibold">{fm(m.ci)}</h3>
        {row.automated.length === 0 ? (
          <p className="n9-none">{fm(m.ciNone)}</p>
        ) : (
          <>
            <p className="flex flex-wrap gap-2">
              {fm(m.ciSummary, {
                passed: row.automated_summary.passed,
                failed: row.automated_summary.failed + row.automated_summary.error,
                skipped: row.automated_summary.skipped,
                commit: row.automated_summary.commit.slice(0, 7),
                date: row.automated_summary.recorded_at
                  ? formatDate(new Date(row.automated_summary.recorded_at), {
                      locale,
                      timeZone: "America/Toronto",
                    })
                  : "",
              })}
              {row.automated_summary.run_url ? (
                <a
                  href={row.automated_summary.run_url}
                  target="_blank"
                  rel="noreferrer"
                  className="underline"
                >
                  {fm(m.ciRun)}
                </a>
              ) : null}
            </p>
            <ul className="text-xs text-fg-muted">
              {row.automated.map((item) => (
                <li key={`${item.runner}:${item.test}`}>
                  {fm(m.ciTest, { outcome: item.outcome, test: item.test })}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <section aria-label={fm(m.result)} className="flex flex-col gap-3">
        <h3 className="font-semibold">{fm(m.result)}</h3>
        {row.tester && row.tested_at ? (
          <p className="text-sm">
            {fm(m.testedBy, {
              status: fm(STATUS_LABEL[row.status]),
              name: row.tester.name,
              date: formatDate(new Date(row.tested_at), { locale, timeZone: "America/Toronto" }),
            })}
          </p>
        ) : null}
        {locked ? null : (
          <>
            <div className="grid gap-3 md:grid-cols-2">
              <div className="grid gap-1">
                <label htmlFor={ids.defect} className="text-sm font-semibold">
                  {fm(m.defect)}
                </label>
                <Input
                  id={ids.defect}
                  type="url"
                  value={defect}
                  onChange={(event) => setDefect(event.target.value)}
                />
                <a
                  href={defectIssueUrl(run, row)}
                  target="_blank"
                  rel="noreferrer"
                  className="text-sm underline"
                >
                  {fm(m.createDefect, { ref: row.ref })}
                </a>
              </div>
              <div className="grid gap-1">
                <label htmlFor={ids.reason} className="text-sm font-semibold">
                  {fm(m.blockedReason)}
                </label>
                <select
                  id={ids.reason}
                  className="min-h-touch-target rounded border border-border-strong bg-surface px-2 text-sm"
                  value={reason}
                  onChange={(event) => setReason(event.target.value as BlockedReason)}
                >
                  {REASONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {fm(option.label)}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="grid gap-1">
              <label htmlFor={ids.notes} className="text-sm font-semibold">
                {fm(m.notes)}
              </label>
              <textarea
                id={ids.notes}
                rows={2}
                className="rounded border border-border-strong bg-surface p-2 text-sm"
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
              />
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="primary"
                loading={busy}
                onClick={() => void save({ status: "passed", notes })}
              >
                {fm(m.pass)}
              </Button>
              <Button
                variant="secondary"
                onClick={() => void save({ status: "failed", defect_url: defect, notes })}
              >
                {fm(m.fail)}
              </Button>
              <Button
                variant="secondary"
                onClick={() => void save({ status: "blocked", blocked_reason: reason, notes })}
              >
                {fm(m.block)}
              </Button>
              <Button variant="ghost" onClick={() => void save({ status: "not_started" })}>
                {fm(m.reset)}
              </Button>
              <Button variant="ghost" onClick={() => void save({ defect_url: defect, notes })}>
                {fm(m.saveNotes)}
              </Button>
            </div>
          </>
        )}
        {error ? (
          <p id={ids.error} role="alert" className="text-sm text-fg-danger">
            {error}
          </p>
        ) : null}
      </section>
    </div>
  );
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1 text-sm">
      <dt className="font-semibold">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}
