"use client";

/**
 * Reorder card (H-07-T12, wireframe H-07.1) on the item's Stock tab: one row per active location
 * with its reorder point, reorder quantity, max level, "use EOQ" and what the alert compares (on
 * hand or available), the location's stock now and a red **low-stock chip** when an alert is open
 * there. "Save rules" sends every row with a value (a row left empty has no rule: its rule is
 * removed) in one PUT; refusals show the API's message. Services and untracked items have none.
 */
import { Badge, Button, Checkbox, Input, Select } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  refusalText,
  reorderApi,
  type AlertBasis,
  type ItemRuleRow,
  type ItemRules,
  type RuleInput,
} from "./reorderApi";
import { rm } from "./reorderMessages";

interface Draft {
  location: string;
  reorder_point: string;
  reorder_qty: string;
  max_level: string;
  use_eoq: boolean;
  alert_on: AlertBasis;
}

export function draftOf(row: ItemRuleRow): Draft {
  return {
    location: row.location.id,
    reorder_point: row.rule?.reorder_point ?? "",
    reorder_qty: row.rule?.reorder_qty ?? "",
    max_level: row.rule?.max_level ?? "",
    use_eoq: row.rule?.use_eoq ?? false,
    alert_on: row.rule?.alert_on ?? "on_hand",
  };
}

/** The rules to send: rows with a reorder point or quantity typed; the others have no rule. */
export function rulesOf(drafts: Draft[]): RuleInput[] {
  return drafts
    .filter((d) => d.reorder_point.trim() !== "" || d.reorder_qty.trim() !== "")
    .map((d) => ({
      location: d.location,
      reorder_point: d.reorder_point.trim() || "0",
      reorder_qty: d.reorder_qty.trim() || "0",
      max_level: d.max_level.trim() || null,
      use_eoq: d.use_eoq,
      alert_on: d.alert_on,
    }));
}

const NUMBER = /^\d+(\.\d{1,6})?$/;

export function invalidFields(draft: Draft): string[] {
  return (["reorder_point", "reorder_qty", "max_level"] as const).filter(
    (field) => draft[field].trim() !== "" && !NUMBER.test(draft[field].trim()),
  );
}

export function LowStockChip({ point }: Readonly<{ point: string }>) {
  const fm = useFormatMessage();
  return (
    <Badge tone="danger" dot data-low-stock="">
      {fm(rm.lowChip, { point })}
    </Badge>
  );
}

