"use client";

/**
 * Wizard step 2 — hours & earnings (N-02-T16, wireframe n02-441): one row per employee (province,
 * pay basis, rate, days paid of days in the period, hours, regular pay, one-off items, gross,
 * deductions, net) in a **virtualised** grid — only the rows in view (plus a margin) are rendered,
 * `aria-rowcount` / `aria-rowindex` keep the whole list announced.
 *
 * Keyboard (`?` lists it): arrows move between cells; Enter edits an hourly employee's hours,
 * Enter again keeps the value, Esc cancels; Ctrl+Z undoes the last change; Ctrl+Enter saves and
 * recalculates. **Changed cells** — not saved yet, or typed over the generated hours (a timesheet
 * import or an edit) — have a dashed outline and the word "changed" (never colour alone).
 *
 * "Import approved timesheets" brings the period's approved J-02 hours in (gap-51) and lists what
 * happened per employee; "Add one-off item" adds an earning or a deduction. Saving a calculated
 * run makes it stale: the inline amber banner (never a modal) and the rail say so until
 * Recalculate. Joiners and leavers show the pro-rating arithmetic in words under the grid.
 */
import { useLocale } from "next-intl";
import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";

import { useFormatMessage } from "@/i18n";

import { formatMoney } from "./format";
import { gm } from "./gridMessages";
import {
  isGrid,
  isSummary,
  payRunApi,
  payRunsApi,
  refusalMessage,
  runGridApi,
  type GridChange,
  type GridLine,
  type ImportedHours,
  type PayRunSummary,
  type RunGrid,
} from "./runApi";

export const ROW_HEIGHT = 44;
export const VIEWPORT_HEIGHT = 440;
export const OVERSCAN = 6;
const COLUMNS = 11;
const HOURS_COLUMN = 5;
const REGULAR = new Set(["salary", "hourly"]);
const TEMPLATE =
  "minmax(11rem,2fr) 3.5rem 6rem minmax(7rem,1fr) 5rem 7rem repeat(5, minmax(6.5rem,1fr))";

interface Edit {
  line: string;
  before: string;
  after: string;
}

function regularPay(line: GridLine): number {
  return line.items
    .filter((i) => i.kind === "earning" && REGULAR.has(i.code))
    .reduce((sum, i) => sum + Number(i.amount), 0);
}

function oneOff(line: GridLine): number {
  return line.items
    .filter((i) => i.kind === "earning" && !REGULAR.has(i.code))
    .reduce((sum, i) => sum + Number(i.amount), 0);
}

function typedHours(line: GridLine): boolean {
  return line.items.some((i) => i.code === "hourly" && i.manual);
}

