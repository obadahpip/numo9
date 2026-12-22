"use client";

/**
 * The ROE form (N-09-T09), `/o/:org/payroll/roe/:id`: the Record of Employment block by block, in
 * the sections the server's validation names (identification, employer, employee, pay period and
 * dates, insurable hours and earnings, reason, final pay), each with its **validation chip**
 * (✓ Complete / ⚠ Review / ✕ Fix — icon + word) and the messages of its blocks ("Block 15C — …":
 * the cause and the fix). Employer and employee blocks are read from the organisation and the
 * employee's profile (SIN masked) and say where to change them.
 *
 * A draft is edited in place: the blocks, the 15C pay periods (15B is worked out by the server from
 * the type's count) and the block 17 / 19 lines are saved together; the validation comes back with
 * the answer. Actions follow the status: Mark ready (refused with the problems listed), Back to
 * draft, Record submission… (serial number dialog), Start amended ROE; Download summary (PDF) and
 * Export for ROE Web (XML — only when complete and with the export permission, else disabled with
 * the reason).
 */
import { Button, Dialog } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { formatDay, formatMoney } from "../runs/format";
import { StatusChip, ValidationChip } from "./Chips";
import { roem } from "./messages";
import {
  refusalMessage,
  roeApi,
  roeScreenUrl,
  type BlockStatus,
  type Issue,
  type PayPeriod,
  type PaymentBlock,
  type PaymentLine,
  type Reference,
  type RoeDetail,
  type RoeFields,
} from "./roeApi";

const SEP = " · ";
const DASH = "—";
const SEP_CODE = " \u2014 ";
const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const LINK =
  "inline-flex min-h-11 items-center rounded-md border border-border px-3 text-sm font-bold text-fg";

const SECTION_TITLE = {
  identification: roem.sectionIdentification,
  employer: roem.sectionEmployer,
  employee: roem.sectionEmployee,
  period: roem.sectionPeriod,
  insurable: roem.sectionInsurable,
  reason: roem.sectionReason,
  final_pay: roem.sectionFinalPay,
} as const;

type SectionKey = keyof typeof SECTION_TITLE;
type FieldKey = keyof RoeFields;

const EDITABLE: FieldKey[] = [
  "payroll_reference",
  "pay_period_type",
  "first_day_worked",
  "last_day_paid",
  "final_pay_period_end",
  "occupation",
  "recall_code",
  "recall_date",
  "insurable_hours",
  "reason",
  "contact_name",
  "contact_phone",
  "comments",
  "language",
];

