"use client";

/**
 * Import step (T-01-T44 / T46): "Import now" starts the import job (refused while the dry run
 * has rejects — the reason shown), shows where it is, then the reconciliation with Xero.
 */
import { Button } from "@numo9/ui";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { xeroImportApi, type Batch, type ImportState } from "./api";
import { Reconciliation } from "./Reconciliation";
import { tm } from "./tieoutMessages";

export interface ImportStepProps {
  org: string;
  batch: Batch;
  reload?: () => void;
  extra?: React.ReactNode;
}

export function ImportStep({ org, batch, reload, extra }: ImportStepProps) {
  const fm = useFormatMessage();
  const [state, setState] = useState<ImportState | null>(null);
  const [refusal, setRefusal] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const answer = await xeroImportApi.importState(org, batch.id).catch(() => null);
    if (answer?.status === 200) setState(answer.body);
  }, [org, batch.id]);

  useEffect(() => {
    void load();
  }, [load]);

  const start = async () => {
    setBusy(true);
    setRefusal("");
    const answer = await xeroImportApi.startImport(org, batch.id).catch(() => null);
    setBusy(false);
    if (answer?.status === 409 && "detail" in answer.body) setRefusal(answer.body.detail);
    await load();
    reload?.();
  };

  const status = state?.status ?? batch.status;
  return (
    <section className="grid gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={() => void start()} loading={busy} disabled={status === "finalised"}>
          {fm(tm.startImport)}
        </Button>
        {status === "importing" ? <p role="status">{fm(tm.importing)}</p> : null}
        {state?.counts && status !== "importing" ? (
          <p role="status">
            {fm(tm.imported, {
              created: state.counts.create,
              updated: state.counts.update,
              rejected: state.counts.reject,
            })}
          </p>
        ) : null}
        {refusal ? <p role="alert">{fm(tm.importRefused, { reason: refusal })}</p> : null}
      </div>
      {status === "imported" || status === "finalised" ? (
        <>
          <Reconciliation org={org} batch={batch} />
          {extra}
        </>
      ) : null}
    </section>
  );
}
