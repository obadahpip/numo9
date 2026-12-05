"use client";

/**
 * Cost accounts for KPIs (H-13-T07, wireframe H-13.3 markers 8–9): which accounts are **fixed
 * costs** (break-even units, margin of safety) and which are **variable costs** besides cost of
 * sales (contribution margin). Each list holds accounts (a parent counts with its sub-accounts)
 * or account groups (every account of an expense sub-type), shown as removable chips; the add
 * select offers what is in neither list (an account is fixed or variable, not both). Save sends
 * the whole mapping; a refused item shows its reason beside it and nothing is saved. The last
 * change comes from the audit log, with a link to the history. Used at
 * `/o/:org/reports/kpis/cost-accounts` and in the KPI dashboard's dialog.
 */
import { Button, CloseIcon } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { cm } from "./costAccountsMessages";
import {
  kpiApi,
  type CostAccountRef,
  type CostEntry,
  type CostKind,
  type CostMapping,
  type CostRefusal,
} from "./kpiApi";

const SELECT = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const KINDS: CostKind[] = ["fixed", "variable"];

/** An item of a list: `a:<account id>` or `g:<sub-type>`. */
type Token = string;

function tokensOf(data: CostMapping): Record<CostKind, Token[]> {
  const of = (kind: CostKind) =>
    data[kind].map((row) => (row.account ? `a:${row.account.id}` : `g:${row.subtype}`));
  return { fixed: of("fixed"), variable: of("variable") };
}

function entryOf(token: Token): CostEntry {
  return token.startsWith("a:") ? { account: token.slice(2) } : { subtype: token.slice(2) };
}