export function RoeFormScreen({ org, id }: Readonly<{ org: string; id: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const uid = useId();
  const [roe, setRoe] = useState<RoeDetail | null>(null);
  const [reference, setReference] = useState<Reference | null>(null);
  const [fields, setFields] = useState<RoeFields | null>(null);
  const [periods, setPeriods] = useState<PayPeriod[]>([]);
  const [lines, setLines] = useState<PaymentLine[]>([]);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [submitOpen, setSubmitOpen] = useState(false);
  const [serial, setSerial] = useState("");

  const take = useCallback((body: RoeDetail) => {
    setRoe(body);
    setFields(body.fields);
    setPeriods(body.pay_periods);
    setLines(body.payments);
  }, []);

  const load = useCallback(async () => {
    const [answer, ref] = await Promise.all([roeApi.get(org, id), roeApi.reference(org)]);
    if (answer.status === 200 && ref.status === 200) {
      take(answer.body);
      setReference(ref.body);
    } else setFailed(true);
  }, [org, id, take]);

  useEffect(() => {
    void load();
  }, [load]);

  if (failed) {
    return (
      <p role="alert" className="p-6 text-sm text-fg-danger">
        {fm(roem.unavailable)}
      </p>
    );
  }
  if (!roe || !reference || !fields) {
    return (
      <p role="status" className="p-6 text-sm text-fg-muted">
        {fm(roem.loading)}
      </p>
    );
  }
  const editable = roe.can.edit;
  const v = roe.validation;
  const set = (key: FieldKey, value: string) =>
    setFields((now) => (now ? { ...now, [key]: value } : now));
  const reason = reference.reasons.find((r) => r.code === fields.reason);
  const rule = reference.pay_period_types.find((t) => t.code === fields.pay_period_type);

  const answer = (status: number, body: unknown, done = "") => {
    if (status === 200 || status === 201) {
      take(body as RoeDetail);
      setNotice(done);
      setError("");
      return true;
    }
    setError(refusalMessage(body) || fm(roem.unavailable));
    return false;
  };

  const save = async () => {
    if (busy) return;
    setBusy(true);
    setNotice("");
    const patch: Record<string, unknown> = {};
    for (const key of EDITABLE) {
      const value = fields[key];
      patch[key] =
        value === "" && (key === "recall_date" || key === "insurable_hours") ? null : value;
    }
    if (fields.recall_code !== "Y") patch.recall_date = null;
    let result = await roeApi.update(org, roe.id, patch);
    if (result.status === 200) result = await roeApi.payPeriods(org, roe.id, periods);
    if (result.status === 200) result = await roeApi.payments(org, roe.id, lines);
    setBusy(false);
    answer(result.status, result.body, fm(roem.saved));
  };

  const act = async (action: "ready" | "draft" | "amend") => {
    if (busy) return;
    setBusy(true);
    setNotice("");
    const result = await roeApi.action(org, roe.id, action);
    setBusy(false);
    if (result.status === 400 && action === "ready") {
      setError(refusalMessage(result.body) || fm(roem.exportBlocked));
      await load();
      return;
    }
    if (action === "amend" && result.status === 201) {
      window.location.assign(roeScreenUrl(org, (result.body as RoeDetail).id));
      return;
    }
    answer(result.status, result.body, action === "ready" ? fm(roem.readyDone) : "");
  };

  const submit = async () => {
    if (busy) return;
    setBusy(true);
    const result = await roeApi.action(org, roe.id, "submit", { serial_number: serial });
    setBusy(false);
    if (
      answer(result.status, result.body, fm(roem.submittedDone, { serial: serial.toUpperCase() }))
    ) {
      setSubmitOpen(false);
    }
  };

  const issues = (blocks: string[]) => {
    const found: Issue[] = blocks.flatMap((b) => v.blocks[b]?.issues ?? []);
    if (!found.length) return null;
    return (
      <ul className="flex flex-col gap-1 text-sm">
        {found.map((issue) => (
          <li
            key={`${issue.block}-${issue.code}-${issue.field}-${issue.message}`}
            className={issue.severity === "error" ? "text-fg-danger" : "text-fg-warning"}
          >
            <span className="font-bold">{fm(roem.blockLine, { block: issue.block })}</span>
            {SEP}
            {issue.message}
          </li>
        ))}
      </ul>
    );
  };

  const input = (key: FieldKey, label: string, type = "text") => (
    <label className="flex flex-col gap-1 text-sm text-fg">
      {label}
      <input
        type={type}
        className={FIELD}
        disabled={!editable}
        value={fields[key] ?? ""}
        onChange={(e) => set(key, e.target.value)}
      />
    </label>
  );
  const select = (key: FieldKey, label: string, options: { value: string; label: string }[]) => (
    <label className="flex flex-col gap-1 text-sm text-fg">
      {label}
      <select
        className={FIELD}
        disabled={!editable}
        value={fields[key] ?? ""}
        onChange={(e) => set(key, e.target.value)}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
  const readOnly = (label: string, value: string) => (
    <div className="flex flex-col gap-1 text-sm">
      <span className="text-fg-muted">{label}</span>
      <span className="text-fg">{value || DASH}</span>
    </div>
  );

  const codesOf = (block: PaymentBlock) => reference.money_codes.filter((c) => c.block === block);
  const setLine = (index: number, change: Partial<PaymentLine>) =>
    setLines((now) => now.map((line, i) => (i === index ? { ...line, ...change } : line)));

  const body: Record<SectionKey, React.ReactNode> = {
    identification: (
      <div className="grid gap-3 md:grid-cols-3">
        {readOnly(fm(roem.serial), roe.serial_number || fm(roem.notYet))}
        {roe.amends
          ? readOnly(fm(roem.amendsLine, { serial: roe.amends.serial_number }), "")
          : null}
        {input("payroll_reference", fm(roem.payrollReference))}
      </div>
    ),
    employer: (
      <div className="grid gap-3 sm:grid-cols-2">
        {readOnly(
          fm(roem.employerName),
          [roe.employer.name, roe.employer.address, roe.employer.province, roe.employer.postal_code]
            .filter(Boolean)
            .join(SEP),
        )}
        {readOnly(fm(roem.rpAccount), roe.employer.rp_number)}
        <p className="text-xs text-fg-muted sm:col-span-2">{fm(roem.fromOrganisation)}</p>
      </div>
    ),
    employee: (
      <div className="grid gap-3 sm:grid-cols-2">
        {readOnly(
          fm(roem.employerName),
          [
            `${roe.employee.first_name} ${roe.employee.last_name}`.trim(),
            roe.employee.address,
            roe.employee.province,
            roe.employee.postal_code,
          ]
            .filter(Boolean)
            .join(SEP),
        )}
        {readOnly(fm(roem.sin), roe.employee.sin)}
        <p className="text-xs text-fg-muted sm:col-span-2">{fm(roem.fromWorker)}</p>
        {input("occupation", fm(roem.occupation))}
        {select("language", fm(roem.language), reference.languages)}
      </div>
    ),
    period: (
      <div className="grid gap-3 sm:grid-cols-2">
        {select(
          "pay_period_type",
          fm(roem.payPeriodType),
          reference.pay_period_types.map((t) => ({ value: t.code, label: t.name })),
        )}
        {input("first_day_worked", fm(roem.firstDay), "date")}
        {input("last_day_paid", fm(roem.lastDay), "date")}
        {input("final_pay_period_end", fm(roem.finalPeriod), "date")}
      </div>
    ),
    insurable: (
      <div className="flex flex-col gap-3">
        <div className="grid gap-3 sm:grid-cols-2">
          {input("insurable_hours", fm(roem.hours))}
          <div className="flex flex-col gap-1 text-sm">
            {readOnly(
              fm(roem.earnings),
              fields.insurable_earnings ? formatMoney(locale, fields.insurable_earnings) : "",
            )}
            {rule ? (
              <span className="text-xs text-fg-muted">
                {fm(roem.earningsHint, { count: rule.total_earnings_periods })}
              </span>
            ) : null}
          </div>
        </div>
        <h3 id={`${uid}-15c`} className="text-sm font-bold text-fg">
          {fm(roem.periodsTitle)}
        </h3>
        {rule ? (
          <p className="text-xs text-fg-muted">
            {fm(roem.periodsHint, { count: rule.earnings_periods })}
          </p>
        ) : null}
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table aria-labelledby={`${uid}-15c`} className="w-full max-w-md text-sm">
            <thead>
              <tr className="text-xs text-fg-muted">
                <th scope="col" className="text-start">
                  {fm(roem.period)}
                </th>
                <th scope="col" className="text-end">
                  {fm(roem.amount)}
                </th>
              </tr>
            </thead>
            <tbody>
              {periods.map((p, index) => (
                <tr key={p.period_number} className="border-t border-border">
                  <td>
                    {p.period_number === 1
                      ? fm(roem.periodFinal, { number: p.period_number })
                      : p.period_number}
                  </td>
                  <td className="text-end">
                    <input
                      inputMode="decimal"
                      className={`${FIELD} w-32 text-end`}
                      disabled={!editable}
                      aria-label={fm(roem.amountOf, { number: p.period_number })}
                      value={p.amount}
                      onChange={(e) =>
                        setPeriods((now) =>
                          now.map((row, i) =>
                            i === index ? { ...row, amount: e.target.value } : row,
                          ),
                        )
                      }
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {editable ? (
          <div className="flex gap-2">
            <Button
              onClick={() =>
                setPeriods((now) => [...now, { period_number: now.length + 1, amount: "0.00" }])
              }
              disabled={rule ? periods.length >= rule.earnings_periods : false}
            >
              {fm(roem.addPeriod)}
            </Button>
            {periods.length > 0 ? (
              <Button onClick={() => setPeriods((now) => now.slice(0, -1))}>
                {fm(roem.removeLast)}
              </Button>
            ) : null}
          </div>
        ) : null}
      </div>
    ),
    reason: (
      <div className="grid gap-3 sm:grid-cols-2">
        {select("recall_code", fm(roem.recall), reference.recall_codes)}
        {fields.recall_code === "Y" ? input("recall_date", fm(roem.recallDate), "date") : <span />}
        {select(
          "reason",
          fm(roem.reason),
          reference.reasons.map((r) => ({ value: r.code, label: r.code + SEP_CODE + r.name })),
        )}
        {input("contact_name", fm(roem.contactName))}
        {input("contact_phone", fm(roem.contactPhone), "tel")}
        <label className="flex flex-col gap-1 text-sm text-fg sm:col-span-2">
          {fm(roem.comments)}
          <textarea
            className={`${FIELD} min-h-20`}
            disabled={!editable}
            value={fields.comments}
            onChange={(e) => set("comments", e.target.value)}
          />
          {reason?.needs_comment ? (
            <span className="text-xs text-fg-muted">{fm(roem.commentRequired)}</span>
          ) : null}
        </label>
      </div>
    ),
    final_pay: (
      <div className="flex flex-col gap-3">
        <h3 id={`${uid}-lines`} className="text-sm font-bold text-fg">
          {fm(roem.linesTitle)}
        </h3>
        {lines.length === 0 ? <p className="text-sm text-fg-muted">{fm(roem.noLines)}</p> : null}
        {lines.map((line, index) => {
          const n = index + 1;
          const label = (field: string) => fm(roem.lineField, { field, number: n });
          return (
            <div key={line.id ?? `new-${n}`} className="flex flex-wrap items-end gap-2">
              <select
                className={FIELD}
                disabled={!editable}
                aria-label={label(fm(roem.block))}
                value={line.block}
                onChange={(e) =>
                  setLine(index, { block: e.target.value as PaymentBlock, code: "", period: "" })
                }
              >
                {reference.blocks.map((b) => (
                  <option key={b.value} value={b.value}>
                    {b.label}
                  </option>
                ))}
              </select>
              {line.block === "17B" ? null : (
                <select
                  className={FIELD}
                  disabled={!editable}
                  aria-label={label(fm(roem.code))}
                  value={line.code}
                  onChange={(e) => setLine(index, { code: e.target.value })}
                >
                  <option value="">{DASH}</option>
                  {codesOf(line.block).map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.code + SEP_CODE + c.name}
                    </option>
                  ))}
                </select>
              )}
              <input
                type="date"
                className={FIELD}
                disabled={!editable}
                aria-label={label(fm(roem.startDate))}
                value={line.start_date ?? ""}
                onChange={(e) => setLine(index, { start_date: e.target.value || null })}
              />
              {line.block === "17A" ? (
                <input
                  type="date"
                  className={FIELD}
                  disabled={!editable}
                  aria-label={label(fm(roem.endDate))}
                  value={line.end_date ?? ""}
                  onChange={(e) => setLine(index, { end_date: e.target.value || null })}
                />
              ) : null}
              <input
                inputMode="decimal"
                className={`${FIELD} w-32 text-end`}
                disabled={!editable}
                aria-label={label(fm(roem.amount))}
                value={line.amount}
                onChange={(e) => setLine(index, { amount: e.target.value })}
              />
              {line.block === "19" ? (
                <select
                  className={FIELD}
                  disabled={!editable}
                  aria-label={label(fm(roem.per))}
                  value={line.period}
                  onChange={(e) => setLine(index, { period: e.target.value })}
                >
                  <option value="">{DASH}</option>
                  {reference.periods.map((p) => (
                    <option key={p.value} value={p.value}>
                      {p.label}
                    </option>
                  ))}
                </select>
              ) : null}
              {editable ? (
                <Button onClick={() => setLines((now) => now.filter((_, i) => i !== index))}>
                  {fm(roem.removeLine, { number: n })}
                </Button>
              ) : null}
            </div>
          );
        })}
        {editable ? (
          <div>
            <Button
              onClick={() =>
                setLines((now) => [
                  ...now,
                  {
                    block: "17A",
                    code: "",
                    start_date: null,
                    end_date: null,
                    amount: "0.00",
                    period: "",
                  },
                ])
              }
            >
              {fm(roem.addLine)}
            </Button>
          </div>
        ) : null}
      </div>
    ),
  };

  const exportReason = !roe.can.export
    ? fm(roem.exportNoPermission)
    : v.valid
      ? ""
      : fm(roem.exportBlocked);

  return (
    <div className="flex max-w-5xl flex-col gap-4 p-6">
      <Link className="text-sm underline" href={roeScreenUrl(org)}>
        {fm(roem.back)}
      </Link>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">
          {fm(roem.formTitle, { name: roe.worker.name })}
        </h1>
        <StatusChip status={roe.status} />
      </div>
      <p className="text-sm text-fg-muted">
        {fm(roem.dueLine, { date: formatDay(locale, roe.due_on) })}
        {roe.serial_number ? SEP + fm(roem.serialLine, { serial: roe.serial_number }) : ""}
      </p>
      {roe.amendment ? (
        <Link className="text-sm underline" href={roeScreenUrl(org, roe.amendment.id)}>
          {fm(roem.amendmentOpen)}
        </Link>
      ) : null}

      <div
        role="status"
        className={`rounded-md border p-3 text-sm ${v.errors ? "border-fg-danger" : "border-border"}`}
      >
        {v.errors ? (
          <span className="font-bold text-fg-danger">
            {fm(roem.summaryErrors, { count: v.errors })}
          </span>
        ) : (
          <span className="font-bold text-fg-success">{fm(roem.summaryValid)}</span>
        )}
        {v.warnings ? (
          <span className="text-fg-warning">
            {SEP}
            {fm(roem.summaryWarnings, { count: v.warnings })}
          </span>
        ) : null}
      </div>
      {editable ? null : <p className="text-sm text-fg-muted">{fm(roem.readOnly)}</p>}

      {v.sections.map((section) => {
        const key = section.key as SectionKey;
        if (!(key in SECTION_TITLE)) return null;
        return (
          <section
            key={key}
            aria-labelledby={`${uid}-${key}`}
            data-section={key}
            className="flex flex-col gap-3 rounded-md border border-border p-4"
          >
            <div className="flex flex-wrap items-center gap-2">
              <h2 id={`${uid}-${key}`} className="text-base font-bold text-fg">
                {fm(SECTION_TITLE[key])}
              </h2>
              <ValidationChip status={section.status as BlockStatus} />
            </div>
            {issues(section.blocks)}
            {body[key]}
          </section>
        );
      })}

      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p role="status" className="text-sm text-fg">
          {notice}
        </p>
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        {editable ? (
          <Button variant="primary" disabled={busy} onClick={() => void save()}>
            {busy ? fm(roem.saving) : fm(roem.save)}
          </Button>
        ) : null}
        {roe.can.ready ? (
          <Button disabled={busy} onClick={() => void act("ready")}>
            {fm(roem.markReady)}
          </Button>
        ) : null}
        {roe.can.draft ? (
          <Button disabled={busy} onClick={() => void act("draft")}>
            {fm(roem.backToDraft)}
          </Button>
        ) : null}
        {roe.can.submit ? (
          <Button
            disabled={busy}
            onClick={() => {
              setSerial("");
              setSubmitOpen(true);
            }}
          >
            {fm(roem.recordSubmission)}
          </Button>
        ) : null}
        {roe.can.amend ? (
          <Button disabled={busy} onClick={() => void act("amend")}>
            {fm(roem.amend)}
          </Button>
        ) : null}
        <a className={LINK} href={roeApi.summaryUrl(org, roe.id)} download>
          {fm(roem.downloadSummary)}
        </a>
        {exportReason ? (
          <>
            <Button disabled aria-describedby={`${uid}-export`}>
              {fm(roem.exportXml)}
            </Button>
            <span id={`${uid}-export`} className="text-xs text-fg-muted">
              {exportReason}
            </span>
          </>
        ) : (
          <a className={LINK} href={roeApi.exportUrl(org, roe.id)} download>
            {fm(roem.exportXml)}
          </a>
        )}
      </div>

      <Dialog
        open={submitOpen}
        onOpenChange={(next) => !busy && setSubmitOpen(next)}
        title={fm(roem.submitTitle)}
        description={fm(roem.submitHelp)}
        closeLabel={fm(roem.cancel)}
        dismissible={!busy}
        footer={
          <>
            <Button onClick={() => setSubmitOpen(false)} disabled={busy}>
              {fm(roem.cancel)}
            </Button>
            <Button
              variant="primary"
              disabled={busy || !serial.trim()}
              onClick={() => void submit()}
            >
              {fm(roem.confirmSubmit)}
            </Button>
          </>
        }
      >
        <label className="flex flex-col gap-1 text-sm text-fg">
          {fm(roem.serialField)}
          <input
            className={FIELD}
            value={serial}
            onChange={(e) => setSerial(e.target.value)}
            autoComplete="off"
          />
        </label>
        {error && submitOpen ? (
          <p role="alert" className="text-sm text-fg-danger">
            {error}
          </p>
        ) : null}
      </Dialog>
    </div>
  );
}
