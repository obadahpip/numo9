"use client";

/**
 * Analytics card of the inventory settings (H-10-T09, wireframe H-10.3 markers 6–10): the ABC
 * thresholds of Best sellers (class A and B %, C the rest) and the movement classes of Movement &
 * cover — Dead (days without a sale while stock is on hand), Slow (cover above), Fast (cover at
 * most) — the default window (30 / 90 / 180 / 365 days) and whether stock-out days are excluded
 * by default. Saved with `PUT …/inventory/analytics/settings` (permission
 * `inventory.analytics.manage`); the server's refusal is shown beside the field it names; every
 * change is audited — the History button opens the settings record's audit trail. At
 * `/o/:org/inventory/settings`.
 */
import { Button, Checkbox, formatNumber, Input, RadioGroup, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { RecordHistory } from "@/audit/RecordHistory";
import { useFormatMessage } from "@/i18n";

import { asm } from "./analyticsSettingsMessages";
import {
  movementApi,
  WINDOWS,
  type AnalyticsSettings,
  type Refusal,
  type Window,
} from "./movementCoverApi";

type Field = "abc_a" | "abc_b" | "dead_days" | "slow_cover_days" | "fast_cover_days";
const FIELDS: { field: Field; label: keyof typeof asm }[] = [
  { field: "dead_days", label: "dead" },
  { field: "slow_cover_days", label: "slow" },
  { field: "fast_cover_days", label: "fast" },
];

export function AnalyticsSettingsCard({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [settings, setSettings] = useState<AnalyticsSettings | null>(null);
  const [values, setValues] = useState<Record<Field, string>>({
    abc_a: "",
    abc_b: "",
    dead_days: "",
    slow_cover_days: "",
    fast_cover_days: "",
  });
  const [windowDays, setWindowDays] = useState<Window>(90);
  const [exclude, setExclude] = useState(false);
  const [error, setError] = useState<{ field?: string; detail: string } | null>(null);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  const reset = (body: AnalyticsSettings) => {
    setSettings(body);
    setValues({
      abc_a: body.abc_a,
      abc_b: body.abc_b,
      dead_days: String(body.dead_days),
      slow_cover_days: String(body.slow_cover_days),
      fast_cover_days: String(body.fast_cover_days),
    });
    setWindowDays(body.window);
    setExclude(body.exclude_stockouts);
  };
  useEffect(() => {
    void movementApi.settings(org).then((r) => {
      if (r.status === 200) reset(r.body);
    });
  }, [org]);

  if (!settings) {
    return (
      <p role="status" className="text-sm text-fg-muted">
        {fm(asm.loading)}
      </p>
    );
  }

  const save = async () => {
    setBusy(true);
    setError(null);
    setStatus("");
    const r = await movementApi.saveSettings(org, {
      abc_a: values.abc_a,
      abc_b: values.abc_b,
      dead_days: Number(values.dead_days),
      slow_cover_days: Number(values.slow_cover_days),
      fast_cover_days: Number(values.fast_cover_days),
      window: windowDays,
      exclude_stockouts: exclude,
    });
    setBusy(false);
    if (r.status === 200) {
      reset(r.body as AnalyticsSettings);
      setStatus(fm(asm.saved));
      return;
    }
    const body = (r.body ?? {}) as Refusal & Record<string, unknown>;
    // DRF field errors arrive as {field: [message]}; refusals as {code, detail, field}.
    const listed = Object.entries(body).find(([, value]) => Array.isArray(value));
    setError({
      field: body.field ?? listed?.[0],
      detail: body.detail || (listed ? String((listed[1] as unknown[])[0]) : "") || fm(asm.failed),
    });
  };

  const rest = 100 - Number(values.abc_a || 0) - Number(values.abc_b || 0);
  const errorId = `${ids}-error`;
  const field = (name: Field, label: string, width = "max-w-24") => {
    const wrong = error?.field === name;
    return (
      <div className="flex flex-col gap-1">
        <label htmlFor={`${ids}-${name}`} className="text-sm font-semibold text-fg">
          {label}
        </label>
        <Input
          id={`${ids}-${name}`}
          className={width}
          inputMode="decimal"
          value={values[name]}
          aria-invalid={wrong || undefined}
          aria-describedby={wrong ? errorId : undefined}
          onChange={(e) => setValues((all) => ({ ...all, [name]: e.target.value }))}
        />
        {wrong ? (
          <p id={errorId} role="alert" className="text-sm text-fg-danger">
            {error.detail}
          </p>
        ) : null}
      </div>
    );
  };

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex max-w-2xl flex-col gap-4 rounded-lg border border-border bg-surface p-6"
      data-analytics-settings=""
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 id={`${ids}-title`} className="text-lg font-semibold text-fg">
            {fm(asm.title)}
          </h2>
          <p className="text-sm text-fg-muted">{fm(asm.lead)}</p>
        </div>
        {settings.id ? (
          <RecordHistory
            org={org}
            type="inventory.AnalyticsSettings"
            id={settings.id}
            label={fm(asm.title)}
          />
        ) : null}
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="text-sm font-semibold text-fg">{fm(asm.abcHeading)}</legend>
        <div className="flex flex-wrap items-end gap-4">
          {field("abc_a", fm(asm.abcA))}
          {field("abc_b", fm(asm.abcB))}
          <p className="pb-2 text-sm" data-testid="abc-c">
            {fm(asm.abcC, { value: formatNumber(String(rest.toFixed(2)), { locale }) })}
          </p>
        </div>
      </fieldset>
      <fieldset className="flex flex-col gap-2">
        <legend className="text-sm font-semibold text-fg">{fm(asm.movementHeading)}</legend>
        {FIELDS.map(({ field: name, label }) => (
          <div key={name}>{field(name, fm(asm[label]))}</div>
        ))}
        <p className="text-sm text-fg-muted">{fm(asm.normalHelp)}</p>
      </fieldset>
      <div className="flex flex-col gap-2">
        <span id={`${ids}-window`} className="text-sm font-semibold text-fg">
          {fm(asm.windowHeading)}
        </span>
        <RadioGroup
          aria-labelledby={`${ids}-window`}
          value={String(windowDays)}
          onValueChange={(value) => setWindowDays(Number(value) as Window)}
          options={WINDOWS.map((days) => ({
            value: String(days),
            label: fm(asm.windowOption, { days }),
          }))}
        />
        <Checkbox
          checked={exclude}
          onCheckedChange={(value) => setExclude(value === true)}
          label={fm(asm.excludeStockouts)}
        />
      </div>
      {error &&
      !["abc_a", "abc_b", "dead_days", "slow_cover_days", "fast_cover_days"].includes(
        error.field ?? "",
      ) ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error.detail}
        </p>
      ) : null}
      {status ? (
        <p role="status" className="text-sm text-fg-success">
          {status}
        </p>
      ) : null}
      <p className="text-sm text-fg-muted">{fm(asm.auditNote)}</p>
      <div>
        <Button variant="primary" onClick={() => void save()} loading={busy}>
          {fm(asm.save)}
        </Button>
      </div>
    </section>
  );
}
