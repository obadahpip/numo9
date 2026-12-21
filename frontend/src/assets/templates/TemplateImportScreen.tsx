"use client";

/**
 * Depreciation template importer (I-04-T09), `/o/:org/accounting/fixed-assets/templates/import` —
 * three steps on the shared importer pattern (B-03, `ImportSteps`):
 *
 * 1. **Upload** — tax year, level (this organisation, or every client of the acting practice when
 *    the person may manage the practice's templates), the template file (CSV or XLSX) and, for a
 *    CSV, the worked-example CSV. "Read the file" runs a dry run (`POST templates/validate`).
 * 2. **Map columns** — each header of the classes sheet and of the worked example with the field
 *    it goes to (suggested from the headers, English and French); "Review" checks again with it.
 * 3. **Review** — totals, file problems, every error with its sheet, row, column and value
 *    ("Download errors as XLSX"), the classes read, and the worked-example self-test: green
 *    "Worked example reproduced to the cent" or the red diff table (year · expected · computed ·
 *    difference). "Save as draft version" (no errors) then "Publish for <year>" (self-test passed).
 *
 * Nothing is saved before "Save as draft version"; publishing never changes existing assets.
 */
import { Badge, Button, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { ImportSteps } from "@/imports/ImportSteps";

import {
  firstMessage,
  templatesApi,
  templatesUrl,
  type ImportField,
  type SelfTest,
  type TemplateDetail,
  type TemplateLevel,
  type TemplateRowData,
  type UploadInput,
  type ValidationReport,
} from "./api";
import { tim as m } from "./messages";

type Step = 1 | 2 | 3;

export function methodText(
  fm: ReturnType<typeof useFormatMessage>,
  row: Pick<TemplateRowData, "book_method" | "rate" | "life_months">,
): string {
  return row.book_method === "db"
    ? fm(m.rateLabel, { rate: Number(row.rate ?? 0).toString() })
    : fm(m.lifeLabel, { months: row.life_months ?? 0 });
}

function MappingList({
  headers,
  columns,
  fields,
  onChange,
}: Readonly<{
  headers: string[];
  columns: Record<string, string>;
  fields: ImportField[];
  onChange: (next: Record<string, string>) => void;
}>) {
  const fm = useFormatMessage();
  return (
    <ul className="grid gap-2 md:grid-cols-2">
      {headers.map((header) => (
        <li key={header} className="flex flex-wrap items-center gap-2 text-sm">
          <span className="w-48 max-w-full font-semibold break-words">{header}</span>
          <select
            aria-label={fm(m.columnFor, { header })}
            className="min-h-10 flex-1 rounded-md border border-border bg-surface px-2"
            value={columns[header] ?? ""}
            onChange={(event) => onChange({ ...columns, [header]: event.target.value })}
          >
            <option value="">{fm(m.ignore)}</option>
            {fields.map((f) => (
              <option key={f.key} value={f.key}>
                {f.required ? fm(m.required, { label: f.label }) : f.label}
              </option>
            ))}
          </select>
        </li>
      ))}
    </ul>
  );
}

export function SelfTestResult({ result }: Readonly<{ result: SelfTest }>) {
  const fm = useFormatMessage();
  const id = useId();
  const locale = useLocale() as AppLocale;
  const money = (value: string) => formatMoney(value, { locale, currency: "CAD" });
  if (result.status === "passed") {
    return (
      <p role="status" className="font-semibold text-fg-success" data-self-test="passed">
        {fm(m.passedMark, { text: fm(m.selfTestPassed) })}
      </p>
    );
  }
  if (result.status !== "failed") {
    return (
      <p role="alert" className="font-semibold text-fg-danger" data-self-test={result.status}>
        {result.status === "missing" ? fm(m.selfTestMissing) : result.message}
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-2" data-self-test="failed">
      <p role="alert" className="font-semibold text-fg-danger">
        {fm(m.selfTestFailed)}
      </p>
      <p className="text-sm text-fg-muted">{result.message}</p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-labelledby={`${id}-diff`}>
          <caption id={`${id}-diff`} className="sr-only">
            {fm(m.diffCaption)}
          </caption>
          <thead>
            <tr className="border-b border-border text-fg-muted">
              <th scope="col" className="py-2 text-start">
                {fm(m.year)}
              </th>
              <th scope="col" className="py-2 text-end">
                {fm(m.expected)}
              </th>
              <th scope="col" className="py-2 text-end">
                {fm(m.computed)}
              </th>
              <th scope="col" className="py-2 text-end">
                {fm(m.difference)}
              </th>
              <th scope="col" className="py-2 text-end">
                {fm(m.nbv)}
              </th>
              <th scope="col" className="py-2 text-start">
                <span className="sr-only">{fm(m.matches)}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {(result.lines ?? []).map((line) => (
              <tr
                key={line.year}
                className="border-b border-border"
                data-diff-year={line.year}
                data-ok={line.ok ? "yes" : "no"}
              >
                <td className="py-2 tabular-nums">{line.year}</td>
                <td className="py-2 text-end tabular-nums">{money(line.expected_charge)}</td>
                <td className="py-2 text-end tabular-nums">{money(line.computed_charge)}</td>
                <td className="py-2 text-end tabular-nums">{money(line.charge_difference)}</td>
                <td className="py-2 text-end tabular-nums">
                  {fm(m.nbvPair, {
                    expected: money(line.expected_nbv),
                    computed: money(line.computed_nbv),
                  })}
                </td>
                <td className="py-2">
                  <Badge tone={line.ok ? "success" : "danger"}>
                    {line.ok ? fm(m.matches) : fm(m.differs)}
                  </Badge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function TemplateImportScreen({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const id = useId();
  const [step, setStep] = useState<Step>(1);
  const [taxYear, setTaxYear] = useState(String(new Date().getFullYear()));
  const [scope, setScope] = useState<TemplateLevel>("organisation");
  const [practice, setPractice] = useState<{ id: string; name: string } | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [example, setExample] = useState<File | null>(null);
  const [report, setReport] = useState<ValidationReport | null>(null);
  const [columns, setColumns] = useState<Record<string, string>>({});
  const [exampleColumns, setExampleColumns] = useState<Record<string, string>>({});
  const [draft, setDraft] = useState<TemplateDetail | null>(null);
  const [published, setPublished] = useState(false);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void templatesApi.list(org).then((result) => {
      if (result.status === 200 && result.body.can_manage_practice) {
        setPractice(result.body.practice);
      }
    });
  }, [org]);

  const names = [fm(m.stepUpload), fm(m.stepMap), fm(m.stepReview)];
  const input = (mapped: boolean): UploadInput | null =>
    file
      ? {
          file,
          example,
          taxYear: Number(taxYear),
          scope,
          ...(mapped ? { columns, exampleColumns } : {}),
        }
      : null;

  const validate = async (mapped: boolean, next: Step) => {
    const body = input(mapped);
    if (!body) return;
    setBusy(true);
    setProblem("");
    const result = await templatesApi.validate(org, body);
    setBusy(false);
    if (result.status === 200 && Array.isArray(result.body.rows)) {
      setReport(result.body);
      setColumns(result.body.columns);
      setExampleColumns(result.body.example_columns);
      setDraft(null);
      setPublished(false);
      setStep(next);
      return;
    }
    setProblem(fm(m.failed, { reason: firstMessage(result.body) }));
  };

  const save = async () => {
    const body = input(true);
    if (!body) return;
    setBusy(true);
    setProblem("");
    const result = await templatesApi.save(org, body);
    setBusy(false);
    if (result.status === 201 && "number" in result.body) {
      setDraft(result.body as TemplateDetail);
      return;
    }
    setProblem(fm(m.failed, { reason: firstMessage(result.body) }));
  };

  const publish = async () => {
    if (!draft) return;
    setBusy(true);
    setProblem("");
    const result = await templatesApi.publish(org, draft.id);
    setBusy(false);
    if (result.status === 200) {
      setPublished(true);
      return;
    }
    setProblem(result.body.detail ?? firstMessage(result.body));
  };

  const downloadErrors = async () => {
    const body = input(true);
    if (!body) return;
    const url = await templatesApi.errorsXlsx(org, body);
    if (!url) return;
    const link = document.createElement("a");
    link.href = url;
    link.download = "template-errors.xlsx";
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  const sheetName = (sheet: string) =>
    sheet === "example" ? fm(m.sheetExample) : fm(m.sheetClasses);
  const errorCount = report ? report.errors.length + report.problems.length : 0;

  return (
    <div className="flex max-w-5xl flex-col gap-6" data-template-import="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(m.title)}</h1>
        <Link href={templatesUrl(org)} className="text-sm text-fg-link underline">
          {fm(m.back)}
        </Link>
      </div>
      <ImportSteps
        names={names}
        step={step}
        heading={fm(m.stepHeading, { n: step, name: names[step - 1] ?? "" })}
      />
      {problem ? (
        <p role="alert" className="text-sm text-fg-danger">
          {problem}
        </p>
      ) : null}

      {step === 1 ? (
        <section className="flex flex-col gap-4 rounded-md border border-border p-4">
          <p className="text-sm text-fg-muted [overflow-wrap:anywhere]">{fm(m.help)}</p>
          <label className="flex max-w-xs flex-col gap-1 text-sm font-semibold text-fg">
            {fm(m.taxYear)}
            <input
              type="number"
              min={2000}
              max={2100}
              className="min-h-10 rounded-md border border-border bg-surface px-2"
              value={taxYear}
              onChange={(event) => setTaxYear(event.target.value)}
            />
          </label>
          {practice ? (
            <fieldset className="flex flex-col gap-1 text-sm">
              <legend className="font-semibold">{fm(m.level)}</legend>
              <label className="flex items-center gap-2">
                <input
                  type="radio"
                  name={`${id}-level`}
                  checked={scope === "organisation"}
                  onChange={() => setScope("organisation")}
                />
                {fm(m.levelOrganisation)}
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="radio"
                  name={`${id}-level`}
                  checked={scope === "practice"}
                  onChange={() => setScope("practice")}
                />
                {fm(m.levelPractice, { practice: practice.name })}
              </label>
            </fieldset>
          ) : null}
          <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
            {fm(m.file)}
            <input
              className="max-w-full"
              type="file"
              accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
            {fm(m.exampleFile)}
            <input
              className="max-w-full"
              type="file"
              accept=".csv,text/csv"
              onChange={(event) => setExample(event.target.files?.[0] ?? null)}
            />
          </label>
          <div>
            <Button
              variant="primary"
              disabled={!file || busy}
              onClick={() => void validate(false, 2)}
            >
              {fm(m.next)}
            </Button>
          </div>
        </section>
      ) : null}

      {step === 2 && report ? (
        <section className="flex flex-col gap-4 rounded-md border border-border p-4">
          <h3 className="text-base font-semibold">{fm(m.classesColumns)}</h3>
          <MappingList
            headers={report.headers}
            columns={columns}
            fields={report.fields}
            onChange={setColumns}
          />
          {report.example_headers.length ? (
            <>
              <h3 className="text-base font-semibold">{fm(m.exampleColumns)}</h3>
              <MappingList
                headers={report.example_headers}
                columns={exampleColumns}
                fields={report.example_fields}
                onChange={setExampleColumns}
              />
            </>
          ) : null}
          <div className="flex gap-2">
            <Button disabled={busy} onClick={() => setStep(1)}>
              {fm(m.backStep)}
            </Button>
            <Button variant="primary" disabled={busy} onClick={() => void validate(true, 3)}>
              {fm(m.review)}
            </Button>
          </div>
        </section>
      ) : null}

      {step === 3 && report ? (
        <section className="flex flex-col gap-4 rounded-md border border-border p-4">
          <p role="status" className="text-sm font-semibold" data-template-totals="">
            {fm(m.totals, { valid: report.rows.length, errors: errorCount })}
          </p>
          {errorCount ? (
            <>
              <p className="text-sm text-fg-muted">{fm(m.fixFirst)}</p>
              <ul className="text-sm text-fg-danger">
                {report.problems.map((p) => (
                  <li key={`${p.sheet}-${p.code}-${p.message}`}>{p.message}</li>
                ))}
              </ul>
              {report.errors.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm" aria-labelledby={`${id}-errors`}>
                    <caption id={`${id}-errors`} className="sr-only">
                      {fm(m.errorsCaption)}
                    </caption>
                    <thead>
                      <tr className="border-b border-border text-fg-muted">
                        <th scope="col" className="py-2 text-start">
                          {fm(m.sheet)}
                        </th>
                        <th scope="col" className="py-2 text-start">
                          {fm(m.row)}
                        </th>
                        <th scope="col" className="py-2 text-start">
                          {fm(m.column)}
                        </th>
                        <th scope="col" className="py-2 text-start">
                          {fm(m.value)}
                        </th>
                        <th scope="col" className="py-2 text-start">
                          {fm(m.reason)}
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {report.errors.map((e, index) => (
                        <tr
                          key={`${e.sheet}-${e.row}-${e.field}-${index}`}
                          className="border-b border-border align-top"
                          data-error-row={e.row}
                        >
                          <td className="py-2">{sheetName(e.sheet)}</td>
                          <td className="py-2 tabular-nums">{e.row || ""}</td>
                          <td className="py-2">{e.column}</td>
                          <td className="py-2 break-words">{e.value}</td>
                          <td className="py-2 text-fg-danger">{e.message}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : null}
              <div>
                <Button onClick={() => void downloadErrors()}>{fm(m.downloadErrors)}</Button>
              </div>
            </>
          ) : null}
          {report.rows.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm" aria-labelledby={`${id}-rows`}>
                <caption id={`${id}-rows`} className="sr-only">
                  {fm(m.rowsCaption)}
                </caption>
                <thead>
                  <tr className="border-b border-border text-fg-muted">
                    <th scope="col" className="py-2 text-start">
                      {fm(m.row)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(m.category)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(m.method)}
                    </th>
                    <th scope="col" className="py-2 text-start">
                      {fm(m.cca)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {report.rows.map((row) => (
                    <tr key={row.category} className="border-b border-border">
                      <td className="py-2 tabular-nums">{row.row}</td>
                      <td className="py-2">{row.label || row.category}</td>
                      <td className="py-2">{methodText(fm, row)}</td>
                      <td className="py-2">{row.cca_class_no}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
          <SelfTestResult result={report.self_test} />
          {published ? (
            <p
              role="status"
              className="flex flex-wrap gap-1 text-sm text-fg-success"
              data-template-published=""
            >
              {fm(m.published)}
              <Link href={templatesUrl(org)} className="underline">
                {fm(m.back)}
              </Link>
            </p>
          ) : draft ? (
            <div className="flex flex-col gap-2">
              <p role="status" className="text-sm">
                {fm(m.saved, { number: draft.number, year: draft.tax_year })}
              </p>
              <div>
                <Button
                  variant="primary"
                  disabled={busy || !report.publishable}
                  onClick={() => void publish()}
                >
                  {fm(m.publish, { year: draft.tax_year })}
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex gap-2">
              <Button disabled={busy} onClick={() => setStep(2)}>
                {fm(m.backStep)}
              </Button>
              <Button variant="primary" disabled={busy || !report.ok} onClick={() => void save()}>
                {fm(m.save)}
              </Button>
            </div>
          )}
        </section>
      ) : null}
    </div>
  );
}
