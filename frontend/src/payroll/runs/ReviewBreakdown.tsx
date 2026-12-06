"use client";

/**
 * Per-employee breakdown of the review step (N-04-T26, wireframe n02-442 marker 2): employee,
 * province, gross, CPP / QPP (CPP2 / QPP2 included), EI / QPIP, income tax (federal + provincial
 * or Quebec), other deductions, net pay and employer cost, with a totals row equal to the summary
 * rail. Every computed amount has an ⓘ opening "Explain this deduction" on its steps (N-04-T25);
 * `E` explains the selected employee (the row last focused; arrows move between rows). Maxima
 * reached on the run show as badges under the employee's name ("CPP max reached") and as the §3.5
 * sentence under the table — words, never colour alone.
 */
import { Badge } from "@numo9/ui";
import { useLocale } from "next-intl";
import {
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";

import { useFormatMessage } from "@/i18n";

import { isExplainShortcut, type ExplainFocus } from "./explainApi";
import { xm } from "./explainMessages";
import { ExplainDrawer, maximumSentence, subjectOf, type ExplainTarget } from "./ExplainDrawer";
import { formatMoney } from "./format";
import { vm } from "./reviewMessages";
import type { GridLine } from "./runApi";

/** Decorative ⓘ of an explain button (its label says what it explains). */
const ICON_INFO = "\u24D8";

const PENSION = ["cpp", "cpp2", "qpp", "qpp2"];
const PREMIUMS = ["ei", "qpip"];
const TAX = ["federal_tax", "provincial_tax", "quebec_tax", "income_tax"];

const cents = (value: string | null | undefined) => Math.round(Number(value ?? 0) * 100);

/** The breakdown figures of one line, in cents (items of kind `statutory` by code). */
export function breakdownOf(line: GridLine) {
  const sum = (codes: string[]) =>
    line.items
      .filter((item) => item.kind === "statutory" && codes.includes(item.code))
      .reduce((total, item) => total + cents(item.amount), 0);
  const pension = sum(PENSION);
  const premiums = sum(PREMIUMS);
  const tax = sum(TAX);
  const deductions = cents(line.employee_deductions);
  return {
    gross: cents(line.gross),
    pension,
    second: sum(["cpp2", "qpp2"]),
    qpp: line.items.some((item) => item.code === "qpp" || item.code === "qpp2"),
    premiums,
    qpip: sum(["qpip"]),
    tax,
    other: deductions - pension - premiums - tax,
    net: cents(line.net),
    employer: cents(line.employer_contributions),
  };
}

type Figures = ReturnType<typeof breakdownOf>;

export function ReviewBreakdown({
  org,
  runId,
  lines,
}: Readonly<{ org: string; runId: string; lines: GridLine[] }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [target, setTarget] = useState<ExplainTarget | null>(null);
  const [selected, setSelected] = useState(0);
  const rows = useRef<(HTMLTableRowElement | null)[]>([]);
  const money = (value: number) => formatMoney(locale, (value / 100).toFixed(2));
  const figures = lines.map(breakdownOf);
  const total = (key: keyof Figures) =>
    figures.reduce(
      (sum, row) => sum + (typeof row[key] === "number" ? (row[key] as number) : 0),
      0,
    );

  const explain = (index: number, focus: ExplainFocus) => {
    const line = lines[index];
    if (line) setTarget({ lineId: line.id, worker: line.worker.name, focus });
  };

  // `E` on the review step explains the selected employee (not while a dialog is open).
  useEffect(() => {
    if (target) return;
    const onKey = (event: KeyboardEvent) => {
      if (!isExplainShortcut(event)) return;
      const inDialog = (event.target as HTMLElement | null)?.closest?.("[role='dialog']");
      if (inDialog || event.defaultPrevented) return;
      const line = lines[selected];
      if (!line) return;
      event.preventDefault();
      setTarget({ lineId: line.id, worker: line.worker.name, focus: "all" });
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [target, lines, selected]);

  /** Arrows move between rows (a roving tab stop: the selected row is the one Tab reaches). */
  const onKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if ((event.target as HTMLElement).tagName !== "TR") return;
    const step = event.key === "ArrowDown" ? 1 : event.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = Math.min(Math.max(selected + step, 0), lines.length - 1);
    setSelected(next);
    rows.current[next]?.focus();
  };

  const cell = (
    index: number,
    value: number,
    focus: ExplainFocus | null,
    extra?: string | null,
    note?: string | null,
  ) => {
    const line = lines[index]!;
    return (
      <td className="px-2 py-1.5 text-end tabular-nums whitespace-nowrap">
        <span className="inline-flex items-center justify-end gap-1">
          <span>{extra ?? money(value)}</span>
          {focus ? (
            <button
              type="button"
              data-explain={focus}
              aria-label={fm(xm.explainCell, {
                subject: subjectOf(fm, focus),
                worker: line.worker.name,
              })}
              onClick={() => explain(index, focus)}
              className="inline-flex size-6 items-center justify-center rounded-full text-fg-muted hover:bg-surface-muted hover:text-fg"
            >
              <span aria-hidden="true">{ICON_INFO}</span>
            </button>
          ) : null}
        </span>
        {note ? <span className="block text-xs text-fg-muted">{note}</span> : null}
      </td>
    );
  };

  const maxima = lines.flatMap((line) =>
    (line.statutory?.maxima ?? []).map((row) => ({ line, row })),
  );

  return (
    <section aria-labelledby={`${id}-title`} className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id={`${id}-title`} className="text-lg font-semibold text-fg">
          {fm(vm.breakdownTitle)}
        </h2>
        <p className="text-sm text-fg-muted">{fm(xm.shortcutHint)}</p>
      </div>
      <div className="overflow-x-auto rounded-lg border border-border" onKeyDown={onKeyDown}>
        <table className="w-full text-sm" data-review-breakdown="">
          <caption className="sr-only">{fm(vm.breakdownLabel, { count: lines.length })}</caption>
          <thead>
            <tr className="bg-surface-muted text-fg-muted">
              {[
                [vm.colEmployee, "text-start"],
                [vm.colProvince, "text-start"],
                [vm.colGross, "text-end"],
                [vm.colPension, "text-end"],
                [vm.colPremiums, "text-end"],
                [vm.colTax, "text-end"],
                [vm.colOther, "text-end"],
                [vm.colNet, "text-end"],
                [vm.colEmployer, "text-end"],
              ].map(([message, align]) => {
                const descriptor = message as typeof vm.colEmployee;
                return (
                  <th
                    key={descriptor.id}
                    scope="col"
                    className={`px-2 py-2 font-medium ${align as string}`}
                  >
                    {fm(descriptor)}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {lines.map((line, index) => {
              const f = figures[index]!;
              const calculated = (line.statutory?.status ?? "calculated") === "calculated";
              const pensionText = f.qpp ? fm(vm.qppSuffix, { amount: money(f.pension) }) : null;
              return (
                <tr
                  key={line.id}
                  ref={(element) => {
                    rows.current[index] = element;
                  }}
                  tabIndex={index === selected ? 0 : -1}
                  data-line={line.id}
                  onFocus={() => setSelected(index)}
                  className="border-t border-border align-top focus:outline-2 focus:outline-offset-[-2px] focus:outline-fg"
                >
                  <th scope="row" className="px-2 py-1.5 text-start font-medium text-fg">
                    <span className="block">{line.worker.name}</span>
                    <span className="flex flex-wrap gap-1">
                      {(line.statutory?.maxima ?? []).map((row) => (
                        <Badge key={row.code} tone="info" data-max-badge={row.code}>
                          {fm(xm.maximumBadge, { plan: row.label })}
                        </Badge>
                      ))}
                      {!calculated && (
                        <Badge tone="warning" data-not-calculated="">
                          {fm(vm.notCalculated)}
                        </Badge>
                      )}
                    </span>
                  </th>
                  <td className="px-2 py-1.5">{line.province}</td>
                  {cell(index, f.gross, null)}
                  {cell(
                    index,
                    f.pension,
                    "pension",
                    pensionText,
                    f.second
                      ? fm(vm.includesSecond, {
                          plan: f.qpp ? "QPP2" : "CPP2",
                          amount: money(f.second),
                        })
                      : null,
                  )}
                  {cell(
                    index,
                    f.premiums,
                    "premiums",
                    null,
                    f.qpip ? fm(vm.includesQpip, { amount: money(f.qpip) }) : null,
                  )}
                  {cell(index, f.tax, "tax")}
                  {cell(index, f.other, null)}
                  {cell(index, f.net, "all")}
                  {cell(index, f.employer, "all")}
                </tr>
              );
            })}
          </tbody>
          <tfoot>
            <tr className="border-t-2 border-border-strong font-semibold">
              <th scope="row" colSpan={2} className="px-2 py-2 text-start">
                {fm(vm.totals)}
              </th>
              {(["gross", "pension", "premiums", "tax", "other", "net", "employer"] as const).map(
                (key) => (
                  <td key={key} className="px-2 py-2 text-end tabular-nums whitespace-nowrap">
                    {money(total(key))}
                  </td>
                ),
              )}
            </tr>
          </tfoot>
        </table>
      </div>
      {maxima.length > 0 && (
        <div data-maxima="">
          <h3 className="text-sm font-semibold text-fg">{fm(vm.maximaTitle)}</h3>
          <ul className="list-disc ps-5 text-sm text-fg">
            {maxima.map(({ line, row }) => (
              <li key={`${line.id}-${row.code}`}>
                {maximumSentence(fm, locale, line.worker.name, row)}
              </li>
            ))}
          </ul>
        </div>
      )}
      <ExplainDrawer org={org} runId={runId} target={target} onClose={() => setTarget(null)} />
    </section>
  );
}
