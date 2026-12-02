"use client";

/**
 * Batches and expiry card of the inventory settings (H-06-T12, wireframe H-06.1 markers 4–5):
 * issuing an expired batch warns and allows (default) or is blocked; the expiry alert's days
 * before a batch with stock expires (0–365, default 30; sent daily to the bookkeepers). Changes
 * need `inventory.stock.post` and are audited. At `/o/:org/inventory/settings`.
 */
import { Button, Input, RadioGroup } from "@numo9/ui";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { refusal } from "./api";
import { trackingApi, type TrackingSettings } from "./trackingApi";
import { tm } from "./trackingMessages";

export function TrackingSettingsCard({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [settings, setSettings] = useState<TrackingSettings | null>(null);
  const [policy, setPolicy] = useState<"warn" | "block">("warn");
  const [days, setDays] = useState("30");
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");

  useEffect(() => {
    void trackingApi.settings(org).then((r) => {
      if (r.status !== 200) return;
      setSettings(r.body);
      setPolicy(r.body.expired_policy);
      setDays(String(r.body.expiry_alert_days));
    });
  }, [org]);

  if (!settings) return null;

  const save = async () => {
    setError("");
    setStatus("");
    const r = await trackingApi.saveSettings(org, {
      expired_policy: policy,
      expiry_alert_days: Number(days),
    });
    if (r.status === 200) setStatus(fm(tm.saved));
    else setError(refusal(r.body) || fm(tm.failed));
  };

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex max-w-2xl flex-col gap-4 rounded-lg border border-border bg-surface p-6"
      data-tracking-settings=""
    >
      <h2 id={`${ids}-title`} className="text-lg font-semibold text-fg">
        {fm(tm.settingsTitle)}
      </h2>
      <div className="flex flex-col gap-2">
        <span id={`${ids}-policy`} className="text-sm font-semibold text-fg">
          {fm(tm.policyLabel)}
        </span>
        <RadioGroup
          aria-labelledby={`${ids}-policy`}
          value={policy}
          onValueChange={(value) => setPolicy(value as "warn" | "block")}
          options={[
            { value: "warn", label: fm(tm.policyWarn) },
            { value: "block", label: fm(tm.policyBlock) },
          ]}
        />
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor={`${ids}-days`} className="text-sm font-semibold text-fg">
          {fm(tm.alertDays)}
        </label>
        <Input
          id={`${ids}-days`}
          className="max-w-24"
          inputMode="numeric"
          value={days}
          aria-describedby={`${ids}-help`}
          onChange={(e) => setDays(e.target.value)}
        />
        <p id={`${ids}-help`} className="text-sm text-fg-muted">
          {fm(tm.alertHelp)}
        </p>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      {status ? (
        <p role="status" className="text-sm text-fg-success">
          {status}
        </p>
      ) : null}
      <div>
        <Button variant="primary" onClick={() => void save()}>
          {fm(tm.save)}
        </Button>
      </div>
    </section>
  );
}
