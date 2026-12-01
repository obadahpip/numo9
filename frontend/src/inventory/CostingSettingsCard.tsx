"use client";

/**
 * Costing card of the inventory settings (H-05-T13, wireframe H-05.1): method (moving average,
 * the default, or FIFO — each explained in one line), location costing on / off, the effective
 * date (only the fiscal-year starts the server offers: first day of a fiscal year, never a date
 * with movements), what is in force and what is scheduled in plain words, the server's refusal as
 * sent, and the history of changes. At `/o/:org/inventory/settings`.
 */
import { Button, Checkbox, RadioGroup } from "@numo9/ui";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { refusal } from "./api";
import { costingApi, type CostingMethod, type CostingSettings, type Regime } from "./costingApi";
import { cm } from "./costingMessages";

function scope(regime: Pick<Regime, "per_location">): string {
  return regime.per_location ? "location" : "other";
}

export function CostingSettingsCard({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [settings, setSettings] = useState<CostingSettings | null>(null);
  const [method, setMethod] = useState<CostingMethod>("average");
  const [perLocation, setPerLocation] = useState(false);
  const [effective, setEffective] = useState("");
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  const reset = (body: CostingSettings) => {
    const next = body.scheduled[0] ?? body.current;
    setSettings(body);
    setMethod(next.method);
    setPerLocation(next.per_location);
    setEffective(body.scheduled[0]?.effective_from ?? body.fiscal_year_starts.at(-1) ?? "");
  };

  useEffect(() => {
    void costingApi.settings(org).then((r) => {
      if (r.status === 200) reset(r.body);
    });
  }, [org]);

  if (!settings) {
    return (
      <p role="status" className="text-sm text-fg-muted">
        {fm(cm.loading)}
      </p>
    );
  }

  const save = async () => {
    setBusy(true);
    setError("");
    setStatus("");
    const r = await costingApi.changeSettings(org, {
      method,
      per_location: perLocation,
      effective_from: effective,
    });
    setBusy(false);
    if (r.status === 200) {
      reset(r.body);
      setStatus(fm(cm.saved));
    } else {
      setError(refusal(r.body));
    }
  };

  const current = settings.current;
  const starts = Array.from(
    new Set([...settings.fiscal_year_starts, ...settings.scheduled.map((s) => s.effective_from)]),
  ).filter((d): d is string => Boolean(d));

  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <section
        aria-labelledby={`${ids}-title`}
        className="flex flex-col gap-5 rounded-lg border border-border bg-surface p-6"
        data-costing-card=""
      >
        <div>
          <h2 id={`${ids}-title`} className="text-lg font-semibold text-fg">
            {fm(cm.cardTitle)}
          </h2>
          <p className="text-sm text-fg-muted">{fm(cm.cardIntro)}</p>
        </div>
        <div className="flex flex-col gap-2">
          <span id={`${ids}-method`} className="text-sm font-semibold text-fg">
            {fm(cm.method)}
          </span>
          <RadioGroup
            aria-labelledby={`${ids}-method`}
            value={method}
            onValueChange={(value) => setMethod(value as CostingMethod)}
            options={[
              { value: "average", label: fm(cm.average), description: fm(cm.averageHelp) },
              { value: "fifo", label: fm(cm.fifo), description: fm(cm.fifoHelp) },
            ]}
          />
        </div>
        <div className="flex flex-col gap-1">
          <Checkbox
            label={fm(cm.perLocation)}
            checked={perLocation}
            onCheckedChange={(checked) => setPerLocation(checked === true)}
            data-per-location=""
          />
          <p className="ms-7 text-sm text-fg-muted">{fm(cm.perLocationHelp)}</p>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-date`} className="text-sm font-semibold text-fg">
            {fm(cm.effectiveFrom)}
          </label>
          {starts.length ? (
            <select
              id={`${ids}-date`}
              className="min-h-10 max-w-xs rounded-md border border-border bg-surface px-2 text-sm text-fg"
              value={effective}
              onChange={(e) => setEffective(e.target.value)}
            >
              {starts.map((day) => (
                <option key={day} value={day}>
                  {day}
                </option>
              ))}
            </select>
          ) : (
            <p className="text-sm text-fg-muted">{fm(cm.noStart)}</p>
          )}
          <p className="text-sm text-fg-muted">{fm(cm.effectiveHelp)}</p>
        </div>
        <div className="rounded-md bg-surface-muted p-4 text-sm" data-costing-summary="">
          <p className="font-semibold text-fg">
            {fm(cm.inForce, {
              method: current.method_label,
              scope: scope(current),
              since: current.effective_from ?? "none",
            })}
          </p>
          {settings.scheduled.map((next) => (
            <p key={next.effective_from} className="text-fg">
              {fm(cm.scheduled, {
                method: next.method_label,
                scope: scope(next),
                date: next.effective_from ?? "",
              })}
            </p>
          ))}
        </div>
        {error ? (
          <p
            role="alert"
            className="rounded-md border border-border-danger bg-surface-danger-subtle p-3 text-sm text-fg"
          >
            {error}
          </p>
        ) : null}
        {status ? (
          <p role="status" className="text-sm text-fg">
            {status}
          </p>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => reset(settings)} disabled={busy}>
            {fm(cm.cancel)}
          </Button>
          <Button variant="primary" onClick={() => void save()} disabled={busy || !effective}>
            {fm(cm.save)}
          </Button>
        </div>
      </section>
      <section
        aria-labelledby={`${ids}-history`}
        className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-6"
      >
        <h2 id={`${ids}-history`} className="text-base font-semibold text-fg">
          {fm(cm.history)}
        </h2>
        {settings.history.length ? (
          <ul className="flex flex-col gap-3 text-sm" data-costing-history="">
            {settings.history.map((row) => (
              <li key={`${row.effective_from}`} className="border-b border-border pb-2">
                <span className="me-2 font-semibold text-fg">{row.effective_from}</span>
                <span className="text-fg">
                  {fm(cm.historyRow, {
                    method: row.method_label,
                    scope: scope(row),
                    state: row.in_force ? "inForce" : "scheduled",
                    by: row.set_by ?? "none",
                  })}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-fg-muted">{fm(cm.noHistory)}</p>
        )}
        <p className="text-sm text-fg-muted">{fm(cm.auditNote)}</p>
      </section>
    </div>
  );
}
