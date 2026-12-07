"use client";

/**
 * Review mappings — Tax codes, Contacts, Items and Fixed assets tabs (T-01-T28, wireframe 704).
 *
 * - **Tax codes** — each Xero rate with the Numo9 code versions it maps to and their effective
 *   dates; a zero rate asks "zero-rated or exempt?" (the answer is the change);
 * - **Contacts** — duplicate pairs as cards (Merge / Keep both), then each contact with what the
 *   import does (create / update with the changed fields / unchanged), its province and currency
 *   and a role picker (customer, supplier) inferred from the documents;
 * - **Items** — tracked or not, the inventory account, the opening quantity and value;
 * - **Fixed assets** — cost, in-service date and the CCA class picker with the suggestion's reason.
 *
 * Every row answers Accept / Skip; a change (exempt vs zero-rated, roles, CCA class, keep both)
 * is sent as the decision's final values.
 */
import { Badge, Button, Spinner } from "@numo9/ui";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { xeroImportApi, type Decision, type DecisionChange, type DecisionKind } from "./api";
import { xm } from "./messages";

export const CCA_CLASSES = [
  "1",
  "6",
  "8",
  "10",
  "10.1",
  "12",
  "13",
  "14.1",
  "17",
  "43",
  "46",
  "50",
  "53",
  "54",
  "55",
];

const STATE_LABELS = {
  pending: xm.statePending,
  accepted: xm.stateAccepted,
  changed: xm.stateChanged,
  skipped: xm.stateSkipped,
} as const;

interface Version {
  code: string;
  version: number;
  from: string;
  to: string | null;
}

type Fm = ReturnType<typeof useFormatMessage>;

export interface DecisionTabProps {
  org: string;
  batchId: string;
  kind: Exclude<DecisionKind, "account" | "gifi" | "column">;
}

