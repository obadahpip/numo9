"use client";

/**
 * Reconciliation on the account page (F-05-T03 / T12): **Reconcile** opens the two-pane screen
 * when the account has reconciliation on; **Reconciliation settings** turns it on or off and sets
 * the opening reconciled balance, its date and the suggestion date window. Turned off, the
 * Reconcile link is hidden and nothing else changes (gap-27).
 */
import { Button, Dialog, Input, Switch } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useId, useState, type FormEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { reconcileApi, type ReconcileSettings } from "./api";
import { rs } from "./messages";

export function ReconcileSettingsAction({ org, account }: { org: string; account: string }) {
  const fm = useFormatMessage();
  const ids = useId();
  const [settings, setSettings] = useState<ReconcileSettings | null>(null);
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<ReconcileSettings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void reconcileApi.settings(org, account).then((result) => {
      if (!cancelled && result.status === 200 && typeof result.body.enabled === "boolean")
        setSettings(result.body);
    });
    return () => {
      cancelled = true;
    };
  }, [org, account]);

  if (!settings) return null;

  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (!draft) return;
    setBusy(true);
    setError(null);
    const result = await reconcileApi.updateSettings(org, account, {
      enabled: draft.enabled,
      opening_balance: draft.opening_balance || "0.00",
      opening_date: draft.opening_date || null,
      date_window: Number(draft.date_window),
    });
    setBusy(false);
    if (result.status === 200) {
      setSettings(result.body);
      setOpen(false);
    } else {
      const fields = Object.values(result.body).find((v) => Array.isArray(v)) as
        string[] | undefined;
      setError(result.body.detail ?? fields?.[0] ?? null);
    }
  };
  const set = (changes: Partial<ReconcileSettings>) =>
    setDraft((current) => (current ? { ...current, ...changes } : current));

  return (
    <>
      {settings.enabled ? (
        <Link
          href={`/o/${org}/banking/${account}/reconcile`}
          className="n9-press rounded-[0.8125rem] border border-border px-4 py-2 text-sm font-semibold text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
          data-reconcile-link=""
        >
          {fm(rs.reconcile)}
        </Link>
      ) : null}
      <Dialog
        open={open}
        onOpenChange={(next) => {
          setOpen(next);
          if (next) {
            setDraft(settings);
            setError(null);
          }
        }}
        trigger={
          <Button variant="ghost" data-reconcile-settings="">
            {fm(rs.open)}
          </Button>
        }
        title={fm(rs.title)}
        description={fm(rs.intro)}
        closeLabel={fm(rs.close)}
      >
        {draft ? (
          <form id={`${ids}-form`} className="flex flex-col gap-4" onSubmit={save}>
            <Switch
              label={fm(rs.enabled)}
              checked={draft.enabled}
              onCheckedChange={(enabled) => set({ enabled })}
            />
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="flex flex-col gap-1">
                <label htmlFor={`${ids}-balance`} className="text-xs font-medium text-fg-muted">
                  {fm(rs.openingBalance)}
                </label>
                <Input
                  id={`${ids}-balance`}
                  inputMode="decimal"
                  value={draft.opening_balance}
                  onChange={(e) => set({ opening_balance: e.target.value })}
                />
              </div>
              <div className="flex flex-col gap-1">
                <label htmlFor={`${ids}-date`} className="text-xs font-medium text-fg-muted">
                  {fm(rs.openingDate)}
                </label>
                <Input
                  id={`${ids}-date`}
                  type="date"
                  value={draft.opening_date ?? ""}
                  onChange={(e) => set({ opening_date: e.target.value || null })}
                />
              </div>
            </div>
            <p className="text-xs text-fg-muted">{fm(rs.openingHelp)}</p>
            <div className="flex flex-col gap-1">
              <label htmlFor={`${ids}-window`} className="text-xs font-medium text-fg-muted">
                {fm(rs.window)}
              </label>
              <Input
                id={`${ids}-window`}
                type="number"
                min={0}
                max={60}
                value={String(draft.date_window)}
                onChange={(e) => set({ date_window: Number(e.target.value) })}
                className="w-28"
              />
            </div>
            {error ? (
              <p role="alert" className="text-sm text-fg-danger">
                {error}
              </p>
            ) : null}
            <div className="flex justify-end gap-2">
              <Button variant="ghost" onClick={() => setOpen(false)}>
                {fm(rs.cancel)}
              </Button>
              <Button type="submit" loading={busy}>
                {fm(rs.save)}
              </Button>
            </div>
          </form>
        ) : null}
      </Dialog>
    </>
  );
}
