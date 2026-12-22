"use client";

/**
 * "Explain this deduction" (N-04-T25, wireframe n02-442 marker 3): a drawer showing how one
 * employee's source deductions were worked out — every formula variable of the calculation with
 * its value, the formula it comes from and the payroll tables (edition) used, step by step in the
 * order the engine runs (CPP / QPP, CPP2 / QPP2, EI, QPIP, federal, provincial, bonus method,
 * rounding), each variable named in words (trace labels, N-04-T27). It reads the stored trace (`GET …/lines/<line>/explain`, N-04-T24): nothing is
 * recalculated, so a posted run explains what it paid.
 *
 * Opened from an ⓘ next to a computed amount (the step of that amount opens first) or with the
 * `E` shortcut (`isExplainShortcut`). Accessible: a modal Radix drawer (focus trapped, Esc closes,
 * focus returns to the ⓘ), each step a disclosure with a captioned table, maxima and warnings in
 * words (never colour alone), the loading state announced.
 */
import { Badge, Button, Drawer } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { useFormatMessage, type FormatMessage, type MessageDescriptor } from "@/i18n";

import {
  explainApi,
  FOCUS_STEPS,
  stepAmount,
  type ExplainFocus,
  type Explanation,
  type MaximumReached,
  type TraceEntry,
} from "./explainApi";
import { xm } from "./explainMessages";
import { formatDay, formatMoney } from "./format";
import { variableLabel } from "./traceLabels";

export interface ExplainTarget {
  lineId: string;
  worker: string;
  focus: ExplainFocus;
}

const SUBJECTS: Record<ExplainFocus, MessageDescriptor> = {
  pension: xm.subjectPension,
  premiums: xm.subjectPremiums,
  tax: xm.subjectTax,
  all: xm.subjectAll,
};

export function subjectOf(fm: FormatMessage, focus: ExplainFocus): string {
  return fm(SUBJECTS[focus]);
}

const STEP_NAMES: Record<string, MessageDescriptor> = {
  inputs: xm.stepInputs,
  cpp: xm.stepCpp,
  cpp2: xm.stepCpp2,
  qpp: xm.stepQpp,
  qpp2: xm.stepQpp2,
  ei: xm.stepEi,
  qpip: xm.stepQpip,
  federal: xm.stepFederal,
  bonus: xm.stepBonus,
};

export function stepName(fm: FormatMessage, step: string, province: string): string {
  if (step === "provincial") {
    return province === "QC" ? fm(xm.stepQuebec) : fm(xm.stepProvincial, { province });
  }
  const descriptor = STEP_NAMES[step];
  return descriptor ? fm(descriptor) : step;
}

const CODES: Record<string, MessageDescriptor> = {
  cpp: xm.codeCpp,
  cpp2: xm.codeCpp2,
  qpp: xm.codeQpp,
  qpp2: xm.codeQpp2,
  ei: xm.codeEi,
  qpip: xm.codeQpip,
  federal_tax: xm.codeFederalTax,
  provincial_tax: xm.codeProvincialTax,
  quebec_tax: xm.codeQuebecTax,
};

/** An item code in words: `cpp` → "CPP", `ei_employer` → "Employer EI". */
export function codeName(fm: FormatMessage, code: string): string {
  if (code.endsWith("_employer")) {
    return fm(xm.employerOf, { name: codeName(fm, code.slice(0, -"_employer".length)) });
  }
  const descriptor = CODES[code];
  return descriptor ? fm(descriptor) : code;
}

const NOTES: Record<string, MessageDescriptor> = {
  "payroll.calc.pension_exempt.under_age": xm.noteUnderAge,
  "payroll.calc.pension_exempt.over_age": xm.noteOverAge,
  "payroll.calc.pension_exempt.election": xm.noteElection,
  "payroll.calc.pension_exempt.disability": xm.noteDisability,
  "payroll.calc.pension_exempt.not_withheld": xm.noteNotWithheld,
  "payroll.calc.not_withheld": xm.noteNotWithheld,
  "payroll.calc.ei_exempt": xm.noteEiExempt,
  "payroll.calc.ei_reduced_rate": xm.noteEiReducedRate,
  "payroll.calc.td1_exempt": xm.noteTd1Exempt,
  "payroll.calc.provincial_td1_exempt": xm.noteTd1Exempt,
  "payroll.calc.pension_plan_change": xm.notePlanChange,
  "payroll.calc.bonus_no_exemption": xm.noteBonusNoExemption,
  "payroll.calc.rounded": xm.noteRounded,
  "payroll.calc.negative_floored": xm.noteFloored,
  "people.td1.missing": xm.noteTd1Missing,
  "payroll.calc.prescribed_zone_amount": xm.notePrescribedZone,
  "payroll.calc.bonus_no_regular_pay": xm.noteBonusNoRegular,
  "payroll.calc.bonus_regular_estimate": xm.noteBonusEstimate,
};

