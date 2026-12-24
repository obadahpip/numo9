"use client";

/**
 * Year-end hub (N-08-T21) at `/o/:org/payroll/year-end` (wireframes N-08.1 – N-08.4): tax year and
 * status (icon + word), due date with its rule, the stepper (Review → Generate & validate → Issue
 * to employees — N-08-T18: self-service + email, with what was issued), readiness cards (Ready / Check / Fix /
 * Note — icon + word, a link to the screen that fixes it), the actions (prepare slips, mark as
 * reviewed, reopen, generate — disabled with the reason while a red card remains), the review
 * grids per slip type (main boxes, report type chip, problems, Summary totals row computed from the
 * slips, PDF copies, change / cancel dialogs — after generation a change makes an amended slip),
 * the XML returns with their validation results (mapped problems, download, validate, file the
 * amended return) and the downloads (copies, RL-1). SIN / BN arrive masked from the API.
 */
import { Button, Dialog, Tabs } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from "react";

import { useFormatMessage } from "@/i18n";

import {
  SLIP_TYPES,
  hubApi,
  type CardStatus,
  type Filing,
  type Overview,
  type Refusal,
  type SlipGrid,
  type SlipRow,
  type SlipType,
  type YearStatus,
} from "./hubApi";
import { hubm } from "./hubMessages";

const CARD = "flex flex-col gap-3 rounded-lg border border-border bg-surface p-6";
const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const LABELS: Record<SlipType, string> = { t4: "T4", t4a: "T4A", t5: "T5" };
/** Main boxes shown in the grid per slip type (wireframe N-08.3, marker 2). */
const GRID_BOXES: Record<SlipType, string[]> = {
  t4: ["14", "16", "16A", "18", "22", "24", "26"],
  t4a: ["048", "020", "028", "022"],
  t5: ["13", "24", "25", "26", "10", "11", "12"],
};
const CARD_STYLE: Record<CardStatus, { icon: string; className: string }> = {
  ready: { icon: "✓", className: "text-fg-success" },
  attention: { icon: "⚠", className: "text-fg-warning" },
  blocked: { icon: "✕", className: "text-fg-danger" },
  info: { icon: "ℹ", className: "text-fg" },
};
const CARD_LABEL = {
  ready: hubm.card_ready,
  attention: hubm.card_attention,
  blocked: hubm.card_blocked,
  info: hubm.card_info,
} as const;
const STATUS_LABEL = {
  open: hubm.status_open,
  reviewed: hubm.status_reviewed,
  generated: hubm.status_generated,
  amended: hubm.status_amended,
} as const;
const REPORT_LABEL = {
  original: hubm.report_original,
  amended: hubm.report_amended,
  cancelled: hubm.report_cancelled,
} as const;
const FILED = new Set<YearStatus>(["generated", "amended"]);
/** Icon beside a warning (never colour alone), the empty-cell mark and the fact separator. */
const WARN = "⚠ ";
const DASH = "—";
const SEP = " \u00b7 ";

interface Props {
  org: string;
  /** The tax year shown first (default: last year). */
  year?: number;
}

function refusalText(body: Refusal | null | undefined): string {
  const first = Object.values(body?.errors ?? {})[0]?.[0];
  return first || body?.detail || "";
}

