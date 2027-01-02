"use client";

/**
 * Depreciation template versions (I-04-T10), `/o/:org/accounting/fixed-assets/templates`.
 *
 * - "Active by tax year": for each tax year, the version that applies at each level (organisation,
 *   practice) — the API's resolution (organisation → practice → seed, greatest tax year not after
 *   the year);
 * - the versions table: version, level and owner, tax year, status (text), the **Active** badge on
 *   the versions that apply for some tax year, the worked-example result, and the actions —
 *   Publish (drafts; a practice version only for whoever manages the practice's templates) and
 *   "Apply to existing assets…" (published): a dialog with the preview (each asset's before →
 *   after, nothing changes) and a confirm button that starts the background job;
 * - compare: tick two versions → "Compare the two versions" → row by row (same / changed /
 *   added / removed, the changed values side by side).
 */
import { Badge, Button, Dialog } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  firstMessage,
  templateImportUrl,
  templatesApi,
  type ApplyLine,
  type Comparison,
  type TemplateList,
  type TemplateRowData,
  type TemplateVersion,
} from "./api";
import { tvm as m } from "./messages";
import { methodText } from "./TemplateImportScreen";

const STATUS_TONE = { draft: "warning", published: "success", superseded: "neutral" } as const;
const ROW_TONE = {
  same: "neutral",
  changed: "warning",
  added: "success",
  removed: "danger",
} as const;

