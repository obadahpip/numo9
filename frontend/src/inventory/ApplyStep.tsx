"use client";

/**
 * Apply step of a price scenario (H-12-T13, wireframe H-12.5): a dialog with an explicit price list
 * (the scenario's by default) and effective date (tomorrow by default; old prices end the day
 * before), "Preview" → one row per line, price now → new price, from, old price ends and what will
 * happen (will change / new price / skipped with the reason), the guard-rail warnings repeated
 * and the permission named; "Apply n prices" → the result with the counts and a link to the audit
 * log of the apply (its audit batch). Live prices are unchanged until "Apply". A scenario of more
 * than 200 lines applies in the background (H-12-T15): the step follows the job's progress, then
 * shows the same result with one row per line.
 */
import { Badge, Button, Dialog, formatMoney, Input, Select, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import {
  pricingApi,
  type ApplyOutcome,
  type ApplyResult,
  type PriceListOption,
  type Refusal,
  type Scenario,
} from "./pricingApi";
import { pa, pm } from "./pricingMessages";

export const OUTCOMES: Record<ApplyOutcome, MessageDescriptor> = {
  will_change: pa.out_will_change,
  will_add: pa.out_will_add,
  changed: pa.out_changed,
  new: pa.out_new,
  skipped: pa.out_skipped,
  failed: pa.out_failed,
};

/** `day` + `days` as YYYY-MM-DD (calendar dates, no time zone shift). */
export function addDays(day: string, days: number): string {
  const [y, m, d] = day.split("-").map(Number);
  const date = new Date(Date.UTC(y!, m! - 1, d! + days));
  return date.toISOString().slice(0, 10);
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export function ApplyStep({
  org,
  scenario,
  onApplied,
  today,
  defaultOpen = false,
  pollMs = 1000,
}: Readonly<{
  org: string;
  scenario: Scenario;
  onApplied: (next: Scenario) => void;
  /** Today's date (YYYY-MM-DD); the default effective date is the day after. */
  today?: string;
  defaultOpen?: boolean;
  /** How often a background apply is polled (ms). */
  pollMs?: number;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (value: string | null) => (value === null ? "" : formatMoney(value, { locale }));
  const start = today ?? new Date().toISOString().slice(0, 10);
  const [open, setOpen] = useState(defaultOpen);
  const [lists, setLists] = useState<PriceListOption[]>([]);
  const [priceList, setPriceList] = useState(scenario.price_list?.id ?? "");
  const [date, setDate] = useState(addDays(start, 1));
  const [preview, setPreview] = useState<ApplyResult | null>(null);
  const [result, setResult] = useState<ApplyResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<{ done: number; total: number | null } | null>(null);

  useEffect(() => {
    if (!open || lists.length) return;
    void pricingApi.priceLists(org).then((r) => {
      if (r.status === 200) {
        setLists(r.body.results);
        if (!priceList) setPriceList(r.body.results.find((l) => l.is_default)?.id ?? "");
      }
    });
  }, [open, org, lists.length, priceList]);

  const chosen = lists.find((l) => l.id === priceList);
  const run = async (asPreview: boolean) => {
    setBusy(true);
    setError("");
    const response = await pricingApi.apply(org, scenario.id, {
      price_list: priceList,
      effective_from: date,
      preview: asPreview,
    });
    if (response.status === 202) {
      // H-12-T15: a large scenario applies as a background job — follow its progress.
      await follow((response.body as ApplyResult).job!.id);
      return;
    }
    setBusy(false);
    if (response.status !== 200) {
      setError((response.body as Refusal | null)?.detail || fm(pm.failed));
      return;
    }
    const body = response.body as ApplyResult;
    if (asPreview) setPreview(body);
    else {
      setResult(body);
      const next = await pricingApi.scenario(org, scenario.id);
      if (next.status === 200) onApplied(next.body);
    }
  };
  const follow = async (job: string) => {
    for (;;) {
      const polled = await pricingApi.applyJob(org, scenario.id, job);
      if (polled.status !== 200) {
        setBusy(false);
        setError((polled.body as Refusal | null)?.detail || fm(pm.failed));
        return;
      }
      const body = polled.body as ApplyResult;
      setProgress(body.job?.progress ?? null);
      if (body.job?.done) {
        setBusy(false);
        if (!body.applied) {
          setError(body.job.error || fm(pa.jobFailed));
          return;
        }
        setResult(body);
        const next = await pricingApi.scenario(org, scenario.id);
        if (next.status === 200) onApplied(next.body);
        return;
      }
      await wait(pollMs);
    }
  };
  const rows = (result ?? preview)?.rows ?? [];
  const warned = rows.filter((r) => r.warnings.length).length;
  const changes = preview ? preview.counts.changed + preview.counts.new : 0;

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) setPreview(null);
      }}
      title={fm(pa.title)}
      description={fm(pa.description)}
      closeLabel={fm(pa.close)}
      size="lg"
      trigger={<Button>{fm(pa.open)}</Button>}
      footer={
        result ? (
          <Button variant="secondary" onClick={() => setOpen(false)}>
            {fm(pa.close)}
          </Button>
        ) : (
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>
              {fm(pa.cancel)}
            </Button>
            <Button
              variant="secondary"
              onClick={() => void run(true)}
              loading={busy && !preview}
              disabled={!priceList || !date}
            >
              {fm(pa.preview)}
            </Button>
            <Button
              onClick={() => void run(false)}
              loading={busy && Boolean(preview)}
              disabled={!preview || changes === 0}
            >
              {fm(pa.confirm, { count: changes })}
            </Button>
          </>
        )
      }
    >
      <div className="flex flex-col gap-3" data-apply-step="">
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-semibold text-fg-muted">{fm(pa.priceList)}</span>
            <Select
              aria-label={fm(pa.priceList)}
              value={priceList}
              disabled={Boolean(result)}
              onValueChange={(value) => {
                setPriceList(value);
                setPreview(null);
              }}
              options={lists.map((l) => ({ value: l.id, label: `${l.name} (${l.currency})` }))}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-semibold text-fg-muted">{fm(pa.effectiveFrom)}</span>
            <Input
              type="date"
              value={date}
              min={start}
              disabled={Boolean(result)}
              onChange={(e) => {
                setDate(e.target.value);
                setPreview(null);
              }}
            />
          </label>
          {date ? (
            <p className="text-xs text-fg-muted" data-testid="old-end">
              {fm(pa.oldEnd, { date: addDays(date, -1) })}
            </p>
          ) : null}
        </div>
        {error ? (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        ) : null}
        {rows.length ? (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" data-testid="apply-preview">
              <caption className="sr-only">{fm(pa.title)}</caption>
              <thead>
                <tr className="text-fg-muted">
                  <th scope="col" className="px-2 py-1 text-start">
                    {fm(pa.colItem)}
                  </th>
                  <th scope="col" className="px-2 py-1 text-end">
                    {fm(pa.colOld)}
                  </th>
                  <th scope="col" className="px-2 py-1 text-end">
                    {fm(pa.colNew)}
                  </th>
                  <th scope="col" className="px-2 py-1 text-start">
                    {fm(pa.colFrom)}
                  </th>
                  <th scope="col" className="px-2 py-1 text-start">
                    {fm(pa.colOldEnds)}
                  </th>
                  <th scope="col" className="px-2 py-1 text-start">
                    {fm(pa.colResult)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr
                    key={row.item.id}
                    className="border-t border-border"
                    data-apply={row.item.code}
                  >
                    <th scope="row" className="px-2 py-1 text-start font-normal">
                      {row.item.code} {row.item.name}
                    </th>
                    <td className="px-2 py-1 text-end tabular-nums">
                      {row.old_price === null ? fm(pa.noPrice) : money(row.old_price)}
                    </td>
                    <td className="px-2 py-1 text-end font-semibold tabular-nums">
                      {money(row.new_price)}
                    </td>
                    <td className="px-2 py-1">{row.from}</td>
                    <td className="px-2 py-1">{row.old_ends ?? fm(pm.notDefined)}</td>
                    <td className="px-2 py-1">
                      <Badge
                        tone={
                          row.outcome === "failed"
                            ? "danger"
                            : row.outcome === "skipped"
                              ? "neutral"
                              : "info"
                        }
                      >
                        {fm(OUTCOMES[row.outcome])}
                      </Badge>
                      {row.reason ? <span className="ms-2 text-xs">{row.reason}</span> : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
        {warned && !result ? (
          <p className="rounded-md border border-warning bg-surface-subtle p-2 text-sm" role="note">
            {fm(pa.warned, { count: warned })}
          </p>
        ) : null}
        {!result ? <p className="text-xs text-fg-muted">{fm(pa.permission)}</p> : null}
        {progress && !result && !error ? (
          <p role="status" className="text-sm" data-testid="apply-progress">
            {fm(pa.background, { done: progress.done, total: progress.total ?? 0 })}
          </p>
        ) : null}
        {result ? (
          <div
            role="status"
            className="flex flex-col gap-1 rounded-md bg-surface-muted p-3 text-sm"
          >
            <p className="font-semibold" data-testid="apply-done">
              {fm(pa.done, {
                list: chosen?.name ?? scenario.price_list?.name ?? "",
                date,
                changed: result.counts.changed,
                added: result.counts.new,
                skipped: result.counts.skipped,
                failed: result.counts.failed,
              })}
            </p>
            {result.audit_batch ? (
              <Link
                href={`/o/${org}/settings/audit-log?batch=${result.audit_batch}`}
                className="text-link"
              >
                {fm(pa.audit)}
              </Link>
            ) : null}
          </div>
        ) : null}
      </div>
    </Dialog>
  );
}