export function ReorderCard({
  org,
  item,
  canManage = true,
}: Readonly<{ org: string; item: string; canManage?: boolean }>) {
  const fm = useFormatMessage();
  const [data, setData] = useState<ItemRules | null>(null);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const [saving, setSaving] = useState(false);

  const load = (body: ItemRules) => {
    setData(body);
    setDrafts(body.locations.map(draftOf));
  };
  useEffect(() => {
    void reorderApi.itemRules(org, item).then((r) => {
      if (r.status === 200) load(r.body);
    });
  }, [org, item]);

  if (!data) return null;
  if (!data.tracked) {
    return (
      <section aria-label={fm(rm.cardTitle)} className="rounded-lg border border-border p-4">
        <h2 className="text-lg font-semibold text-fg">{fm(rm.cardTitle)}</h2>
        <p className="text-sm text-fg-muted">{fm(rm.notTracked)}</p>
      </section>
    );
  }

  const set = (index: number, patch: Partial<Draft>) =>
    setDrafts((all) => all.map((d, i) => (i === index ? { ...d, ...patch } : d)));
  const invalid = drafts.some((d) => invalidFields(d).length > 0);
  const anyEoq = drafts.some((d) => d.use_eoq);
  const lowRows = data.locations.filter((row) => row.alert);

  const save = async () => {
    setSaving(true);
    setMessage(null);
    const result = await reorderApi.saveItemRules(org, item, rulesOf(drafts));
    setSaving(false);
    if (result.status === 200) {
      load(result.body);
      setMessage({ tone: "success", text: fm(rm.saved) });
    } else {
      setMessage({ tone: "danger", text: refusalText(result.body) });
    }
  };

  const cell = "px-2 py-2 align-middle";
  const fields = [
    ["reorder_point", rm.reorderPoint],
    ["reorder_qty", rm.reorderQty],
    ["max_level", rm.maxLevel],
  ] as const;

  return (
    <section
      aria-label={fm(rm.cardTitle)}
      className="flex flex-col gap-3 rounded-lg border border-border p-4"
      data-reorder-card=""
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-fg">{fm(rm.cardTitle)}</h2>
          <p className="text-sm text-fg-muted">{fm(rm.cardIntro)}</p>
        </div>
        {lowRows.length ? (
          <Link
            href={`/o/${org}/inventory/reorder`}
            className="text-sm font-semibold underline underline-offset-2"
          >
            {fm(rm.seeSuggestions)}
          </Link>
        ) : null}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[48rem] text-sm">
          <thead>
            <tr className="border-b border-border text-start text-xs text-fg-muted">
              <th className={`${cell} text-start`}>{fm(rm.location)}</th>
              {fields.map(([key, label]) => (
                <th key={key} className={`${cell} text-end`}>
                  {fm(label)}
                </th>
              ))}
              <th className={cell}>{fm(rm.useEoq)}</th>
              <th className={`${cell} text-start`}>{fm(rm.alertOn)}</th>
              <th className={`${cell} text-start`}>{fm(rm.stockNow)}</th>
            </tr>
          </thead>
          <tbody>
            {data.locations.map((row, index) => {
              const draft = drafts[index]!;
              const bad = invalidFields(draft);
              return (
                <tr
                  key={row.location.id}
                  className="border-b border-border"
                  data-location={row.location.code}
                >
                  <th scope="row" className={`${cell} text-start font-semibold text-fg`}>
                    {fm(rm.codeName, { code: row.location.code, name: row.location.name })}
                  </th>
                  {fields.map(([key, label]) => (
                    <td key={key} className={cell}>
                      <Input
                        numeric
                        inputMode="decimal"
                        aria-label={fm(rm.rowLabel, {
                          field: fm(label),
                          location: row.location.name,
                        })}
                        value={draft[key]}
                        invalid={bad.includes(key)}
                        disabled={!canManage}
                        onChange={(e) => set(index, { [key]: e.target.value })}
                      />
                    </td>
                  ))}
                  <td className={`${cell} text-center`}>
                    <Checkbox
                      aria-label={fm(rm.rowLabel, {
                        field: fm(rm.useEoq),
                        location: row.location.name,
                      })}
                      checked={draft.use_eoq}
                      disabled={!canManage}
                      onCheckedChange={(value) => set(index, { use_eoq: value === true })}
                    />
                  </td>
                  <td className={cell}>
                    <Select
                      aria-label={fm(rm.rowLabel, {
                        field: fm(rm.alertOn),
                        location: row.location.name,
                      })}
                      value={draft.alert_on}
                      disabled={!canManage}
                      onValueChange={(value) => set(index, { alert_on: value as AlertBasis })}
                      options={[
                        { value: "on_hand", label: fm(rm.onHand) },
                        { value: "available", label: fm(rm.available) },
                      ]}
                    />
                  </td>
                  <td className={cell}>
                    <div className="flex flex-col gap-1">
                      <span data-on-hand="">
                        {row.on_hand} {data.item.base_unit}
                      </span>
                      {row.alert ? (
                        <span title={fm(rm.openSince, { date: row.alert.opened_at.slice(0, 10) })}>
                          <LowStockChip point={row.alert.reorder_point} />
                        </span>
                      ) : null}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-fg-muted">{fm(rm.zeroHelp)}</p>
      {anyEoq ? <p className="text-xs text-fg-warning">{fm(rm.eoqPending)}</p> : null}
      {invalid ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(rm.invalidNumber)}
        </p>
      ) : null}
      {message ? (
        <p
          role={message.tone === "danger" ? "alert" : "status"}
          className={
            message.tone === "danger" ? "text-sm text-fg-danger" : "text-sm text-fg-success"
          }
        >
          {message.text}
        </p>
      ) : null}
      {canManage ? (
        <div className="flex justify-end">
          <Button variant="primary" disabled={saving || invalid} onClick={() => void save()}>
            {fm(rm.save)}
          </Button>
        </div>
      ) : null}
    </section>
  );
}