/** A note or warning code in words (unknown codes are named, never hidden). */
export function noteText(fm: FormatMessage, code: string): string {
  if (/^payroll\.calc\.[a-z0-9]+_max_reached$/.test(code)) return fm(xm.noteMaxReached);
  const descriptor = NOTES[code];
  return descriptor ? fm(descriptor) : fm(xm.noteOther, { code });
}

/** The sentence of a maximum reached (§3.5 microcopy). */
export function maximumSentence(
  fm: FormatMessage,
  locale: string,
  worker: string,
  row: MaximumReached,
): string {
  return fm(xm.maximumReached, {
    worker,
    year: String(row.year ?? ""),
    plan: row.label,
    maximum: formatPlain(locale, row.maximum ?? row.deducted),
  });
}

/** Money without the currency sign, as in the T4127 tables: `4,230.45` / `4 230,45`. */
export function formatPlain(locale: string, value: string): string {
  return new Intl.NumberFormat(locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Number(value));
}

/** A trace value in the locale: decimals keep their precision (rates such as 0.0595), up to 6. */
export function formatTraceValue(fm: FormatMessage, locale: string, entry: TraceEntry): string {
  const { value, type } = entry;
  if (value === null || type === "null" || value === "") return fm(xm.none);
  if (type === "bool") return value ? fm(xm.yes) : fm(xm.no);
  if (type === "int") return new Intl.NumberFormat(locale).format(Number(value));
  if (type === "decimal") {
    const text = String(value);
    const decimals = text.includes(".") ? (text.split(".")[1] ?? "").replace(/0+$/, "").length : 0;
    return new Intl.NumberFormat(locale, {
      minimumFractionDigits: Math.min(Math.max(decimals, 0), 2),
      maximumFractionDigits: Math.min(Math.max(decimals, 2), 6),
    }).format(Number(text));
  }
  return String(value);
}

