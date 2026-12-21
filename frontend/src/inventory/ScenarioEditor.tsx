"use client";

/**
 * Price scenario editor (H-12-T12, wireframe H-12.3), `/o/:org/inventory/pricing/scenarios/:id`:
 * the scenario's name, status and the "Estimate" label, its baseline period and price list; a
 * change for the selected lines (or every line) — + / − %, + / − $, target margin % or target
 * price —, elasticity with its ⓘ explainer (default 0 = units unchanged) and the rounding rule;
 * the lines side by side, baseline → projected (units, revenue, variable costs, CM) with the new
 * price and signed deltas (a "+" / "−" sign and words for screen readers; colour only repeats them),
 * per-line change type / value and expected units for an item without baseline sales, and the
 * guard-rail warnings in words; a sticky totals bar and the projection disclaimer. "Save and
 * project" sends the edits (PATCH) and shows the new projection; "Project again" re-projects on
 * today's prices and costs; "Discard" ends a draft. An applied or discarded scenario is read-only.
 * The apply step (H-12-T13) opens from here.
 */
import {
  Badge,
  Button,
  Checkbox,
  Dialog,
  ErrorState,
  formatMoney,
  formatNumber,
  Input,
  Select,
  type AppLocale,
  type BadgeTone,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import {
  CHANGE_TYPES,
  deltaTone,
  diff,
  pctChange,
  pricingApi,
  ROUNDINGS,
  signed,
  type ChangeType,
  type LineChange,
  type Refusal,
  type Rounding,
  type Scenario,
  type ScenarioLine,
  type ScenarioPatch,
  type ScenarioStatus,
} from "./pricingApi";
import { pe, pm } from "./pricingMessages";

type Fm = ReturnType<typeof useFormatMessage>;

export const TYPE_LABELS: Record<ChangeType, MessageDescriptor> = {
  pct: pe.type_pct,
  amount: pe.type_amount,
  target_margin: pe.type_target_margin,
  target_price: pe.type_target_price,
};
export const ROUNDING_LABELS: Record<Rounding, MessageDescriptor> = {
  none: pe.round_none,
  "99": pe.round_99,
  "95": pe.round_95,
  "05": pe.round_05,
  whole: pe.round_whole,
};
export const STATUS: Record<ScenarioStatus, [MessageDescriptor, BadgeTone]> = {
  draft: [pe.statusDraft, "neutral"],
  applied: [pe.statusApplied, "success"],
  discarded: [pe.statusDiscarded, "neutral"],
};

/** Words for a delta, for screen readers: "up 12.50", "down 3.00", "unchanged". */
export function deltaWords(value: string | null | undefined, fm: Fm): string {
  const tone = deltaTone(value);
  if (tone === "neutral") return fm(pe.unchanged);
  const plain = String(value ?? "").replace(/^[-+]/, "");
  return fm(tone === "success" ? pe.up : pe.down, { value: plain });
}

/** The edits of the lines as a PATCH body (only what differs from the scenario). */
export function lineChanges(
  scenario: Scenario,
  edits: Record<string, Partial<LineChange>>,
): LineChange[] {
  return scenario.lines
    .filter((line) => edits[line.item.id])
    .map((line) => ({ item: line.item.id, ...edits[line.item.id] }));
}

export function Delta({ value, money }: Readonly<{ value: string | null; money?: boolean }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const tone = deltaTone(value);
  if (value === null || value === "") return <span>{fm(pm.notDefined)}</span>;
  const shown = money
    ? signed(value).replace(/[0-9.,]+/, (n) => formatMoney(n, { locale }))
    : signed(value);
  const colour = tone === "success" ? "text-success" : tone === "danger" ? "text-danger" : "";
  return (
    <span className={`tabular-nums ${colour}`} data-delta={tone}>
      <span aria-hidden="true">{shown}</span>
      <span className="sr-only">{deltaWords(value, fm)}</span>
    </span>
  );
}

function useFormat() {
  const locale = useLocale() as AppLocale;
  return {
    money: (value: string | null | undefined) =>
      value === null || value === undefined || value === "" ? "" : formatMoney(value, { locale }),
    number: (value: string | null | undefined) =>
      value === null || value === undefined ? "" : formatNumber(value, { locale }),
  };
}

function Arrow({ before, after }: Readonly<{ before: string; after: string }>) {
  const fm = useFormatMessage();
  return <span className="tabular-nums">{fm(pe.arrow, { before, after })}</span>;
}

export function ElasticityExplainer() {
  const fm = useFormatMessage();
  const [open, setOpen] = useState(false);
  return (
    <Dialog
      open={open}
      onOpenChange={setOpen}
      title={fm(pe.elasticityTitle)}
      closeLabel={fm(pe.close)}
      size="sm"
      trigger={
        <button
          type="button"
          className="ms-1 rounded-full px-1 text-fg-muted hover:text-fg"
          aria-label={fm(pe.explainElasticity)}
          data-explain="elasticity"
        >
          <span aria-hidden="true">{fm(pm.glyphInfo)}</span>
        </button>
      }
    >
      <p className="text-sm">{fm(pe.elasticityBody)}</p>
    </Dialog>
  );
}

interface Bulk {
  change_type: ChangeType;
  change_value: string;
  elasticity: string;
  rounding: Rounding;
}

export function ScenarioEditor({
  org,
  id,
  applyStep,
}: Readonly<{
  org: string;
  id: string;
  /** The apply step (H-12-T13), rendered for a draft. */
  applyStep?: (scenario: Scenario, onApplied: (next: Scenario) => void) => ReactNode;
}>) {
  const fm = useFormatMessage();
  const { money, number } = useFormat();
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [name, setName] = useState("");
  const [edits, setEdits] = useState<Record<string, Partial<LineChange>>>({});
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [bulk, setBulk] = useState<Bulk>({
    change_type: "pct",
    change_value: "0",
    elasticity: "0",
    rounding: "none",
  });
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  const show = (next: Scenario) => {
    setScenario(next);
    setName(next.name);
    setEdits({});
  };

  const load = useCallback(async () => {
    setLoadError(false);
    const result = await pricingApi.scenario(org, id);
    if (result.status === 200) show(result.body);
    else setLoadError(true);
  }, [org, id]);

  useEffect(() => {
    void load();
  }, [load]);

  const send = async (patch: ScenarioPatch, done?: MessageDescriptor) => {
    setBusy(true);
    const result = await pricingApi.update(org, id, patch);
    setBusy(false);
    if (result.status === 200) {
      show(result.body as Scenario);
      setStatus(done ? fm(done) : fm(pe.saved));
    } else setStatus((result.body as Refusal | null)?.detail || fm(pm.failed));
  };

  if (loadError)
    return (
      <main className="p-6">
        <ErrorState
          title={fm(pe.loadError)}
          retryLabel={fm(pm.retry)}
          onRetry={() => void load()}
        />
      </main>
    );
  if (!scenario)
    return (
      <main className="p-6">
        <p role="status">{fm(pm.loading)}</p>
      </main>
    );

  const draft = scenario.status === "draft";
  const totals = scenario.totals;
  const [statusLabel, statusTone] = STATUS[scenario.status];
  const edit = (line: ScenarioLine, change: Partial<LineChange>) =>
    setEdits((all) => ({ ...all, [line.item.id]: { ...all[line.item.id], ...change } }));
  const valueOf = <K extends keyof LineChange>(
    line: ScenarioLine,
    key: K,
    fallback: LineChange[K],
  ) => (edits[line.item.id]?.[key] ?? fallback) as LineChange[K];
  const save = () => {
    const patch: ScenarioPatch = { lines: lineChanges(scenario, edits) };
    if (name.trim() && name.trim() !== scenario.name) patch.name = name.trim();
    void send(patch);
  };
  const setOnLines = () => {
    const items = [...selected];
    void send({ set: { ...bulk, ...(items.length ? { items } : {}) } });
  };
  const project = async () => {
    setBusy(true);
    const result = await pricingApi.project(org, id);
    setBusy(false);
    if (result.status === 200) {
      show(result.body as Scenario);
      setStatus(fm(pe.saved));
    } else setStatus((result.body as Refusal | null)?.detail || fm(pm.failed));
  };
  const discard = async () => {
    const result = await pricingApi.discard(org, id);
    if (result.status === 200) {
      setStatus(fm(pe.discarded));
      void load();
    } else setStatus((result.body as Refusal | null)?.detail || fm(pm.failed));
  };
  const allSelected = scenario.lines.length > 0 && selected.size === scenario.lines.length;
  const toggle = (itemId: string, on: boolean) =>
    setSelected((all) => {
      const next = new Set(all);
      if (on) next.add(itemId);
      else next.delete(itemId);
      return next;
    });

  return (
    <main className="flex flex-col gap-4 p-6 pb-24" data-scenario-editor="">
      <Link href={`/o/${org}/inventory/pricing/scenarios`} className="text-sm text-link">
        {fm(pe.back)}
      </Link>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            {draft ? (
              <Input
                aria-label={fm(pe.name)}
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="text-xl font-bold"
              />
            ) : (
              <h1 className="text-2xl font-semibold tracking-tight text-fg">{scenario.name}</h1>
            )}
            <Badge tone={statusTone} data-status={scenario.status}>
              {fm(statusLabel)}
            </Badge>
            <Badge tone="warning" data-estimate="">
              {fm(pe.estimate)}
            </Badge>
          </div>
          {draft ? <h1 className="sr-only">{scenario.name}</h1> : null}
          <p className="text-sm text-fg-muted" data-testid="context">
            {fm(pe.context, {
              from: scenario.baseline.from,
              to: scenario.baseline.to,
              list: scenario.price_list
                ? `${scenario.price_list.name} (${scenario.price_list.currency})`
                : fm(pe.noList),
              source: scenario.source,
            })}
          </p>
          {scenario.projected_on ? (
            <p className="text-xs text-fg-muted">
              {fm(pe.projectedOn, { date: scenario.projected_on })}
            </p>
          ) : null}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" asChild>
            <Link href={`/o/${org}/inventory/pricing/scenarios?compare=${scenario.id}`}>
              {fm(pe.compare)}
            </Link>
          </Button>
          {draft ? (
            <>
              <Button variant="secondary" onClick={() => void project()} loading={busy}>
                {fm(pe.project)}
              </Button>
              <Button variant="danger" onClick={() => void discard()}>
                {fm(pe.discard)}
              </Button>
              {applyStep ? applyStep(scenario, show) : null}
            </>
          ) : null}
        </div>
      </header>

      {scenario.status === "applied" && scenario.applied ? (
        <p className="rounded-md bg-surface-muted p-3 text-sm" data-testid="read-only">
          {fm(pe.appliedNote, {
            list: scenario.applied.price_list.name,
            date: scenario.applied.from ?? "",
          })}
        </p>
      ) : null}
      {scenario.status === "discarded" ? (
        <p className="rounded-md bg-surface-muted p-3 text-sm" data-testid="read-only">
          {fm(pe.discardedNote)}
        </p>
      ) : null}

      {draft ? (
        <section
          aria-label={fm(pe.changeSelected)}
          className="flex flex-wrap items-end gap-3 rounded-md border border-border bg-surface-muted p-3"
        >
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-semibold text-fg-muted">{fm(pe.changeType)}</span>
            <Select
              aria-label={fm(pe.changeType)}
              value={bulk.change_type}
              onValueChange={(value) =>
                setBulk((b) => ({ ...b, change_type: value as ChangeType }))
              }
              options={CHANGE_TYPES.map((t) => ({ value: t, label: fm(TYPE_LABELS[t]) }))}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-semibold text-fg-muted">{fm(pe.changeValue)}</span>
            <Input
              inputMode="decimal"
              numeric
              value={bulk.change_value}
              onChange={(e) => setBulk((b) => ({ ...b, change_value: e.target.value }))}
            />
          </label>
          <div className="flex flex-col gap-1 text-sm">
            <span className="flex items-center font-semibold text-fg-muted">
              <label htmlFor="bulk-elasticity">{fm(pe.elasticity)}</label>
              <ElasticityExplainer />
            </span>
            <Input
              id="bulk-elasticity"
              inputMode="decimal"
              numeric
              value={bulk.elasticity}
              onChange={(e) => setBulk((b) => ({ ...b, elasticity: e.target.value }))}
            />
          </div>
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-semibold text-fg-muted">{fm(pe.rounding)}</span>
            <Select
              aria-label={fm(pe.rounding)}
              value={bulk.rounding}
              onValueChange={(value) => setBulk((b) => ({ ...b, rounding: value as Rounding }))}
              options={ROUNDINGS.map((r) => ({ value: r, label: fm(ROUNDING_LABELS[r]) }))}
            />
          </label>
          <Button variant="secondary" onClick={setOnLines} loading={busy}>
            {fm(pe.applySelected, { count: selected.size })}
          </Button>
        </section>
      ) : null}

      {status ? (
        <p role="status" className="text-sm">
          {status}
        </p>
      ) : null}

      <div className="overflow-x-auto rounded-md border border-border">
        <table className="w-full text-sm" data-testid="scenario-lines">
          <caption className="sr-only">{scenario.name}</caption>
          <thead>
            <tr className="text-fg-muted">
              {draft ? (
                <th scope="col" className="px-2 py-2">
                  <Checkbox
                    aria-label={fm(pe.selectAll)}
                    checked={allSelected}
                    onCheckedChange={(on) =>
                      setSelected(
                        on === true ? new Set(scenario.lines.map((l) => l.item.id)) : new Set(),
                      )
                    }
                  />
                </th>
              ) : null}
              {[pe.colItem, pe.colChange].map((h) => (
                <th key={h.id} scope="col" className="px-3 py-2 text-start">
                  {fm(h)}
                </th>
              ))}
              {[
                pe.colCurrent,
                pe.colNew,
                pe.colDeltaPrice,
                pe.colUnits,
                pe.colRevenue,
                pe.colVariable,
                pe.colCm,
                pe.colDeltaCm,
              ].map((h) => (
                <th key={h.id} scope="col" className="px-3 py-2 text-end">
                  {fm(h)}
                </th>
              ))}
              <th scope="col" className="px-3 py-2 text-start">
                {fm(pe.colChecks)}
              </th>
            </tr>
          </thead>
          <tbody>
            {scenario.lines.map((line) => {
              const item = `${line.item.code} ${line.item.name}`;
              const noBaseline = Number(line.baseline.units) <= 0;
              return (
                <tr
                  key={line.item.id}
                  className="border-t border-border align-top"
                  data-line={line.item.code}
                >
                  {draft ? (
                    <td className="px-2 py-2">
                      <Checkbox
                        aria-label={fm(pe.selectLine, { item })}
                        checked={selected.has(line.item.id)}
                        onCheckedChange={(on) => toggle(line.item.id, on === true)}
                      />
                    </td>
                  ) : null}
                  <th scope="row" className="px-3 py-2 text-start font-medium">
                    {item}
                    {line.item.status === "archived" ? (
                      <Badge tone="neutral" className="ms-2">
                        {fm(pe.archived)}
                      </Badge>
                    ) : null}
                  </th>
                  <td className="px-3 py-2">
                    {draft ? (
                      <div className="flex gap-1">
                        <Select
                          aria-label={fm(pe.lineChangeType, { item })}
                          value={valueOf(line, "change_type", line.change_type)}
                          onValueChange={(value) =>
                            edit(line, { change_type: value as ChangeType })
                          }
                          options={CHANGE_TYPES.map((t) => ({
                            value: t,
                            label: fm(TYPE_LABELS[t]),
                          }))}
                        />
                        <Input
                          aria-label={fm(pe.lineChangeValue, { item })}
                          inputMode="decimal"
                          numeric
                          className="w-24"
                          value={valueOf(line, "change_value", line.change_value) ?? ""}
                          onChange={(e) => edit(line, { change_value: e.target.value })}
                        />
                      </div>
                    ) : (
                      fm(pe.changeShown, {
                        type: fm(TYPE_LABELS[line.change_type]),
                        value: line.change_value,
                      })
                    )}
                    {draft && noBaseline ? (
                      <Input
                        aria-label={fm(pe.expectedUnits, { item })}
                        inputMode="decimal"
                        numeric
                        className="mt-1 w-24"
                        value={valueOf(line, "expected_units", line.expected_units) ?? ""}
                        onChange={(e) => edit(line, { expected_units: e.target.value || null })}
                      />
                    ) : null}
                  </td>
                  <td className="px-3 py-2 text-end tabular-nums">{money(line.current_price)}</td>
                  <td className="px-3 py-2 text-end font-semibold tabular-nums">
                    {money(line.projected.price)}
                  </td>
                  <td className="px-3 py-2 text-end">
                    <Delta value={line.delta_price} money />
                  </td>
                  <td className="px-3 py-2 text-end">
                    <Arrow
                      before={number(line.baseline.units)}
                      after={number(line.projected.units)}
                    />
                  </td>
                  <td className="px-3 py-2 text-end">
                    <Arrow
                      before={money(line.baseline.revenue)}
                      after={money(line.projected.revenue)}
                    />
                  </td>
                  <td className="px-3 py-2 text-end">
                    <Arrow
                      before={money(line.baseline.variable_costs)}
                      after={money(line.projected.variable_costs)}
                    />
                  </td>
                  <td className="px-3 py-2 text-end">
                    <Arrow before={money(line.baseline.cm)} after={money(line.projected.cm)} />
                  </td>
                  <td className="px-3 py-2 text-end">
                    <Delta value={line.delta_cm} money />
                  </td>
                  <td className="px-3 py-2">
                    {line.warnings.length ? (
                      <ul className="flex flex-col gap-1">
                        {line.warnings.map((w) => (
                          <li key={w.code} data-warning={w.code}>
                            <Badge tone={w.severity === "info" ? "info" : "warning"}>
                              {w.message}
                            </Badge>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <span className="text-fg-muted">{fm(pe.noWarnings)}</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {draft ? (
        <div>
          <Button onClick={save} loading={busy}>
            {fm(pe.save)}
          </Button>
        </div>
      ) : null}

      <p className="text-sm font-semibold text-warning" data-testid="disclaimer">
        {scenario.disclaimer}
      </p>

      {totals.baseline && totals.projected ? (
        <p
          className="sticky bottom-0 z-10 rounded-md bg-fg p-3 text-sm font-semibold text-surface"
          data-testid="scenario-totals"
        >
          {fm(pe.totals, {
            unitsBefore: number(totals.baseline.units),
            unitsAfter: number(totals.projected.units),
            revenueBefore: money(totals.baseline.revenue),
            revenueAfter: money(totals.projected.revenue),
            cmBefore: money(totals.baseline.cm),
            cmAfter: money(totals.projected.cm),
            delta: signed(diff(totals.projected.cm, totals.baseline.cm)),
            pct: pctChange(totals.projected.cm, totals.baseline.cm) || "none",
            warnings: totals.warnings ?? 0,
          })}
        </p>
      ) : null}
    </main>
  );
}
