"use client";

/**
 * Aging settings (K-03-T06): the organisation's buckets and basis, edited from the aged
 * receivables / payables report. Saving stores them (`PUT reports/aging/settings`) and re-runs
 * the report without its own bucket parameters, so the new columns show at once.
 */
import { Button, Input, Select } from "@numo9/ui";
import { useEffect, useState, type FormEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { agingApi, parseBuckets, type AgingSettings } from "./api";
import { am } from "./messages";

export const AGING_REPORTS = new Set([
  "aged_receivables_summary",
  "aged_receivables_detail",
  "aged_payables_summary",
  "aged_payables_detail",
]);

export function AgingSettingsPanel({ org, onSaved }: { org: string; onSaved: () => void }) {
  const fm = useFormatMessage();
  const [settings, setSettings] = useState<AgingSettings | null>(null);
  const [buckets, setBuckets] = useState("");
  const [basis, setBasis] = useState("due_date");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    void agingApi.settings(org).then((result) => {
      if (cancelled || result.status !== 200 || !Array.isArray(result.body?.buckets)) return;
      setSettings(result.body);
      setBuckets(result.body.buckets.join(", "));
      setBasis(result.body.basis);
    });
    return () => {
      cancelled = true;
    };
  }, [org]);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setStatus("");
    setError("");
    const result = await agingApi.saveSettings(org, {
      buckets: parseBuckets(buckets) ?? buckets,
      basis,
    });
    if (result.status === 200 && Array.isArray(result.body?.buckets)) {
      setSettings(result.body);
      setBuckets(result.body.buckets.join(", "));
      setStatus(fm(am.saved));
      onSaved();
    } else {
      setError(fm(am.saveFailed, { reason: result.body?.detail ?? "" }));
    }
  };

  return (
    <details className="rounded-lg border border-border bg-surface p-3" data-aging-settings="">
      <summary className="cursor-pointer text-sm font-semibold text-fg">{fm(am.settings)}</summary>
      <form
        onSubmit={save}
        aria-label={fm(am.settings)}
        className="mt-3 flex flex-wrap items-end gap-3"
      >
        <p className="w-full text-sm text-fg-muted">{fm(am.settingsBody)}</p>
        <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
          {fm(am.buckets)}
          <Input
            value={buckets}
            placeholder={fm(am.bucketsHint)}
            onChange={(e) => setBuckets(e.target.value)}
            data-aging-buckets=""
          />
        </label>
        <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
          {fm(am.ageBy)}
          <Select
            aria-label={fm(am.ageBy)}
            value={basis}
            onValueChange={setBasis}
            options={["due_date", "invoice_date"].map((b) => ({
              value: b,
              label: fm(am.ageByOption, { basis: b }),
            }))}
          />
        </label>
        <Button type="submit" variant="secondary" disabled={!settings}>
          {fm(am.save)}
        </Button>
        <p role="status" className="text-sm text-fg">
          {status}
        </p>
        {error ? (
          <p role="alert" className="w-full text-sm text-fg-danger">
            {error}
          </p>
        ) : null}
      </form>
    </details>
  );
}