function Chip({
  icon,
  className,
  text,
}: Readonly<{ icon: string; className: string; text: string }>) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border border-border px-2 py-0.5 text-xs font-bold ${className}`}
    >
      <span aria-hidden="true">{icon}</span> {text}
    </span>
  );
}

export function YearEndHubScreen({ org, year: initialYear }: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = useId();
  const [year, setYear] = useState(initialYear ?? new Date().getFullYear() - 1);
  const jumped = useRef(false);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [filings, setFilings] = useState<Filing[]>([]);
  const [tab, setTab] = useState<SlipType>("t4");
  const [grid, setGrid] = useState<SlipGrid | null>(null);
  const [failed, setFailed] = useState("");
  const [status, setStatus] = useState("");
  const [rz, setRz] = useState("");
  const [editing, setEditing] = useState<{ slip: SlipRow; mode: "change" | "cancel" } | null>(null);

  const money = (value: string | undefined) =>
    value === undefined
      ? DASH
      : new Intl.NumberFormat(locale, { style: "currency", currency: "CAD" }).format(Number(value));
  const day = (value: string) =>
    new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" }).format(
      new Date(`${value}T00:00:00Z`),
    );

  const load = useCallback(async () => {
    const [o, f] = await Promise.all([hubApi.overview(org, year), hubApi.filings(org, year)]);
    if (o.status !== 200) {
      setFailed(fm(hubm.unavailable));
      return;
    }
    setFailed("");
    // Opened without a year: go to the latest year that has pay runs (not "last year" when the
    // only payroll is this year's).
    const latest = o.body.latest_payroll_year;
    if (initialYear === undefined && !jumped.current && latest && latest !== year) {
      jumped.current = true;
      setYear(latest);
      return;
    }
    jumped.current = true;
    setOverview(o.body);
    setRz(o.body.rz_account);
    setFilings(f.status === 200 ? f.body.results : []);
  }, [org, year, fm, initialYear]);

  const loadGrid = useCallback(async () => {
    const g = await hubApi.slips(org, year, tab);
    setGrid(g.status === 200 ? g.body : null);
  }, [org, year, tab]);

  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    void loadGrid();
  }, [loadGrid]);

  const reload = async (message: string) => {
    setStatus(message);
    await Promise.all([load(), loadGrid()]);
  };

  const act = async (action: "review" | "reopen" | "generate") => {
    const r = await hubApi.transition(org, year, action);
    if (r.status === 200) await reload(fm(hubm.done));
    else setStatus(refusalText(r.body) || fm(hubm.failed));
  };

  const build = async () => {
    const r = await hubApi.build(org, year);
    if (r.status === 200) await reload(fm(hubm.built));
    else setStatus(refusalText(r.body) || fm(hubm.failed));
  };

  const saveRz = async (event: FormEvent) => {
    event.preventDefault();
    const r = await hubApi.setRzAccount(org, year, rz);
    if (r.status === 200) await reload(fm(hubm.done));
    else setStatus(refusalText(r.body) || fm(hubm.failed));
  };

  const validate = async (filing: Filing) => {
    const r = await hubApi.validate(org, year, filing.id);
    if (r.status === 200) await reload(fm(hubm.done));
    else setStatus(r.body?.detail || fm(hubm.failed));
  };

  const issueToEmployees = async () => {
    const r = await hubApi.issue(org, year);
    if (r.status === 200 && r.body.result) {
      const { issued, emailed } = r.body.result;
      await reload(fm(hubm.issued, { issued, emailed }));
    } else setStatus(refusalText(r.body) || fm(hubm.failed));
  };

  const fileAmendments = async (type: SlipType) => {
    const r = await hubApi.fileAmendments(org, year, type, "");
    if (r.status === 201) await reload(fm(hubm.done));
    else setStatus(refusalText(r.body) || fm(hubm.failed));
  };

  if (failed) return <p role="alert">{failed}</p>;
  if (!overview) return null;

  const blocked = overview.readiness.filter((c) => c.status === "blocked");
  const filed = FILED.has(overview.status);
  const generateReason =
    overview.status !== "reviewed"
      ? fm(hubm.generateNeedsReview)
      : blocked.length
        ? fm(hubm.generateBlocked, { items: blocked.map((c) => c.message).join(" ") })
        : "";
  const efileTypes = SLIP_TYPES.filter((t) => overview.types[t].efile_required).map(
    (t) => LABELS[t],
  );
  const thisYear = new Date().getFullYear();
  const years = [...new Set([year, thisYear, thisYear - 1, thisYear - 2, thisYear - 3])].sort(
    (a, b) => b - a,
  );
  const issue = overview.issue;
  const allIssued = Boolean(issue && issue.issued > 0 && issue.to_issue === 0);
  const step =
    overview.status === "open" ? 0 : overview.status === "reviewed" ? 1 : allIssued ? 3 : 2;
  const stepState = (index: number) => {
    if (index < step) return ` (${fm(hubm.stepDone)})`;
    return index === step ? ` (${fm(hubm.stepCurrent)})` : "";
  };

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight text-fg">
            {fm(hubm.title, { year })}
          </h1>
          <Chip icon="●" className="text-fg" text={fm(STATUS_LABEL[overview.status])} />
          <label className="ms-auto flex items-center gap-2 text-sm" htmlFor={`${ids}-year`}>
            {fm(hubm.taxYear)}
            <select
              id={`${ids}-year`}
              className={FIELD}
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
            >
              {years.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="text-sm text-fg-muted">{fm(hubm.intro)}</p>
        <p className="text-sm">
          <strong>{fm(hubm.due, { date: day(overview.due_date) })}</strong> {fm(hubm.dueRule)}
        </p>
        {efileTypes.length ? (
          <p className="text-sm" data-efile>
            <span aria-hidden="true">{WARN}</span>
            {fm(hubm.efile, { types: efileTypes.join(", ") })}
          </p>
        ) : null}
      </header>

      <nav aria-label={fm(hubm.steps)}>
        <ol className="flex flex-wrap gap-4 text-sm">
          {[hubm.stepReview, hubm.stepGenerate, hubm.stepIssue].map((message, index) => (
            <li
              key={message.id}
              aria-current={index === step ? "step" : undefined}
              className={index === step ? "font-bold" : "text-fg-muted"}
            >
              {fm(message)}
              {stepState(index)}
            </li>
          ))}
        </ol>
      </nav>

      <section className={CARD} aria-labelledby={`${ids}-ready`}>
        <h2 id={`${ids}-ready`} className="text-lg font-bold">
          {fm(hubm.readiness)}
        </h2>
        <ul className="grid gap-3 md:grid-cols-2">
          {overview.readiness.map((card) => (
            <li
              key={`${card.key}-${card.message}`}
              data-card={card.key}
              className="flex flex-col gap-1 rounded-md border border-border p-3"
            >
              {/* A small status badge, not a full-width pill that reads as an empty input. */}
              <span className="self-start">
                <Chip {...CARD_STYLE[card.status]} text={fm(CARD_LABEL[card.status])} />
              </span>
              <span className="text-sm">{card.message}</span>
              {card.fix ? (
                <a className="text-sm underline" href={`/o/${org}/${card.fix}`}>
                  {fm(hubm.fixLink)}
                </a>
              ) : null}
            </li>
          ))}
        </ul>
        <div className="flex flex-wrap items-center gap-2">
          {overview.status === "open" ? (
            <>
              <Button variant="secondary" onClick={() => void build()}>
                {fm(hubm.build)}
              </Button>
              <Button variant="primary" onClick={() => void act("review")}>
                {fm(hubm.review)}
              </Button>
            </>
          ) : null}
          {overview.status === "reviewed" ? (
            <Button variant="secondary" onClick={() => void act("reopen")}>
              {fm(hubm.reopen)}
            </Button>
          ) : null}
          {!filed ? (
            <Button
              variant="primary"
              disabled={Boolean(generateReason)}
              aria-describedby={generateReason ? `${ids}-why` : undefined}
              onClick={() => void act("generate")}
            >
              {fm(hubm.generate)}
            </Button>
          ) : null}
          {generateReason && !filed ? (
            <span id={`${ids}-why`} className="text-sm text-fg-muted">
              {generateReason}
            </span>
          ) : null}
          {filed && issue?.can_issue ? (
            <Button
              variant={allIssued ? "secondary" : "primary"}
              aria-describedby={`${ids}-issue`}
              onClick={() => void issueToEmployees()}
            >
              {fm(hubm.issue)}
            </Button>
          ) : null}
        </div>
        {filed && issue ? (
          <div id={`${ids}-issue`} className="flex flex-col gap-1 text-sm" data-issue>
            {issue.issued ? (
              <span>
                {fm(hubm.issueSummary, {
                  issued: issue.issued,
                  employees: issue.employees,
                  emailed: issue.emailed ?? 0,
                })}
              </span>
            ) : null}
            {issue.to_issue ? (
              <span>{fm(hubm.issuePending, { count: issue.to_issue })}</span>
            ) : null}
            <span className="text-fg-muted">{fm(hubm.issueHelp)}</span>
          </div>
        ) : null}
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => void saveRz(e)}>
          <label className="flex flex-col gap-1 text-sm" htmlFor={`${ids}-rz`}>
            {fm(hubm.rzAccount)}
            <input
              id={`${ids}-rz`}
              className={FIELD}
              value={rz}
              maxLength={20}
              onChange={(e) => setRz(e.target.value)}
            />
          </label>
          <Button type="submit" variant="secondary">
            {fm(hubm.save)}
          </Button>
        </form>
        <p role="status" className="text-sm">
          {status}
        </p>
      </section>

      <section className={CARD} aria-labelledby={`${ids}-slips`}>
        <h2 id={`${ids}-slips`} className="text-lg font-bold">
          {fm(hubm.slipsHeading)}
        </h2>
        <Tabs
          label={fm(hubm.slipTypes)}
          value={tab}
          onValueChange={(value) => setTab(value as SlipType)}
          items={SLIP_TYPES.map((type) => ({
            value: type,
            label: LABELS[type],
            count: overview.types[type].slip_count,
            content:
              grid && grid.slip_type === type ? (
                <SlipTable
                  grid={grid}
                  money={money}
                  org={org}
                  year={year}
                  onChange={(slip) => setEditing({ slip, mode: "change" })}
                  onCancel={(slip) => setEditing({ slip, mode: "cancel" })}
                />
              ) : null,
          }))}
        />
      </section>

      <section className={CARD} aria-labelledby={`${ids}-filings`}>
        <h2 id={`${ids}-filings`} className="text-lg font-bold">
          {fm(hubm.filings)}
        </h2>
        {!overview.schema_installed ? (
          <p className="text-sm">
            <span aria-hidden="true">{WARN}</span>
            {fm(hubm.schemaMissing, { year })}
          </p>
        ) : null}
        {SLIP_TYPES.filter((t) => overview.types[t].unfiled_changes > 0).map((type) => (
          <div key={type}>
            <Button variant="primary" onClick={() => void fileAmendments(type)}>
              {fm(hubm.fileAmendments, {
                type: LABELS[type],
                count: overview.types[type].unfiled_changes,
              })}
            </Button>
          </div>
        ))}
        {filings.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(hubm.noFilings)}</p>
        ) : (
          <FilingTable
            filings={filings}
            org={org}
            year={year}
            schemaInstalled={overview.schema_installed}
            onValidate={(f) => void validate(f)}
          />
        )}
      </section>

      <section className={CARD} aria-labelledby={`${ids}-downloads`}>
        <h2 id={`${ids}-downloads`} className="text-lg font-bold">
          {fm(hubm.downloads)}
        </h2>
        <ul className="flex flex-col gap-1 text-sm">
          {SLIP_TYPES.filter((t) => overview.types[t].slip_count > 0).map((type) => (
            <li key={type}>
              <a className="underline" href={hubApi.slipsPdfUrl(org, year, type)} download>
                {fm(hubm.allCopies, { type: LABELS[type] })}
              </a>
            </li>
          ))}
          <li>
            <a className="underline" href={hubApi.rl1CsvUrl(org, year)} download>
              {fm(hubm.rl1)}
            </a>
          </li>
        </ul>
      </section>

      {editing ? (
        <SlipDialog
          org={org}
          year={year}
          slip={editing.slip}
          mode={editing.mode}
          filed={filed}
          onClose={() => setEditing(null)}
          onDone={async () => {
            setEditing(null);
            await reload(fm(hubm.done));
          }}
        />
      ) : null}
    </div>
  );
}

function SlipTable({
  grid,
  money,
  org,
  year,
  onChange,
  onCancel,
}: Readonly<{
  grid: SlipGrid;
  money: (value: string | undefined) => string;
  org: string;
  year: number;
  onChange: (slip: SlipRow) => void;
  onCancel: (slip: SlipRow) => void;
}>) {
  const fm = useFormatMessage();
  const type = grid.slip_type;
  const columns = GRID_BOXES[type];
  if (grid.results.length === 0) {
    return <p className="py-4 text-sm text-fg-muted">{fm(hubm.noSlips, { type: LABELS[type] })}</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-start">
            <th scope="col" className="text-start">
              {fm(hubm.holder)}
            </th>
            <th scope="col" className="text-start">
              {fm(hubm.identifier)}
            </th>
            {type === "t4" ? (
              <th scope="col" className="text-start">
                {fm(hubm.province)}
              </th>
            ) : null}
            {columns.map((code) => (
              <th key={code} scope="col" className="text-end">
                {fm(hubm.box, { code })}
              </th>
            ))}
            <th scope="col" className="text-start">
              {fm(hubm.slipStatus)}
            </th>
            <th scope="col" className="text-start">
              {fm(hubm.actions)}
            </th>
          </tr>
        </thead>
        <tbody>
          {grid.results.map((slip) => (
            <tr key={slip.id} className="border-t border-border">
              <th scope="row" className="text-start font-normal">
                {slip.holder.name}
              </th>
              <td>{slip.holder.identifier || DASH}</td>
              {type === "t4" ? <td>{slip.province}</td> : null}
              {columns.map((code) => (
                <td key={code} className="text-end tabular-nums">
                  {slip.boxes[code] ? money(slip.boxes[code]) : DASH}
                </td>
              ))}
              <td>
                <div className="flex flex-col gap-1">
                  <Chip
                    icon={slip.report_type_code}
                    className="text-fg"
                    text={fm(REPORT_LABEL[slip.report_type])}
                  />
                  {slip.problems.map((p) => (
                    <span key={p.code} className="text-xs text-fg-warning">
                      <span aria-hidden="true">{WARN}</span>
                      {p.message}
                    </span>
                  ))}
                </div>
              </td>
              <td>
                <div className="flex flex-wrap gap-2">
                  {slip.report_type !== "cancelled" ? (
                    <>
                      <a
                        className="underline"
                        href={hubApi.slipPdfUrl(org, year, slip.id)}
                        aria-label={fm(hubm.pdfOf, { name: slip.holder.name })}
                        download
                      >
                        {fm(hubm.pdf)}
                      </a>
                      <Button
                        size="sm"
                        variant="secondary"
                        aria-label={fm(hubm.changeOf, { name: slip.holder.name })}
                        onClick={() => onChange(slip)}
                      >
                        {fm(hubm.change)}
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        aria-label={fm(hubm.cancelOf, { name: slip.holder.name })}
                        onClick={() => onCancel(slip)}
                      >
                        {fm(hubm.cancel)}
                      </Button>
                    </>
                  ) : null}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t-2 border-border font-bold">
            <th scope="row" className="text-start" colSpan={type === "t4" ? 3 : 2}>
              {fm(hubm.totals, { count: grid.summary.slip_count })}
            </th>
            {columns.map((code) => (
              <td key={code} className="text-end tabular-nums">
                {grid.summary.totals[code] ? money(grid.summary.totals[code]) : DASH}
              </td>
            ))}
            <td colSpan={2} />
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

function FilingTable({
  filings,
  org,
  year,
  schemaInstalled,
  onValidate,
}: Readonly<{
  filings: Filing[];
  org: string;
  year: number;
  schemaInstalled: boolean;
  onValidate: (filing: Filing) => void;
}>) {
  const fm = useFormatMessage();
  return (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table className="w-full text-sm">
        <thead>
          <tr>
            <th scope="col" className="text-start">
              {fm(hubm.filingReturn)}
            </th>
            <th scope="col" className="text-start">
              {fm(hubm.reference)}
            </th>
            <th scope="col" className="text-end">
              {fm(hubm.slipCount)}
            </th>
            <th scope="col" className="text-start">
              {fm(hubm.validation)}
            </th>
            <th scope="col" className="text-start">
              {fm(hubm.actions)}
            </th>
          </tr>
        </thead>
        <tbody>
          {filings.map((filing) => (
            <tr key={filing.id} className="border-t border-border align-top">
              <th scope="row" className="text-start font-normal">
                {LABELS[filing.slip_type]}
                {SEP}
                {fm(REPORT_LABEL[filing.report_type])}
              </th>
              <td>{filing.reference}</td>
              <td className="text-end">{filing.slip_count}</td>
              <td>
                {filing.valid === true ? (
                  <Chip icon="✓" className="text-fg-success" text={fm(hubm.valid)} />
                ) : filing.valid === false ? (
                  <div className="flex flex-col gap-1">
                    <Chip
                      icon="✕"
                      className="text-fg-danger"
                      text={fm(hubm.invalid, { count: filing.issues.length })}
                    />
                    <ul className="list-disc ps-4 text-xs">
                      {filing.issues.map((issue, index) => (
                        <li key={`${issue.element}-${index}`}>{issue.message}</li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  <Chip icon="○" className="text-fg" text={fm(hubm.notValidated)} />
                )}
              </td>
              <td>
                <div className="flex flex-wrap gap-2">
                  <a className="underline" href={hubApi.xmlUrl(org, year, filing.id)} download>
                    {fm(hubm.downloadXml, { name: filing.file_name })}
                  </a>
                  {schemaInstalled ? (
                    <Button size="sm" variant="secondary" onClick={() => onValidate(filing)}>
                      {fm(hubm.validate)}
                    </Button>
                  ) : null}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SlipDialog({
  org,
  year,
  slip,
  mode,
  filed,
  onClose,
  onDone,
}: Readonly<{
  org: string;
  year: number;
  slip: SlipRow;
  mode: "change" | "cancel";
  filed: boolean;
  onClose: () => void;
  onDone: () => Promise<void>;
}>) {
  const fm = useFormatMessage();
  const ids = useId();
  const codes = Array.from(new Set([...GRID_BOXES[slip.slip_type], ...Object.keys(slip.boxes)]));
  const [boxes, setBoxes] = useState<Record<string, string>>({ ...slip.boxes });
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const values = { type: LABELS[slip.slip_type], name: slip.holder.name };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const cleaned = Object.fromEntries(Object.entries(boxes).filter(([, v]) => v.trim() !== ""));
    const r =
      mode === "change"
        ? await hubApi.changeSlip(org, year, slip.id, { boxes: cleaned, reason })
        : await hubApi.cancelSlip(org, year, slip.id, reason);
    if (r.status === 200 || r.status === 204) {
      await onDone();
      return;
    }
    setError(refusalText(r.body) || fm(hubm.failed));
  };

  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={fm(mode === "change" ? hubm.changeTitle : hubm.cancelTitle, values)}
      closeLabel={fm(hubm.close)}
      size="lg"
    >
      <form className="flex flex-col gap-3" onSubmit={(e) => void submit(e)}>
        <p>
          {mode === "change"
            ? filed
              ? fm(hubm.changeFiled)
              : null
            : fm(filed ? hubm.cancelFiled : hubm.cancelOpen)}
        </p>
        {mode === "change" ? (
          <div className="grid gap-2 md:grid-cols-3">
            {codes.map((code) => (
              <label key={code} className="flex flex-col gap-1" htmlFor={`${ids}-${code}`}>
                {fm(hubm.box, { code })}
                <input
                  id={`${ids}-${code}`}
                  className={FIELD}
                  inputMode="decimal"
                  value={boxes[code] ?? ""}
                  onChange={(e) => setBoxes({ ...boxes, [code]: e.target.value })}
                />
              </label>
            ))}
          </div>
        ) : null}
        <label className="flex flex-col gap-1" htmlFor={`${ids}-reason`}>
          {fm(hubm.reason)}
          <textarea
            id={`${ids}-reason`}
            className={`${FIELD} py-2`}
            value={reason}
            required={filed}
            onChange={(e) => setReason(e.target.value)}
          />
        </label>
        {error ? <p role="alert">{error}</p> : null}
        <div className="flex justify-end gap-2">
          <Button type="submit" variant={mode === "change" ? "primary" : "danger"}>
            {fm(mode === "change" ? hubm.save : hubm.confirmCancel)}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
