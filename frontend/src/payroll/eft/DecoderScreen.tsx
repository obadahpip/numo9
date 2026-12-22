"use client";

/**
 * EFT file decoder (N-06-T10) — a developer / support page, `/o/:org/payroll/eft/decoder`.
 *
 * Choose a CPA 005 file (read in the browser) or paste it, **Decode**: the server re-parses it
 * with the same validator the builder uses (`POST /eft/decode`, nothing saved or logged) and the
 * page shows whether it is valid, the problems (record, field, what's wrong), and every record
 * field by field — positions and values — with each payment segment's amount and due date.
 */
import { Button } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { formatDay, formatMoney } from "../runs/format";
import { eftApi, type Decoded, type FieldShown } from "./eftApi";
import { em } from "./messages";

interface Props {
  org: string;
}

/** "105–134": the field's 1-based positions (not words: no translation). */
const positions = (f: FieldShown): string => [f.start, f.end].join("\u2013");
/** The raw value between guillemets so leading / trailing blanks stay visible. */
const quoted = (value: string): string => ["\u00ab", value, "\u00bb"].join("");

function FieldTable({ fields, caption }: Readonly<{ fields: FieldShown[]; caption: string }>) {
  const fm = useFormatMessage();
  return (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table className="w-full border-collapse text-left text-xs">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            <th scope="col" className="border-b border-border py-1 pr-2">
              {fm(em.colField)}
            </th>
            <th scope="col" className="border-b border-border py-1 pr-2">
              {fm(em.colPositions)}
            </th>
            <th scope="col" className="border-b border-border py-1">
              {fm(em.colValue)}
            </th>
          </tr>
        </thead>
        <tbody>
          {fields.map((f) => (
            <tr key={`${f.name}-${f.start}`} data-field={f.name}>
              <th scope="row" className="py-0.5 pr-2 font-normal text-fg-muted">
                {f.name}
              </th>
              <td className="py-0.5 pr-2 tabular-nums text-fg-muted">{positions(f)}</td>
              <td className="whitespace-pre py-0.5 font-mono text-fg">{quoted(f.value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function DecoderScreen({ org }: Readonly<Props>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Decoded | null>(null);
  const [error, setError] = useState("");
  const cents = (value: number | null) => formatMoney(locale, String((value ?? 0) / 100));

  const decode = async () => {
    if (!text || busy) return;
    setBusy(true);
    setError("");
    const answer = await eftApi.decode(org, text);
    setBusy(false);
    if (answer.status === 200) setResult(answer.body as Decoded);
    else setError(fm(em.unavailable));
  };

  return (
    <section aria-labelledby={`${id}-title`} className="flex flex-col gap-4 p-4" data-eft-decoder>
      <h1 id={`${id}-title`} className="text-xl font-semibold text-fg">
        {fm(em.decoderTitle)}
      </h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(em.decoderIntro)}</p>
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-file`} className="text-sm font-medium text-fg">
          {fm(em.decoderFile)}
        </label>
        <input
          id={`${id}-file`}
          type="file"
          accept=".txt,.dat,.cpa,text/plain"
          onChange={async (event) => {
            const chosen = event.target.files?.[0];
            if (chosen) setText(await chosen.text());
          }}
          className="text-sm text-fg"
        />
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-text`} className="text-sm font-medium text-fg">
          {fm(em.decoderPaste)}
        </label>
        <textarea
          id={`${id}-text`}
          value={text}
          rows={6}
          spellCheck={false}
          onChange={(event) => setText(event.target.value)}
          className="rounded-md border border-border bg-surface p-2 font-mono text-xs text-fg"
        />
      </div>
      <div>
        <Button variant="primary" disabled={!text || busy} onClick={() => void decode()}>
          {fm(em.decode)}
        </Button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      )}
      {result && (
        <section className="flex flex-col gap-3" aria-live="polite">
          <p
            role="status"
            data-decoder-result
            className={result.valid ? "text-sm text-fg-success" : "text-sm text-fg-danger"}
          >
            {result.valid
              ? fm(em.decoderValid, {
                  records: result.totals.records,
                  count: result.totals.credit_count,
                  total: cents(result.totals.credit_value),
                })
              : fm(em.decoderInvalid, { count: result.problems.length })}
          </p>
          {result.problems.length > 0 && (
            <ul className="list-disc pl-5 text-sm text-fg">
              {result.problems.map((p, n) => (
                <li key={`${p.record}-${p.field}-${n}`}>
                  {fm(em.problem, { record: p.record, field: p.field, message: p.message })}
                </li>
              ))}
            </ul>
          )}
          {result.records.map((record) => {
            const heading = fm(em.recordHeading, { record: record.record, type: record.type });
            return (
              <article
                key={record.record}
                data-record={record.type}
                className="flex flex-col gap-2 rounded-md border border-border p-3"
              >
                <h2 className="text-sm font-semibold text-fg">{heading}</h2>
                <FieldTable fields={record.fields} caption={heading} />
                {record.segments.map((segment) => {
                  const title = fm(em.segmentHeading, {
                    segment: segment.segment,
                    amount: cents(segment.amount_cents),
                    date: segment.due_date ? formatDay(locale, segment.due_date) : "—",
                  });
                  return (
                    <div key={segment.segment} className="flex flex-col gap-1 pl-3">
                      <h3 className="text-xs font-semibold text-fg">{title}</h3>
                      <FieldTable fields={segment.fields} caption={title} />
                    </div>
                  );
                })}
              </article>
            );
          })}
        </section>
      )}
    </section>
  );
}
