"use client";

/**
 * Bulk edit bar of the items list (H-01-T22): for the selected items, set the category, the
 * sales tax code or the sales account, archive or make active again. The change runs as a
 * background job (POST inventory/items/bulk); the bar polls it and shows the totals and every
 * item that couldn't be changed, with its reason.
 */
import { Button } from "@numo9/ui";
import { useEffect, useState } from "react";

import { accountsApi, type Account } from "@/accounts/api";
import { apiRequest } from "@/auth/client";
import { useFormatMessage } from "@/i18n";
import { taxApi, type TaxCode } from "@/tax/api";

import { itemsApi, type Category } from "./api";
import { ibm } from "./bulkMessages";

export type BulkAction = "category" | "tax_codes" | "accounts" | "archive" | "reactivate";
const ACTIONS: BulkAction[] = ["category", "tax_codes", "accounts", "archive", "reactivate"];
const FIELD: Partial<Record<BulkAction, string>> = {
  category: "category",
  tax_codes: "sales_tax_code",
  accounts: "sales_account",
};
export const POLL_MS = 1000;

export interface BulkJob {
  id: string;
  status: string;
  done: boolean;
  counts: { succeeded: number; skipped: number; failed: number } | null;
  rows: { id: string; label: string; outcome: string; message: string }[];
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/inventory/items/bulk`;

export function ItemBulkEdit({
  org,
  ids,
  onDone,
}: Readonly<{ org: string; ids: string[]; onDone: () => void }>) {
  const fm = useFormatMessage();
  const [action, setAction] = useState<BulkAction>("category");
  const [value, setValue] = useState("");
  const [options, setOptions] = useState<{ id: string; label: string }[]>([]);
  const [job, setJob] = useState<BulkJob | null>(null);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    setValue("");
    if (action === "category")
      void itemsApi
        .categories(org)
        .then((r) =>
          setOptions(
            r.status === 200
              ? r.body.results.map((c: Category) => ({ id: c.id, label: c.full_name }))
              : [],
          ),
        );
    else if (action === "tax_codes")
      void taxApi
        .codes(org, { side: "sales" })
        .then((r) =>
          setOptions(
            r.status === 200
              ? r.body.results.map((c: TaxCode) => ({ id: c.id, label: c.name }))
              : [],
          ),
        );
    else if (action === "accounts")
      void accountsApi
        .list(org, "active")
        .then((r) =>
          setOptions(
            r.status === 200
              ? r.body.results
                  .filter((a: Account) => a.type === "revenue")
                  .map((a: Account) => ({ id: a.id, label: `${a.code} ${a.name}` }))
              : [],
          ),
        );
    else setOptions([]);
  }, [org, action]);

  useEffect(() => {
    if (!job || job.done) return;
    const timer = setTimeout(() => {
      void apiRequest<BulkJob>(`${base(org)}/${job.id}`).then((r) => {
        if (r.status === 200) {
          setJob(r.body);
          if (r.body.done) onDone();
        }
      });
    }, POLL_MS);
    return () => clearTimeout(timer);
  }, [org, job, onDone]);

  const start = async () => {
    setProblem("");
    const field = FIELD[action];
    const r = await apiRequest<BulkJob & Record<string, unknown>>(base(org), {
      method: "POST",
      body: { action, items: ids, values: field ? { [field]: value || null } : {} },
    });
    if (r.status === 202) setJob(r.body);
    else {
      const reason = Object.values(r.body ?? {})
        .flat()
        .find((v): v is string => typeof v === "string");
      setProblem(fm(ibm.refused, { reason: reason ?? "" }));
    }
  };

  const select = "min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg";
  return (
    <div className="flex flex-col gap-2" data-items-bulk="">
      <div className="flex flex-wrap items-end gap-2">
        <label className="flex flex-col gap-1 text-sm font-semibold">
          {fm(ibm.action)}
          <select
            className={select}
            value={action}
            onChange={(e) => setAction(e.target.value as BulkAction)}
          >
            {ACTIONS.map((a) => (
              <option key={a} value={a}>
                {fm(ibm.actionOption, { action: a })}
              </option>
            ))}
          </select>
        </label>
        {FIELD[action] ? (
          <label className="flex flex-col gap-1 text-sm font-semibold">
            {fm(ibm.value)}
            <select className={select} value={value} onChange={(e) => setValue(e.target.value)}>
              <option value="">{fm(ibm.none)}</option>
              {options.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.label}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        <Button variant="primary" disabled={Boolean(job && !job.done)} onClick={() => void start()}>
          {fm(ibm.apply, { count: ids.length })}
        </Button>
      </div>
      {problem ? (
        <p role="alert" className="text-sm text-fg-danger">
          {problem}
        </p>
      ) : null}
      {job ? (
        <div role="status" className="text-sm" data-bulk-result="">
          {job.done && job.counts ? (
            <>
              <p className="font-semibold">{fm(ibm.done, job.counts)}</p>
              <ul>
                {job.rows
                  .filter((r) => r.outcome === "failed")
                  .map((r) => (
                    <li key={r.id} className="text-fg-danger">
                      {fm(ibm.failedRow, { item: r.label || r.id, reason: r.message })}
                    </li>
                  ))}
              </ul>
              <Button size="sm" onClick={() => setJob(null)}>
                {fm(ibm.dismiss)}
              </Button>
            </>
          ) : (
            <p>{fm(ibm.running, { count: ids.length })}</p>
          )}
        </div>
      ) : null}
    </div>
  );
}