export function DecisionTab({ org, batchId, kind }: DecisionTabProps) {
  const fm = useFormatMessage();
  const ids = useId();
  const [rows, setRows] = useState<Decision[] | null>(null);
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    const answer = await xeroImportApi
      .decisions(org, batchId, { kind, limit: 200 })
      .catch(() => null);
    if (answer?.status === 200) {
      setRows(
        kind === "tax"
          ? answer.body.results.filter((d) => !d.source_key.startsWith("account:"))
          : answer.body.results,
      );
    }
  }, [org, batchId, kind]);

  useEffect(() => {
    void load();
  }, [load]);

  const send = async (change: DecisionChange) => {
    const answer = await xeroImportApi.decide(org, batchId, change).catch(() => null);
    setNotice(
      answer?.status === 200
        ? fm(xm.bulkDone, { done: answer.body.updated })
        : fm(xm.loadFailedBody),
    );
    await load();
  };
  const accept = (d: Decision) => void send({ action: "accepted", ids: [d.id] });
  const skip = (d: Decision) => void send({ action: "skipped", ids: [d.id] });
  const change = (d: Decision, final: Record<string, unknown>) =>
    void send({ action: "changed", ids: [d.id], final: { ...d.suggestion, ...final } });

  if (!rows) {
    return (
      <p role="status">
        <Spinner /> {fm(xm.loading)}
      </p>
    );
  }
  const duplicates = rows.filter((d) => d.source_key.startsWith("duplicate:"));
  const others = rows.filter((d) => !d.source_key.startsWith("duplicate:"));

  return (
    <section className="grid gap-3">
      <p aria-live="polite">{notice}</p>
      {duplicates.map((d) => (
        <article
          key={d.id}
          className="rounded border border-border p-3"
          aria-labelledby={`${ids}-${d.id}`}
        >
          <h3 id={`${ids}-${d.id}`} className="font-semibold">
            {fm(xm.duplicateTitle)}
          </h3>
          <p>{d.reason}</p>
          {d.decision === "pending" ? (
            <div className="flex gap-2">
              <Button onClick={() => accept(d)}>{fm(xm.merge)}</Button>
              <Button variant="secondary" onClick={() => change(d, { action: "keep_both" })}>
                {fm(xm.keepBoth)}
              </Button>
            </div>
          ) : (
            <Badge tone="success">{fm(STATE_LABELS[d.decision])}</Badge>
          )}
        </article>
      ))}
      <ul className="grid gap-2">
        {others.map((d) => (
          <li key={d.id} className="rounded border border-border p-3" aria-label={d.source_key}>
            <Row decision={d} kind={kind} fm={fm} onChange={(final) => change(d, final)} />
            <p className="text-sm text-muted">{d.reason}</p>
            {d.decision === "pending" ? (
              <div className="mt-1 flex gap-1">
                <Button size="sm" onClick={() => accept(d)}>
                  {fm(xm.accept)}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => skip(d)}>
                  {fm(xm.skip)}
                </Button>
              </div>
            ) : (
              <Badge tone="success">{fm(STATE_LABELS[d.decision])}</Badge>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Row({
  decision,
  kind,
  fm,
  onChange,
}: {
  decision: Decision;
  kind: DecisionTabProps["kind"];
  fm: Fm;
  onChange: (final: Record<string, unknown>) => void;
}) {
  const s = decision.suggestion;
  if (kind === "tax") {
    const versions = (s.versions as Version[] | undefined) ?? [];
    return (
      <div className="grid gap-1">
        <p className="font-semibold">{decision.source_key}</p>
        <ul className="flex flex-wrap gap-2">
          {versions.map((v) => (
            <li key={`${v.code}-${v.version}`}>
              <Badge tone="info">
                {fm(xm.versionPill, { code: v.code, from: v.from, to: v.to ?? "…" })}
              </Badge>
            </li>
          ))}
        </ul>
        {s.question === "zero_rated_or_exempt" ? (
          <fieldset className="flex gap-3">
            <legend>{fm(xm.zeroOrExempt)}</legend>
            {(["exempt", "zero_rated"] as const).map((choice) => (
              <label key={choice}>
                <input
                  className="mr-1"
                  type="radio"
                  name={`${decision.id}-choice`}
                  defaultChecked={choice === "exempt"}
                  onChange={() =>
                    onChange({
                      codes: Object.fromEntries(
                        Object.keys((s.codes as Record<string, string>) ?? {}).map((side) => [
                          side,
                          `${side}.${choice}`,
                        ]),
                      ),
                      question: "",
                    })
                  }
                />
                {fm(choice === "exempt" ? xm.exempt : xm.zeroRated)}
              </label>
            ))}
          </fieldset>
        ) : null}
      </div>
    );
  }
  if (kind === "contact") {
    const values = (s.values as Record<string, string>) ?? {};
    const address = (s.address as Record<string, string>) ?? {};
    const roles = (s.roles as string[]) ?? [];
    return (
      <div className="grid gap-1">
        <p className="font-semibold">{values.display_name}</p>
        <p className="text-sm">
          {fm(xm.contactLine, {
            action: String(s.action),
            province: address.province ?? "—",
            currency: values.currency ?? "CAD",
          })}
        </p>
        <fieldset className="flex gap-3">
          <legend>{fm(xm.roles)}</legend>
          {(["customer", "supplier"] as const).map((role) => (
            <label key={role}>
              <input
                className="mr-1"
                type="checkbox"
                defaultChecked={roles.includes(role)}
                onChange={(event) =>
                  onChange({
                    roles: event.target.checked
                      ? [...roles, role]
                      : roles.filter((r) => r !== role),
                  })
                }
              />
              {fm(role === "customer" ? xm.customer : xm.supplier)}
            </label>
          ))}
        </fieldset>
      </div>
    );
  }
  if (kind === "item") {
    return (
      <p className="font-semibold">
        {fm(s.tracked ? xm.itemTracked : xm.itemService, {
          code: decision.source_key,
          name: String(s.name ?? ""),
          account: String(s.inventory_account ?? ""),
          quantity: String(s.opening_quantity ?? "0"),
          value: String(s.opening_value ?? "0.00"),
        })}
      </p>
    );
  }
  return (
    <div className="grid gap-1">
      <p className="font-semibold">
        {fm(xm.assetLine, {
          number: decision.source_key,
          name: String(s.name ?? ""),
          cost: String(s.cost ?? ""),
          date: String(s.in_service ?? ""),
        })}
      </p>
      <label className="grid w-48 gap-1">
        {fm(xm.ccaClass)}
        <select
          className="rounded border border-border p-1"
          defaultValue={String(s.cca_class ?? "")}
          onChange={(event) => onChange({ cca_class: event.target.value })}
        >
          <option value="">{fm(xm.noClass)}</option>
          {CCA_CLASSES.map((c) => (
            <option key={c} value={c}>
              {fm(xm.classOption, { class: c })}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
