"use client";

/**
 * Exceptions after the import (T-01-T47): the exceptions engine's findings and the importer's
 * own checks, most severe first, each with its explanation; "Create draft correcting journal"
 * makes the proposed correction a draft (never posted here).
 */
import { Badge, Button } from "@numo9/ui";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { xeroImportApi, type Batch, type ImportException } from "./api";
import { em } from "./exceptionsMessages";

const SEVERITY = { critical: em.critical, warning: em.warning, info: em.info } as const;
const TONE = { critical: "danger", warning: "warning", info: "neutral" } as const;

export function ImportExceptions({ org, batch }: { org: string; batch: Batch }) {
  const fm = useFormatMessage();
  const [items, setItems] = useState<ImportException[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [notes, setNotes] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    const answer = await xeroImportApi.exceptions(org, batch.id).catch(() => null);
    if (answer?.status === 200) setItems(answer.body.items);
  }, [org, batch.id]);

  useEffect(() => {
    void load();
  }, [load]);

  const check = async () => {
    setBusy(true);
    const answer = await xeroImportApi.checkExceptions(org, batch.id).catch(() => null);
    setBusy(false);
    if (answer?.status === 200) setItems(answer.body.items);
  };

  const fix = async (item: ImportException) => {
    const answer = await xeroImportApi.draftFix(org, batch.id, item.key).catch(() => null);
    const note =
      answer?.status === 201
        ? fm(em.drafted)
        : fm(em.refused, {
            reason: answer && "detail" in answer.body ? answer.body.detail : "",
          });
    setNotes((current) => ({ ...current, [item.key]: note }));
  };

  return (
    <section className="grid gap-3" aria-labelledby="import-exceptions">
      <div className="flex items-center gap-3">
        <h3 id="import-exceptions" className="font-semibold">
          {fm(em.title)}
        </h3>
        <Button size="sm" variant="secondary" loading={busy} onClick={() => void check()}>
          {fm(em.check)}
        </Button>
      </div>
      {items && items.length === 0 ? <p className="n9-none">{fm(em.none)}</p> : null}
      <ul className="grid gap-2">
        {(items ?? []).map((item) => (
          <li key={item.key} className="rounded border border-border p-3">
            <div className="flex items-center gap-2">
              <Badge tone={TONE[item.severity]}>{fm(SEVERITY[item.severity])}</Badge>
              <span className="font-medium">
                {fm(em.item, { rule: item.rule_name || item.rule, subject: item.subject })}
              </span>
            </div>
            <p className="text-sm">{item.explanation}</p>
            {item.can_fix ? (
              <Button size="sm" variant="secondary" onClick={() => void fix(item)}>
                {fm(em.draftFix)}
              </Button>
            ) : null}
            {notes[item.key] ? <p role="status">{notes[item.key]}</p> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
