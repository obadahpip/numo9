"use client";

/**
 * Uninstall (W-02-T21): two clicks — Uninstall, then confirm in a dialog that says what stops
 * (access at once, syncing, webhooks) and what stays (everything the app created — the ledger
 * is append-only — and the history). Shortcut `U`. A toast confirms; the tile is available again.
 */
import { Button, Dialog, useToast } from "@numo9/ui";
import { useCallback, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { isError, uninstallApp, type AppDetail } from "./api";
import { d } from "./detailMessages";
import { useShortcut } from "./AppDetailScreen";
import { u } from "./uninstallMessages";

export function UninstallButton({
  org,
  app,
  onDone,
}: Readonly<{ org: string; app: AppDetail; onDone: (next: AppDetail) => void }>) {
  const fm = useFormatMessage();
  const { toast } = useToast();
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const show = useCallback(() => setOpen(true), []);
  useShortcut("u", show);

  const confirm = async () => {
    setSaving(true);
    setError("");
    const result = await uninstallApp(org, app.key);
    setSaving(false);
    if (result.status === 200 && !isError(result.body)) {
      setOpen(false);
      onDone(result.body);
      toast({ title: fm(u.done, { name: app.name }), tone: "success" });
    } else {
      setError(
        isError(result.body) && result.body.detail
          ? result.body.detail
          : fm(u.failed, { name: app.name }),
      );
    }
  };

  return (
    <>
      <Button variant="danger" onClick={show} aria-keyshortcuts="U">
        {fm(u.uninstall)}
      </Button>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title={fm(u.title, { name: app.name })}
        closeLabel={fm(d.close)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>
              {fm(d.cancel)}
            </Button>
            <Button variant="danger" onClick={() => void confirm()} disabled={saving}>
              {saving ? fm(u.working) : fm(u.confirm)}
            </Button>
          </>
        }
      >
        <div className="grid gap-4 sm:grid-cols-2" data-uninstall-dialog="">
          <section aria-labelledby="uninstall-stops">
            <h3 id="uninstall-stops" className="mb-1 font-semibold text-fg">
              {fm(u.stops)}
            </h3>
            <ul className="list-disc ps-5 text-fg" data-stops="">
              {app.stops_on_uninstall.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </section>
          <section aria-labelledby="uninstall-stays">
            <h3 id="uninstall-stays" className="mb-1 font-semibold text-fg">
              {fm(u.stays)}
            </h3>
            <ul className="list-disc ps-5 text-fg" data-stays="">
              {app.stays_on_uninstall.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </section>
        </div>
        {error ? (
          <p role="alert" className="mt-3 text-sm text-fg-danger">
            {error}
          </p>
        ) : null}
      </Dialog>
    </>
  );
}