export function ExplainDrawer({
  org,
  runId,
  target,
  onClose,
}: Readonly<{
  org: string;
  runId: string;
  target: ExplainTarget | null;
  onClose: () => void;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const [explanation, setExplanation] = useState<Explanation | null>(null);
  const [failed, setFailed] = useState(false);
  const lineId = target?.lineId ?? null;

  useEffect(() => {
    if (!lineId) return;
    let live = true;
    setExplanation(null);
    setFailed(false);
    void explainApi.get(org, runId, lineId).then((answer) => {
      if (!live) return;
      if (answer.status === 200) setExplanation(answer.body);
      else setFailed(true);
    });
    return () => {
      live = false;
    };
  }, [org, runId, lineId]);

  const focus = target?.focus ?? "all";
  return (
    <Drawer
      open={target !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      title={fm(xm.title, { worker: target?.worker ?? "", subject: subjectOf(fm, focus) })}
      description={fm(xm.intro)}
      closeLabel={fm(xm.close)}
      size="lg"
    >
      <div data-explain-drawer="" className="flex flex-col gap-5">
        {failed ? (
          <p role="alert" className="text-fg-danger">
            {fm(xm.unavailable)}
          </p>
        ) : !explanation ? (
          <p role="status" className="text-fg-muted">
            {fm(xm.loading)}
          </p>
        ) : (
          <ExplanationBody explanation={explanation} focus={focus} locale={locale} />
        )}
      </div>
    </Drawer>
  );
}

function ExplanationBody({
  explanation,
  focus,
  locale,
}: Readonly<{ explanation: Explanation; focus: ExplainFocus; locale: string }>) {
  const fm = useFormatMessage();
  const id = useId();
  const focused = FOCUS_STEPS[focus];
  const [allOpen, setAllOpen] = useState(false);
  const lineEdition = explanation.edition?.name ?? "";

  if (explanation.status === "never_calculated") {
    return <p className="text-fg-muted">{fm(xm.neverCalculated)}</p>;
  }
  if (explanation.status === "not_calculated") {
    return (
      <p role="alert" className="font-medium text-fg-danger">
        {explanation.message || fm(xm.notCalculated)}
      </p>
    );
  }
  const employee = explanation.items.filter((row) => row.kind === "statutory");
  const employer = explanation.items.filter((row) => row.kind === "employer");
  const money = (value: string) => formatMoney(locale, value);
  return (
    <>
      {explanation.run.stale && (
        <p
          role="status"
          className="rounded-md border border-border p-2 font-medium text-fg-warning"
        >
          {fm(xm.stale)}
        </p>
      )}
      <dl aria-label={fm(xm.details)} className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        <dt className="text-fg-muted">{fm(xm.edition)}</dt>
        <dd className="font-medium" data-explain-edition="">
          {lineEdition || fm(xm.none)}
        </dd>
        <dt className="text-fg-muted">{fm(xm.payDate)}</dt>
        <dd>{formatDay(locale, explanation.run.pay_date)}</dd>
        <dt className="text-fg-muted">{fm(xm.province)}</dt>
        <dd>{explanation.province}</dd>
        {explanation.inputs?.periods ? (
          <>
            <dt className="text-fg-muted">{fm(xm.periods)}</dt>
            <dd>{explanation.inputs.periods}</dd>
          </>
        ) : null}
      </dl>

      <section aria-labelledby={`${id}-amounts`}>
        <h3 id={`${id}-amounts`} className="mb-2 text-base font-semibold">
          {fm(xm.amountsTitle)}
        </h3>
        <div className="grid gap-4 sm:grid-cols-2">
          {[
            [xm.deducted, employee],
            [xm.employerPaid, employer],
          ].map(([title, rows]) => (
            <div key={(title as MessageDescriptor).id}>
              <h4 className="text-fg-muted">{fm(title as MessageDescriptor)}</h4>
              <dl className="grid grid-cols-[1fr_auto] gap-x-4">
                {(rows as Explanation["items"]).map((row) => (
                  <div key={row.code} className="contents" data-explain-item={row.code}>
                    <dt>{codeName(fm, row.code)}</dt>
                    <dd className="text-end tabular-nums">{money(row.amount)}</dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
        </div>
      </section>

      {explanation.maxima.length > 0 && (
        <section aria-labelledby={`${id}-maxima`}>
          <h3 id={`${id}-maxima`} className="mb-2 text-base font-semibold">
            {fm(xm.maximaTitle)}
          </h3>
          <ul className="flex flex-col gap-2">
            {explanation.maxima.map((row) => (
              <li
                key={row.code}
                className="flex flex-wrap items-center gap-2"
                data-explain-max={row.code}
              >
                <Badge tone="info">{fm(xm.maximumBadge, { plan: row.label })}</Badge>
                <span>{maximumSentence(fm, locale, explanation.worker.name, row)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {explanation.warnings.length > 0 && (
        <section aria-labelledby={`${id}-warnings`}>
          <h3 id={`${id}-warnings`} className="mb-2 text-base font-semibold text-fg-warning">
            {fm(xm.warningsTitle)}
          </h3>
          <ul className="list-disc ps-5">
            {explanation.warnings.map((code) => (
              <li key={code} data-explain-warning={code}>
                {noteText(fm, code)}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby={`${id}-steps`} className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2">
          <h3 id={`${id}-steps`} className="text-base font-semibold">
            {fm(xm.stepsTitle)}
          </h3>
          <Button variant="secondary" size="sm" onClick={() => setAllOpen(true)}>
            {fm(xm.showAll)}
          </Button>
        </div>
        {explanation.steps.map(({ step, entries }) => {
          const name = stepName(fm, step, explanation.province);
          const amount = stepAmount(explanation, step);
          const open = allOpen || focused.length === 0 || focused.includes(step);
          return (
            <details
              key={step}
              open={open}
              data-explain-step={step}
              className="rounded-md border border-border"
            >
              <summary className="cursor-pointer px-3 py-2 font-medium">
                {amount === null ? name : fm(xm.stepWithAmount, { name, amount: money(amount) })}
              </summary>
              <div className="relative overflow-x-auto" data-table-scroll="">
                <table className="w-full text-sm">
                  <caption className="sr-only">{fm(xm.stepCaption, { name })}</caption>
                  <thead>
                    <tr className="text-fg-muted">
                      <th scope="col" className="px-3 py-1 text-start font-medium">
                        {fm(xm.colVariable)}
                      </th>
                      <th scope="col" className="px-3 py-1 text-end font-medium">
                        {fm(xm.colValue)}
                      </th>
                      <th scope="col" className="px-3 py-1 text-start font-medium">
                        {fm(xm.colFormula)}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {entries.map((entry, index) => (
                      <EntryRow
                        key={`${entry.variable}-${index}`}
                        entry={entry}
                        locale={locale}
                        lineEdition={lineEdition}
                        province={explanation.province}
                      />
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          );
        })}
      </section>
    </>
  );
}

function EntryRow({
  entry,
  locale,
  lineEdition,
  province,
}: Readonly<{ entry: TraceEntry; locale: string; lineEdition: string; province: string }>) {
  const fm = useFormatMessage();
  const label = variableLabel(fm, entry.step, entry.variable, province);
  return (
    <tr className="border-t border-border align-top" data-explain-variable={entry.variable}>
      <th scope="row" className="px-3 py-1 text-start font-normal">
        <span className="font-mono font-semibold">{entry.variable}</span>
        {label ? <span className="block text-fg-muted">{label}</span> : null}
      </th>
      <td className="px-3 py-1 text-end tabular-nums">{formatTraceValue(fm, locale, entry)}</td>
      <td className="px-3 py-1">
        <span className="block">{entry.formula}</span>
        {entry.working ? (
          <span className="block font-mono text-fg-muted">{entry.working}</span>
        ) : null}
        {entry.edition && entry.edition !== lineEdition ? (
          <span className="block text-fg-muted">
            {fm(xm.editionOf, { edition: entry.edition })}
          </span>
        ) : null}
        {entry.note ? (
          <span className="block font-medium" data-explain-note={entry.note}>
            {noteText(fm, entry.note)}
          </span>
        ) : null}
      </td>
    </tr>
  );
}