export function HoursStep({
  org,
  run,
  onChange,
  onBack,
  onNext,
  focusWorker,
}: Readonly<{
  org: string;
  run: PayRunSummary;
  onChange: (run: PayRunSummary) => void;
  onBack: () => void;
  onNext: () => void;
  focusWorker?: string;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const money = useCallback(
    (value: number | string) => formatMoney(locale, String(value)),
    [locale],
  );
  const [grid, setGrid] = useState<RunGrid | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [edits, setEdits] = useState<Edit[]>([]);
  const [active, setActive] = useState({ row: 0, col: 0 });
  const [editing, setEditing] = useState<string | null>(null);
  const [scrollTop, setScrollTop] = useState(0);
  const [busy, setBusy] = useState<"" | "save" | "import" | "calculate">("");
  const [said, setSaid] = useState("");
  const [error, setError] = useState("");
  const [report, setReport] = useState<ImportedHours[] | null>(null);
  const [showKeys, setShowKeys] = useState(false);
  const [itemOpen, setItemOpen] = useState(false);
  const viewport = useRef<HTMLDivElement>(null);
  const cells = useRef(new Map<string, HTMLDivElement>());

  const load = useCallback(async () => {
    const answer = await runGridApi.get(org, run.id);
    if (answer.status === 200 && isGrid(answer.body)) {
      setGrid(answer.body);
      setState("ready");
    } else setState("error");
  }, [org, run.id]);

  useEffect(() => {
    void load();
  }, [load]);

  const lines = useMemo(() => grid?.lines ?? [], [grid]);
  const editable = Boolean(grid?.run.editable) && run.can.prepare !== false;
  const pending = useMemo(() => {
    const latest = new Map<string, string>();
    for (const edit of edits) latest.set(edit.line, edit.after);
    for (const line of lines) if (latest.get(line.id) === line.hours) latest.delete(line.id);
    return latest;
  }, [edits, lines]);

  useEffect(() => {
    if (!focusWorker || !lines.length) return;
    const row = lines.findIndex((l) => l.worker.id === focusWorker);
    if (row >= 0) {
      setActive({ row, col: 0 });
      setScrollTop(Math.max(0, row * ROW_HEIGHT - ROW_HEIGHT));
      if (viewport.current) viewport.current.scrollTop = Math.max(0, row * ROW_HEIGHT - ROW_HEIGHT);
    }
  }, [focusWorker, lines]);

  // The rows in view (virtualised): the viewport's height is fixed, so no layout read is needed.
  const first = Math.max(0, Math.floor(scrollTop / ROW_HEIGHT) - OVERSCAN);
  const last = Math.min(
    lines.length,
    Math.ceil((scrollTop + VIEWPORT_HEIGHT) / ROW_HEIGHT) + OVERSCAN,
  );
  const shown = lines.slice(first, last);

  const focusCell = useCallback((row: number, col: number) => {
    const top = row * ROW_HEIGHT;
    const box = viewport.current;
    if (box) {
      if (top < box.scrollTop) box.scrollTop = top;
      else if (top + ROW_HEIGHT > box.scrollTop + VIEWPORT_HEIGHT)
        box.scrollTop = top + ROW_HEIGHT - VIEWPORT_HEIGHT;
      setScrollTop(box.scrollTop);
    }
    requestAnimationFrame(() => cells.current.get(`${row}:${col}`)?.focus());
  }, []);

  const move = (row: number, col: number) => {
    const next = {
      row: Math.min(Math.max(row, 0), Math.max(lines.length - 1, 0)),
      col: Math.min(Math.max(col, 0), COLUMNS - 1),
    };
    setActive(next);
    focusCell(next.row, next.col);
  };

  const apply = async (changes: GridChange[]): Promise<boolean> => {
    if (!changes.length) return true;
    const answer = await runGridApi.change(org, run.id, changes);
    if (answer.status === 200 && isGrid(answer.body)) {
      setGrid(answer.body);
      setEdits([]);
      setError("");
      await refreshSummary();
      return true;
    }
    setError(refusalMessage(answer.body) || fm(gm.notSaved));
    return false;
  };

  /** The rail follows the grid: totals and the stale flag come from the run's summary. */
  async function refreshSummary() {
    const answer = await payRunApi.get(org, run.id);
    if (answer.status === 200) onChange(answer.body);
  }

  const save = async (): Promise<boolean> => {
    setBusy("save");
    const ok = await apply(
      [...pending.entries()].map(([line, hours]) => ({ op: "set_hours" as const, line, hours })),
    );
    setBusy("");
    if (ok && pending.size) setSaid(fm(gm.saved));
    return ok;
  };

  const recalculate = async (): Promise<boolean> => {
    if (!(await save())) return false;
    setBusy("calculate");
    const answer = await payRunsApi.action(org, run.id, "calculate");
    setBusy("");
    if (answer.status === 200 && isSummary(answer.body)) {
      onChange(answer.body);
      await load();
      return true;
    }
    setError(refusalMessage(answer.body) || fm(gm.notSaved));
    return false;
  };

  const importHours = async () => {
    setBusy("import");
    const answer = await runGridApi.importTimesheets(org, run.id);
    setBusy("");
    if (answer.status === 200 && isGrid(answer.body) && "imported" in answer.body) {
      setGrid(answer.body);
      setReport(answer.body.imported);
      setSaid(
        fm(gm.imported, {
          imported: answer.body.imported.filter((r) => r.action === "imported").length,
        }),
      );
      await refreshSummary();
    } else setError(refusalMessage(answer.body) || fm(gm.notSaved));
  };

  const commit = (line: GridLine, value: string) => {
    setEditing(null);
    const text = value.trim();
    const number = Number(text);
    if (text === "" || Number.isNaN(number) || number < 0) return;
    const after = number.toFixed(2);
    const before = pending.get(line.id) ?? line.hours;
    if (after !== before) setEdits((all) => [...all, { line: line.id, before, after }]);
  };

  const onKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (editing) return;
    const { row, col } = active;
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      void recalculate();
    } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") {
      event.preventDefault();
      setEdits((all) => all.slice(0, -1));
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      move(row + 1, col);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      move(row - 1, col);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      move(row, col + 1);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      move(row, col - 1);
    } else if (event.key === "Enter" && col === HOURS_COLUMN) {
      const line = lines[row];
      if (line && editable && line.pay_basis === "hourly") {
        event.preventDefault();
        setEditing(line.id);
      }
    } else if (event.key === "?") {
      event.preventDefault();
      setShowKeys((open) => !open);
    }
  };

  const headers = [
    gm.colEmployee,
    gm.colProvince,
    gm.colBasis,
    gm.colRate,
    gm.colDays,
    gm.colHours,
    gm.colRegular,
    gm.colOneOff,
    gm.colGross,
    gm.colDeductions,
    gm.colNet,
  ];

  const cellProps = (row: number, col: number) => ({
    role: "gridcell" as const,
    "aria-colindex": col + 1,
    tabIndex: active.row === row && active.col === col ? 0 : -1,
    ref: (node: HTMLDivElement | null) => {
      const key = `${row}:${col}`;
      if (node) cells.current.set(key, node);
      else cells.current.delete(key);
    },
    onClick: () => setActive({ row, col }),
    className:
      "flex items-center px-2 text-sm outline-offset-[-2px] focus:outline focus:outline-2 focus:outline-fg",
  });

  const stale = run.stale || Boolean(grid?.run.stale);
  const prorated = lines.filter(
    (l) => l.pay_basis === "salary" && l.days_in_period > 0 && l.days_paid < l.days_in_period,
  );

  if (state === "loading") {
    return (
      <p role="status" className="text-sm text-fg-muted">
        {fm(gm.loading)}
      </p>
    );
  }
  if (state === "error" || !grid) {
    return (
      <p role="alert" className="text-sm text-fg-danger">
        {fm(gm.unavailable)}
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-3" data-hours-step="">
      <h2 className="text-lg font-semibold text-fg">{fm(gm.title)}</h2>
      {stale ? (
        <div
          role="status"
          data-stale-banner=""
          className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border p-3 text-sm font-medium text-fg-warning"
        >
          <span>{fm(gm.stale)}</span>
          <button
            type="button"
            disabled={busy !== ""}
            onClick={() => void recalculate()}
            className="min-h-11 rounded-md border border-border px-3 text-sm text-fg"
          >
            {busy === "calculate" ? fm(gm.calculating) : fm(gm.recalculate)}
          </button>
        </div>
      ) : null}
      {!editable ? (
        <p className="text-sm text-fg-muted">
          {fm(gm.readOnly, { status: run.status_label.toLowerCase() })}
        </p>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={busy !== ""}
            onClick={() => void importHours()}
            className="min-h-11 rounded-md border border-border px-3 text-sm text-fg"
          >
            {busy === "import" ? fm(gm.importing) : fm(gm.importTimesheets)}
          </button>
          <button
            type="button"
            onClick={() => setItemOpen((open) => !open)}
            aria-expanded={itemOpen}
            className="min-h-11 rounded-md border border-border px-3 text-sm text-fg"
          >
            {fm(gm.addItem)}
          </button>
          <button
            type="button"
            onClick={() => setShowKeys((open) => !open)}
            aria-expanded={showKeys}
            className="min-h-11 rounded-md px-3 text-sm text-fg-link underline"
          >
            {fm(gm.keysButton)}
          </button>
        </div>
      )}
      {showKeys ? (
        <p id={`${id}-keys`} className="rounded-md border border-border p-2 text-sm text-fg">
          {fm(gm.keys)}
        </p>
      ) : null}
      {itemOpen ? (
        <OneOffForm
          lines={lines}
          onCancel={() => setItemOpen(false)}
          onAdd={async (change) => {
            const ok = await apply([change]);
            if (ok) setItemOpen(false);
          }}
        />
      ) : null}
      <p role="status" className="sr-only">
        {said}
      </p>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      {report ? (
        <ul
          className="flex flex-col gap-1 rounded-md border border-border p-2 text-sm"
          data-import-report=""
        >
          {report.map((r) => (
            <li key={r.line} data-action={r.action}>
              {fm(gm.importedLine, { action: r.action, name: r.worker, hours: r.hours })}
            </li>
          ))}
        </ul>
      ) : null}
      {lines.length === 0 ? (
        <p className="n9-none">{fm(gm.empty)}</p>
      ) : (
        <div
          role="grid"
          aria-label={fm(gm.caption, { count: lines.length })}
          aria-rowcount={lines.length + 2}
          aria-colcount={COLUMNS}
          aria-describedby={showKeys ? `${id}-keys` : undefined}
          onKeyDown={onKeyDown}
          className="overflow-x-auto rounded-lg border border-border"
          data-hours-grid=""
        >
          <div role="rowgroup">
            <div
              role="row"
              aria-rowindex={1}
              className="grid border-b border-border bg-surface-muted"
              style={{ gridTemplateColumns: TEMPLATE, minHeight: ROW_HEIGHT }}
            >
              {headers.map((header, col) => (
                <div
                  key={header.id}
                  role="columnheader"
                  aria-colindex={col + 1}
                  className={`flex items-center px-2 text-xs font-semibold text-fg-muted ${col >= 6 ? "justify-end" : ""}`}
                >
                  {fm(header)}
                </div>
              ))}
            </div>
          </div>
          <div
            role="rowgroup"
            ref={viewport}
            onScroll={(event) => setScrollTop(event.currentTarget.scrollTop)}
            style={{ maxHeight: VIEWPORT_HEIGHT, overflowY: "auto" }}
          >
            <div aria-hidden="true" style={{ height: first * ROW_HEIGHT }} />
            {shown.map((line, offset) => {
              const row = first + offset;
              const hours = pending.get(line.id) ?? line.hours;
              const changed = pending.has(line.id) || typedHours(line);
              return (
                <div
                  key={line.id}
                  role="row"
                  aria-rowindex={row + 2}
                  data-line={line.worker.name}
                  className="grid border-b border-border"
                  style={{ gridTemplateColumns: TEMPLATE, height: ROW_HEIGHT }}
                >
                  <div {...cellProps(row, 0)}>
                    <span className="font-semibold text-fg">{line.worker.name}</span>
                  </div>
                  <div {...cellProps(row, 1)}>{line.province}</div>
                  <div {...cellProps(row, 2)}>{fm(gm.basis, { basis: line.pay_basis })}</div>
                  <div {...cellProps(row, 3)}>
                    {line.rate === null
                      ? null
                      : line.pay_basis === "salary"
                        ? fm(gm.rateSalary, { amount: money(line.rate) })
                        : fm(gm.rateHourly, { amount: money(line.rate) })}
                  </div>
                  <div {...cellProps(row, 4)}>
                    {fm(gm.days, { paid: line.days_paid, total: line.days_in_period })}
                  </div>
                  <div
                    {...cellProps(row, 5)}
                    data-changed={changed ? "" : undefined}
                    className={`${cellProps(row, 5).className} justify-end gap-1 tabular-nums ${changed ? "border-2 border-dashed border-fg" : ""}`}
                  >
                    {editing === line.id ? (
                      <HoursEditor
                        label={fm(gm.hoursInput, { name: line.worker.name })}
                        initial={hours}
                        onCommit={(value) => {
                          commit(line, value);
                          focusCell(row, HOURS_COLUMN);
                        }}
                        onCancel={() => {
                          setEditing(null);
                          focusCell(row, HOURS_COLUMN);
                        }}
                      />
                    ) : line.pay_basis === "hourly" ? (
                      <>
                        <span>{hours}</span>
                        {changed ? (
                          <span className="text-xs font-medium text-fg">{fm(gm.changed)}</span>
                        ) : null}
                      </>
                    ) : (
                      <span className="text-xs text-fg-muted">{fm(gm.notHourly)}</span>
                    )}
                  </div>
                  <div
                    {...cellProps(row, 6)}
                    className={`${cellProps(row, 6).className} justify-end tabular-nums`}
                  >
                    {money(regularPay(line))}
                  </div>
                  <div
                    {...cellProps(row, 7)}
                    className={`${cellProps(row, 7).className} justify-end tabular-nums`}
                  >
                    {money(oneOff(line))}
                  </div>
                  <div
                    {...cellProps(row, 8)}
                    className={`${cellProps(row, 8).className} justify-end tabular-nums`}
                  >
                    {money(line.gross)}
                  </div>
                  <div
                    {...cellProps(row, 9)}
                    className={`${cellProps(row, 9).className} justify-end tabular-nums`}
                  >
                    {money(line.employee_deductions)}
                  </div>
                  <div
                    {...cellProps(row, 10)}
                    className={`${cellProps(row, 10).className} justify-end tabular-nums font-semibold`}
                  >
                    {money(line.net)}
                  </div>
                </div>
              );
            })}
            <div aria-hidden="true" style={{ height: (lines.length - last) * ROW_HEIGHT }} />
          </div>
          <div role="rowgroup">
            <div
              role="row"
              aria-rowindex={lines.length + 2}
              className="grid border-t border-border bg-surface-muted font-semibold"
              style={{ gridTemplateColumns: TEMPLATE, minHeight: ROW_HEIGHT }}
            >
              <div role="rowheader" aria-colindex={1} className="flex items-center px-2 text-sm">
                {fm(gm.totals)}
              </div>
              <div
                role="gridcell"
                aria-colindex={9}
                className="col-start-9 flex items-center justify-end px-2 text-sm tabular-nums"
              >
                {money(grid.totals.gross)}
              </div>
              <div
                role="gridcell"
                aria-colindex={10}
                className="flex items-center justify-end px-2 text-sm tabular-nums"
              >
                {money(grid.totals.employee_deductions)}
              </div>
              <div
                role="gridcell"
                aria-colindex={11}
                className="flex items-center justify-end px-2 text-sm tabular-nums"
              >
                {money(grid.totals.net)}
              </div>
            </div>
          </div>
        </div>
      )}
      {pending.size > 0 ? (
        <div className="flex flex-wrap items-center gap-2 text-sm" data-pending="">
          <span className="font-medium text-fg">{fm(gm.pending, { count: pending.size })}</span>
          <button
            type="button"
            disabled={busy !== ""}
            onClick={() => void save()}
            className="n9-press min-h-11 rounded-[0.8125rem] bg-surface-accent px-3 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
          >
            {fm(gm.save)}
          </button>
          <button
            type="button"
            onClick={() => setEdits((all) => all.slice(0, -1))}
            className="min-h-11 rounded-md border border-border px-3 text-sm text-fg"
          >
            {fm(gm.undo)}
          </button>
        </div>
      ) : null}
      {prorated.length > 0 ? (
        <section aria-labelledby={`${id}-prorated`} className="text-sm" data-proration="">
          <h3 id={`${id}-prorated`} className="font-semibold text-fg">
            {fm(gm.prorationTitle)}
          </h3>
          <ul className="list-disc pl-5 text-fg">
            {prorated.map((line) => {
              const salary = line.items.find((i) => i.code === "salary");
              return (
                <li key={line.id}>
                  {fm(gm.proration, {
                    name: line.worker.name,
                    perPeriod: money(salary?.rate ?? "0"),
                    paid: line.days_paid,
                    total: line.days_in_period,
                    amount: money(salary?.amount ?? "0"),
                  })}
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}
      <div className="flex flex-wrap justify-between gap-2">
        <button
          type="button"
          onClick={onBack}
          className="min-h-11 rounded-md border border-border px-4 text-sm text-fg"
        >
          {fm(gm.back)}
        </button>
        {editable ? (
          <button
            type="button"
            disabled={busy !== ""}
            onClick={() => void recalculate().then((ok) => ok && onNext())}
            className="n9-press min-h-11 rounded-[0.8125rem] bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover disabled:opacity-50"
          >
            {fm(gm.next)}
          </button>
        ) : null}
      </div>
    </div>
  );
}

function HoursEditor({
  label,
  initial,
  onCommit,
  onCancel,
}: Readonly<{
  label: string;
  initial: string;
  onCommit: (value: string) => void;
  onCancel: () => void;
}>) {
  const [value, setValue] = useState(initial);
  return (
    <input
      autoFocus
      aria-label={label}
      inputMode="decimal"
      value={value}
      onChange={(e) => setValue(e.target.value)}
      onKeyDown={(e) => {
        e.stopPropagation();
        if (e.key === "Enter") {
          e.preventDefault();
          onCommit(value);
        } else if (e.key === "Escape") {
          e.preventDefault();
          onCancel();
        }
      }}
      onBlur={() => onCommit(value)}
      className="h-8 w-20 rounded border border-border bg-surface px-1 text-right text-sm"
    />
  );
}

function OneOffForm({
  lines,
  onAdd,
  onCancel,
}: Readonly<{
  lines: GridLine[];
  onAdd: (change: GridChange) => Promise<void>;
  onCancel: () => void;
}>) {
  const fm = useFormatMessage();
  const id = useId();
  const [line, setLine] = useState(lines[0]?.id ?? "");
  const [kind, setKind] = useState<"earning" | "deduction">("earning");
  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("");
  const field = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!line || !amount) return;
    await onAdd({
      op: "add_item",
      line,
      kind,
      code: "one_off",
      amount: Number(amount).toFixed(2),
      description,
    });
  };
  return (
    <form
      onSubmit={(event) => void submit(event)}
      aria-label={fm(gm.addItem)}
      className="flex flex-wrap items-end gap-3 rounded-md border border-border p-3"
    >
      <div className="flex flex-col gap-1 text-sm text-fg">
        <label htmlFor={`${id}-line`}>{fm(gm.itemEmployee)}</label>
        <select
          id={`${id}-line`}
          className={field}
          value={line}
          onChange={(e) => setLine(e.target.value)}
        >
          {lines.map((l) => (
            <option key={l.id} value={l.id}>
              {l.worker.name}
            </option>
          ))}
        </select>
      </div>
      <div className="flex flex-col gap-1 text-sm text-fg">
        <label htmlFor={`${id}-kind`}>{fm(gm.itemKind)}</label>
        <select
          id={`${id}-kind`}
          className={field}
          value={kind}
          onChange={(e) => setKind(e.target.value === "deduction" ? "deduction" : "earning")}
        >
          {(["earning", "deduction"] as const).map((k) => (
            <option key={k} value={k}>
              {fm(gm.itemKindOption, { kind: k })}
            </option>
          ))}
        </select>
      </div>
      <div className="flex flex-col gap-1 text-sm text-fg">
        <label htmlFor={`${id}-description`}>{fm(gm.itemDescription)}</label>
        <input
          id={`${id}-description`}
          className={field}
          value={description}
          maxLength={200}
          onChange={(e) => setDescription(e.target.value)}
        />
      </div>
      <div className="flex flex-col gap-1 text-sm text-fg">
        <label htmlFor={`${id}-amount`}>{fm(gm.itemAmount)}</label>
        <input
          id={`${id}-amount`}
          className={field}
          inputMode="decimal"
          required
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
        />
      </div>
      <button
        type="submit"
        className="n9-press min-h-11 rounded-[0.8125rem] bg-surface-accent px-3 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
      >
        {fm(gm.itemAdd)}
      </button>
      <button
        type="button"
        onClick={onCancel}
        className="min-h-11 rounded-md border border-border px-3 text-sm text-fg"
      >
        {fm(gm.itemCancel)}
      </button>
    </form>
  );
}