export function TemplateVersions({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const id = useId();
  const [data, setData] = useState<TemplateList | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [applying, setApplying] = useState<TemplateVersion | null>(null);
  const [lines, setLines] = useState<ApplyLine[] | null>(null);
  const [status, setStatus] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const result = await templatesApi.list(org);
    if (result.status === 200) setData(result.body);
    else setProblem(fm(m.failed, { reason: firstMessage(result.body) }));
  }, [org, fm]);

  useEffect(() => {
    void load();
  }, [load]);

  const byId = new Map((data?.results ?? []).map((v) => [v.id, v]));
  const labelOf = (versionId: string | null) => {
    const found = versionId ? byId.get(versionId) : undefined;
    return found ? found.label : fm(m.none);
  };
  const canPublish = (v: TemplateVersion) =>
    v.status === "draft" &&
    Boolean(data?.can_manage) &&
    (v.level === "organisation" || Boolean(data?.can_manage_practice));

  const publish = async (v: TemplateVersion) => {
    setBusy(true);
    setProblem("");
    const result = await templatesApi.publish(org, v.id);
    setBusy(false);
    if (result.status === 200) {
      setStatus(fm(m.published, { label: v.label }));
      await load();
      return;
    }
    setProblem(fm(m.failed, { reason: result.body.detail ?? firstMessage(result.body) }));
  };

  const openApply = async (v: TemplateVersion) => {
    setApplying(v);
    setLines(null);
    const result = await templatesApi.applyPreview(org, v.id);
    if (result.status === 200) setLines(result.body.lines);
    else setProblem(fm(m.failed, { reason: result.body.detail ?? firstMessage(result.body) }));
  };

  const confirmApply = async () => {
    if (!applying || !lines?.length) return;
    setBusy(true);
    const result = await templatesApi.apply(
      org,
      applying.id,
      lines.map((line) => line.asset_id),
    );
    setBusy(false);
    setApplying(null);
    if (result.status === 202) setStatus(fm(m.applyStarted));
    else setProblem(fm(m.failed, { reason: result.body.detail ?? firstMessage(result.body) }));
  };

  const compare = async () => {
    const [left, right] = picked;
    if (!left || !right) return;
    const result = await templatesApi.compare(org, left, right);
    if (result.status === 200) setComparison(result.body);
  };

  const toggle = (versionId: string) =>
    setPicked((current) =>
      current.includes(versionId)
        ? current.filter((x) => x !== versionId)
        : [...current, versionId].slice(-2),
    );

  const settings = (row: TemplateRowData | null) =>
    row ? `${methodText(fm, row)} · CCA ${row.cca_class_no}` : fm(m.none);
  const bookText = (values: Record<string, string | number | null>) =>
    methodText(fm, {
      book_method: values.book_method === "db" ? "db" : "sl",
      rate: values.book_rate === null ? null : String(values.book_rate),
      life_months: values.useful_life_months === null ? null : Number(values.useful_life_months),
    });
  const rowStatus = {
    same: m.rowSame,
    changed: m.rowChanged,
    added: m.rowAdded,
    removed: m.rowRemoved,
  };

  return (
    <div className="flex max-w-6xl flex-col gap-6" data-template-versions="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="page-title">{fm(m.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
        </div>
        <div className="flex gap-3 text-sm">
          <Link
            href={`/o/${encodeURIComponent(org)}/accounting/fixed-assets`}
            className="underline"
          >
            {fm(m.back)}
          </Link>
          {data?.can_manage ? (
            <Link href={templateImportUrl(org)} className="font-semibold underline">
              {fm(m.import)}
            </Link>
          ) : null}
        </div>
      </div>
      {problem ? (
        <p role="alert" className="text-sm text-fg-danger">
          {problem}
        </p>
      ) : null}
      {status ? (
        <p role="status" className="text-sm text-fg-success">
          {status}
        </p>
      ) : null}
      {data && data.results.length === 0 ? (
        <p className="n9-none" data-size="page">
          {fm(m.empty)}
        </p>
      ) : null}
      {data && data.active.length ? (
        <section aria-labelledby={`${id}-active`} className="flex flex-col gap-1">
          <h2 id={`${id}-active`} className="text-base font-semibold">
            {fm(m.activeHeading)}
          </h2>
          <ul className="text-sm" data-active-years="">
            {data.active.map((year) => (
              <li key={year.tax_year} data-active-year={year.tax_year}>
                {fm(m.activeLine, {
                  year: year.tax_year,
                  organisation: labelOf(year.organisation),
                  practice: labelOf(year.practice),
                })}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {data && data.results.length ? (
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-labelledby={`${id}-caption`}>
            <caption id={`${id}-caption`} className="sr-only">
              {fm(m.caption)}
            </caption>
            <thead>
              <tr className="border-b border-border text-fg-muted">
                <th scope="col" className="py-2 text-start">
                  <span className="sr-only">{fm(m.compare)}</span>
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(m.version)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(m.level)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(m.taxYear)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(m.status)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(m.selfTest)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(m.actions)}
                </th>
              </tr>
            </thead>
            <tbody>
              {data.results.map((v) => (
                <tr
                  key={v.id}
                  className="border-b border-border align-top"
                  data-version={v.id}
                  data-active={v.active ? "yes" : "no"}
                >
                  <td className="py-2">
                    <input
                      type="checkbox"
                      aria-label={fm(m.selectFor, { label: `${v.level_label} ${v.label}` })}
                      checked={picked.includes(v.id)}
                      onChange={() => toggle(v.id)}
                    />
                  </td>
                  <td className="py-2 font-semibold">
                    {v.label} {v.active ? <Badge tone="accent">{fm(m.activeBadge)}</Badge> : null}
                  </td>
                  <td className="py-2">
                    {fm(m.levelOwner, { level: v.level_label, owner: v.owner })}
                  </td>
                  <td className="py-2 tabular-nums">{v.tax_year}</td>
                  <td className="py-2">
                    <Badge tone={STATUS_TONE[v.status]}>{v.status_label}</Badge>
                  </td>
                  <td className="py-2">
                    {v.self_test.status === "passed" ? fm(m.passed) : fm(m.notPassed)}
                  </td>
                  <td className="py-2">
                    <div className="flex flex-wrap gap-2">
                      {canPublish(v) ? (
                        <Button size="sm" disabled={busy} onClick={() => void publish(v)}>
                          {fm(m.publish)}
                        </Button>
                      ) : null}
                      {v.status === "published" && data.can_manage ? (
                        <Button size="sm" disabled={busy} onClick={() => void openApply(v)}>
                          {fm(m.apply)}
                        </Button>
                      ) : null}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Button disabled={picked.length !== 2} onClick={() => void compare()}>
              {fm(m.compare)}
            </Button>
            {picked.length !== 2 ? (
              <span className="text-sm text-fg-muted">{fm(m.compareHint)}</span>
            ) : null}
          </div>
        </div>
      ) : null}
      {comparison ? (
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-labelledby={`${id}-compare`}>
            <caption id={`${id}-compare`} className="pb-2 text-start font-semibold">
              {fm(m.compareCaption, {
                left: `${comparison.left.level_label} ${comparison.left.label}`,
                right: `${comparison.right.level_label} ${comparison.right.label}`,
              })}
            </caption>
            <thead>
              <tr className="border-b border-border text-fg-muted">
                <th scope="col" className="py-2 text-start">
                  {fm(m.category)}
                </th>
                <th scope="col" className="py-2 text-start">
                  {comparison.left.label}
                </th>
                <th scope="col" className="py-2 text-start">
                  {comparison.right.label}
                </th>
                <th scope="col" className="py-2 text-start">
                  {fm(m.status)}
                </th>
              </tr>
            </thead>
            <tbody>
              {comparison.rows.map((row) => (
                <tr
                  key={row.category}
                  className="border-b border-border"
                  data-compare={row.category}
                >
                  <td className="py-2">{row.category}</td>
                  <td className="py-2">{settings(row.left)}</td>
                  <td className="py-2">{settings(row.right)}</td>
                  <td className="py-2">
                    <Badge tone={ROW_TONE[row.status]}>{fm(rowStatus[row.status])}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <Dialog
        open={applying !== null}
        onOpenChange={(open) => (open ? null : setApplying(null))}
        title={applying ? fm(m.applyTitle, { label: applying.label }) : ""}
        closeLabel={fm(m.close)}
        size="lg"
        footer={
          <Button
            variant="primary"
            disabled={busy || !lines?.length}
            onClick={() => void confirmApply()}
          >
            {fm(m.applyConfirm, { count: lines?.length ?? 0 })}
          </Button>
        }
      >
        <p className="text-sm text-fg-muted">{fm(m.applyIntro)}</p>
        {lines && lines.length === 0 ? <p className="mt-2 text-sm">{fm(m.applyNone)}</p> : null}
        <ul className="mt-2 flex flex-col gap-1 text-sm" data-apply-preview="">
          {(lines ?? []).map((line) => (
            <li key={line.asset_id}>
              {fm(m.applyLine, {
                number: line.number,
                name: line.name,
                before: bookText(line.before),
                after: bookText(line.after),
              })}
            </li>
          ))}
        </ul>
      </Dialog>
    </div>
  );
}