export function CostAccountsCard({
  org,
  onSaved,
}: Readonly<{ org: string; onSaved?: (data: CostMapping) => void }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [data, setData] = useState<CostMapping | null>(null);
  const [lists, setLists] = useState<Record<CostKind, Token[]>>({ fixed: [], variable: [] });
  const [failed, setFailed] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void kpiApi.costAccounts(org).then((r) => {
      if (r.status !== 200) {
        setFailed((r.body as CostRefusal | null)?.detail || fm(cm.unavailable));
        return;
      }
      setData(r.body);
      setLists(tokensOf(r.body));
    });
  }, [org, fm]);

  if (failed) {
    return (
      <p role="alert" className="text-sm text-fg-danger">
        {failed}
      </p>
    );
  }
  if (!data) return null;

  const accounts = new Map(data.choices.accounts.map((a) => [a.id, a]));
  for (const kind of KINDS) {
    for (const row of data[kind]) if (row.account) accounts.set(row.account.id, row.account);
  }
  const groups = new Map(data.choices.groups.map((g) => [g.subtype, g.label]));
  const accountLabel = (a: CostAccountRef) =>
    a.sub_accounts
      ? fm(cm.accountWithChildren, { code: a.code, name: a.name, count: a.sub_accounts })
      : fm(cm.account, { code: a.code, name: a.name });
  const label = (token: Token) => {
    if (token.startsWith("a:")) {
      const account = accounts.get(token.slice(2));
      return account ? accountLabel(account) : token;
    }
    return fm(cm.group, { label: groups.get(token.slice(2)) ?? token.slice(2) });
  };
  const used = new Set([...lists.fixed, ...lists.variable]);

  const save = async () => {
    setErrors({});
    setStatus("");
    setBusy(true);
    const r = await kpiApi.saveCostAccounts(org, {
      fixed: lists.fixed.map(entryOf),
      variable: lists.variable.map(entryOf),
    });
    setBusy(false);
    if (r.status === 200) {
      setData(r.body);
      setLists(tokensOf(r.body));
      setStatus(fm(cm.saved));
      onSaved?.(r.body);
      return;
    }
    const refusal = (r.body ?? {}) as CostRefusal;
    setErrors(refusal.errors ?? {});
    if (!refusal.errors) setStatus(refusal.detail || fm(cm.failed));
  };

  const history = new URLSearchParams({ object_type: "kpis.KpiCostAccount", from: "2000-01-01" });

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex max-w-2xl flex-col gap-5 rounded-lg border border-border bg-surface p-6"
      data-kpi-cost-accounts=""
    >
      <div className="flex flex-col gap-1">
        <h2 id={`${ids}-title`} className="text-lg font-semibold text-fg">
          {fm(cm.pageTitle)}
        </h2>
        <p className="text-sm text-fg-muted">{fm(cm.intro)}</p>
      </div>
      {KINDS.map((kind) => {
        const field = `${ids}-${kind}`;
        return (
          <fieldset key={kind} className="flex flex-col gap-2" data-cost-kind={kind}>
            <legend className="text-sm font-semibold text-fg">{fm(cm[kind])}</legend>
            {lists[kind].length === 0 ? (
              <p className="text-sm text-fg-muted">{fm(cm.none)}</p>
            ) : (
              <ul className="flex flex-col gap-1">
                {lists[kind].map((token, index) => {
                  const error = errors[`${kind}.${index}`];
                  const text = label(token);
                  return (
                    <li key={token} className="flex flex-col gap-0.5">
                      <span className="inline-flex w-fit items-center gap-2 rounded-full border border-border bg-surface-subtle px-3 py-1 text-sm">
                        {text}
                        <button
                          type="button"
                          className="min-h-6 min-w-6 rounded-full text-fg-muted hover:text-fg"
                          aria-label={fm(cm.remove, { item: text })}
                          onClick={() =>
                            setLists({ ...lists, [kind]: lists[kind].filter((t) => t !== token) })
                          }
                        >
                          <CloseIcon />
                        </button>
                      </span>
                      {error ? (
                        <span className="text-sm text-fg-danger" data-cost-error="">
                          {error}
                        </span>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            )}
            <label htmlFor={field} className="text-sm text-fg-muted">
              {fm(cm.add)}
            </label>
            <select
              id={field}
              className={SELECT}
              value=""
              onChange={(e) => {
                if (e.target.value)
                  setLists({ ...lists, [kind]: [...lists[kind], e.target.value] });
              }}
            >
              <option value="">{fm(cm.addPlaceholder)}</option>
              <optgroup label={fm(cm.accountsGroup)}>
                {data.choices.accounts
                  .filter((a) => !used.has(`a:${a.id}`))
                  .map((a) => (
                    <option key={a.id} value={`a:${a.id}`}>
                      {accountLabel(a)}
                    </option>
                  ))}
              </optgroup>
              <optgroup label={fm(cm.groupsGroup)}>
                {data.choices.groups
                  .filter((g) => !used.has(`g:${g.subtype}`))
                  .map((g) => (
                    <option key={g.subtype} value={`g:${g.subtype}`}>
                      {fm(cm.group, { label: g.label })}
                    </option>
                  ))}
              </optgroup>
            </select>
          </fieldset>
        );
      })}
      <p className="text-sm text-fg-muted">{fm(cm.rule)}</p>
      {Object.keys(errors).length ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(cm.failed)}
        </p>
      ) : null}
      {status ? (
        <p role="status" className="text-sm text-fg-success">
          {status}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-3">
        {data.last_change ? (
          <p className="flex flex-wrap gap-x-2 text-sm text-fg-muted" data-last-change="">
            <span>
              {fm(cm.lastChange, { date: new Date(data.last_change.at), who: data.last_change.by })}
            </span>
            <Link
              href={`/o/${org}/settings/audit-log?${history.toString()}`}
              className="font-semibold underline underline-offset-2"
            >
              {fm(cm.history)}
            </Link>
          </p>
        ) : (
          <span />
        )}
        <Button variant="primary" disabled={busy} onClick={() => void save()}>
          {fm(cm.save)}
        </Button>
      </div>
    </section>
  );
}
