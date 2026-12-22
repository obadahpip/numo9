"use client";

/**
 * GIFI mapper (G-07-T09), `/o/:org/tax/gifi` — gap #30 (0/139 mapped in Xero).
 *
 * Two panes: **accounts** on the left (code and name, the GIFI code in force on the date with
 * where it comes from — the account's own code, a dated mapping, inherited from the parent —,
 * the auto-suggestion of an unmapped account, its tax-book balance and "Blocks export" when an
 * unmapped account has one), **GIFI codes** on the right (a tree by schedule and section, search
 * by number or words; offered for the selected accounts' type). Map by selecting accounts and
 * choosing a code (bulk map), by dragging an account (or the selection) onto a code, or with
 * "Accept n suggestions". Each account succeeds or fails on its own; refusals are listed with the
 * server's reason (range, section, total line).
 *
 * The **Unmapped: n** badge is the count of active accounts without a code; it updates from every
 * map answer (live, announced to screen readers). The "Unmapped only" filter is on by default
 * while the count is above zero. "New mappings apply from" (optional) makes a dated, mid-year
 * mapping; empty changes the account's own code. "Export for T2…" opens the export dialog
 * (G-07-T10). A 402 shows the gated panel (Tax).
 */
import {
  Badge,
  Button,
  Checkbox,
  ErrorState,
  Input,
  SkeletonTable,
  Switch,
  formatDate,
  formatMoney,
  type AppLocale,
  type FeatureDecision,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useMemo, useState, type DragEvent, type ReactNode } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { TaxBookFrame } from "@/components/TaxBook";
import { useFormatMessage } from "@/i18n";

import {
  gifiApi,
  type GifiSection,
  type MapResult,
  type MappedAccount,
  type Mappings,
} from "./api";
import { gifiMessages as m } from "./messages";

const DRAG_TYPE = "application/x-numo9-accounts";

export function useMoney(): (amount: string) => string {
  const locale = useLocale() as AppLocale;
  return useCallback(
    (amount: string) => formatMoney(amount, { locale, currency: "CAD", accounting: true }),
    [locale],
  );
}

export function useDay(): (iso: string) => string {
  const locale = useLocale() as AppLocale;
  return useCallback((iso: string) => formatDate(iso.slice(0, 10), { locale }), [locale]);
}

/** The accounts shown: all, or only the unmapped ones. */
export function visibleAccounts(accounts: MappedAccount[], unmappedOnly: boolean): MappedAccount[] {
  return unmappedOnly ? accounts.filter((account) => account.gifi === null) : accounts;
}

/** The selected accounts' common type (the GIFI tree offers codes that fit it), else null. */
export function commonType(accounts: MappedAccount[], selected: Set<string>): string | null {
  const types = new Set(accounts.filter((a) => selected.has(a.id)).map((a) => a.type));
  return types.size === 1 ? [...types][0]! : null;
}

/** "8523 Meals and entertainment": the code in bold, then the CRA description. */
function CodeText({ code, description }: { code: string; description: string }) {
  return (
    <span className="inline-flex flex-wrap gap-x-1">
      <span className="font-semibold tabular-nums">{code}</span>
      <span>{description}</span>
    </span>
  );
}

function SourceNote({ account }: { account: MappedAccount }) {
  const fm = useFormatMessage();
  const day = useDay();
  if (account.source === "none" || account.source === "account") return null;
  return (
    <span className="text-xs text-fg-muted">
      {fm(m.source, {
        source: account.source,
        date: account.effective_from ? day(account.effective_from) : "",
        parent: account.inherited_from?.code ?? "",
      })}
    </span>
  );
}

function AccountRow({
  account,
  checked,
  onCheck,
  dragIds,
}: {
  account: MappedAccount;
  checked: boolean;
  onCheck: (checked: boolean) => void;
  dragIds: () => string[];
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  function onDragStart(event: DragEvent<HTMLTableRowElement>) {
    const ids = checked ? dragIds() : [account.id];
    event.dataTransfer.setData(DRAG_TYPE, JSON.stringify(ids));
    event.dataTransfer.effectAllowed = "link";
  }
  return (
    <tr
      draggable
      onDragStart={onDragStart}
      className="border-b border-border align-top"
      data-testid={`gifi-account-${account.code}`}
    >
      <td className="py-2 pe-2">
        <Checkbox
          checked={checked}
          onCheckedChange={(value) => onCheck(value === true)}
          aria-label={fm(m.selectAccount, { code: account.code, name: account.name })}
        />
      </td>
      <td className="py-2 pe-2">
        <div className="font-semibold tabular-nums">{account.code}</div>
        <div>{account.name}</div>
      </td>
      <td className="py-2 pe-2">
        {account.gifi ? (
          <div className="flex flex-col">
            <span>
              <CodeText code={account.gifi.code} description={account.gifi.description} />
            </span>
            <SourceNote account={account} />
          </div>
        ) : (
          <div className="flex flex-col items-start gap-1">
            <span className="flex flex-wrap gap-1">
              <Badge tone="warning">{fm(m.unmapped)}</Badge>
              {account.blocks_export ? <Badge tone="danger">{fm(m.blocks)}</Badge> : null}
            </span>
            {account.suggestion ? (
              <span
                className="text-xs text-fg-muted"
                data-testid={`gifi-suggestion-${account.code}`}
              >
                {fm(m.suggested, {
                  code: account.suggestion.code,
                  description: account.suggestion.description,
                })}
              </span>
            ) : null}
          </div>
        )}
      </td>
      <td className="py-2 text-end tabular-nums">{money(account.amount)}</td>
    </tr>
  );
}

function CodeTree({
  sections,
  selectedCount,
  onPick,
  onDropIds,
}: {
  sections: GifiSection[];
  selectedCount: number;
  onPick: (code: string) => void;
  onDropIds: (ids: string[], code: string) => void;
}) {
  const fm = useFormatMessage();
  if (sections.length === 0) return <p className="text-sm text-fg-muted">{fm(m.noCodes)}</p>;
  const schedules = [...new Set(sections.map((s) => s.schedule))];
  function onDrop(event: DragEvent<HTMLButtonElement>, code: string) {
    event.preventDefault();
    const raw = event.dataTransfer.getData(DRAG_TYPE);
    if (raw) onDropIds(JSON.parse(raw) as string[], code);
  }
  return (
    <div className="flex max-h-[32rem] flex-col gap-3 overflow-y-auto" data-testid="gifi-tree">
      {schedules.map((schedule) => (
        <section key={schedule} className="flex flex-col gap-2">
          <h3 className="font-semibold">{fm(m.schedule, { schedule: String(schedule) })}</h3>
          {sections
            .filter((section) => section.schedule === schedule)
            .map((section) => (
              <details key={section.section} open={sections.length <= 3}>
                <summary className="cursor-pointer text-sm font-semibold">
                  {fm(m.sectionCount, { label: section.label, count: section.codes.length })}
                </summary>
                <ul className="flex flex-col">
                  {section.codes.map((code) => (
                    <li key={code.code}>
                      <button
                        type="button"
                        className="min-h-touch-target w-full rounded-md px-2 text-start text-sm hover:bg-surface-muted disabled:cursor-not-allowed disabled:text-fg-disabled"
                        disabled={selectedCount === 0}
                        aria-label={fm(m.mapTo, { code: code.code, description: code.description })}
                        onClick={() => onPick(code.code)}
                        onDragOver={(event) => event.preventDefault()}
                        onDrop={(event) => onDrop(event, code.code)}
                      >
                        <CodeText code={code.code} description={code.description} />
                      </button>
                    </li>
                  ))}
                </ul>
              </details>
            ))}
        </section>
      ))}
    </div>
  );
}

export function GifiMapper({
  org,
  exportDialog,
}: {
  org: string;
  /** The export dialog (G-07-T10), given the year end the screen shows. */
  exportDialog?: (yearEnd: string) => ReactNode;
}) {
  const fm = useFormatMessage();
  const [data, setData] = useState<Mappings | null>(null);
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [unmappedCount, setUnmappedCount] = useState(0);
  const [unmappedOnly, setUnmappedOnly] = useState<boolean | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [query, setQuery] = useState("");
  const [sections, setSections] = useState<GifiSection[]>([]);
  const [effectiveFrom, setEffectiveFrom] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [refused, setRefused] = useState<string[]>([]);

  const load = useCallback(async () => {
    setLoadFailed(false);
    const result = await gifiApi.mappings(org);
    if (result.status === 402) {
      setGated(decisionFromError(result.body));
      return;
    }
    if (result.status !== 200) {
      setLoadFailed(true);
      return;
    }
    setData(result.body);
    setUnmappedCount(result.body.unmapped_count);
  }, [org]);

  useEffect(() => {
    void load();
  }, [load]);

  const accounts = useMemo(() => data?.accounts ?? [], [data]);
  const type = commonType(accounts, selected);

  useEffect(() => {
    let current = true;
    void gifiApi
      .codes(org, { q: query.trim() || undefined, type: type ?? undefined })
      .then((result) => {
        if (current && result.status === 200) setSections(result.body.sections);
      });
    return () => {
      current = false;
    };
  }, [org, query, type]);

  const filterOn = unmappedOnly ?? unmappedCount > 0;
  const shown = visibleAccounts(accounts, filterOn);
  const suggestible = accounts.filter(
    (account) => selected.has(account.id) && account.gifi === null && account.suggestion,
  );

  async function map(items: { account: string; gifi: string }[]) {
    if (items.length === 0) return;
    setBusy(true);
    setNotice(null);
    setRefused([]);
    const result = await gifiApi.map(org, { effective_from: effectiveFrom || null, items });
    setBusy(false);
    if (result.status !== 200) {
      setNotice(result.body.detail ?? fm(m.loadFailed));
      return;
    }
    const failed = result.body.results.filter((r: MapResult) => !r.ok);
    const codeOf = new Map(accounts.map((a) => [a.id, a.code]));
    setUnmappedCount(result.body.unmapped_count);
    setNotice(fm(m.mappedDone, { done: items.length - failed.length, failed: failed.length }));
    setRefused(
      failed.map((r) =>
        fm(m.refusedLine, {
          code: codeOf.get(r.account) ?? r.account,
          reason: r.error?.detail ?? "",
        }),
      ),
    );
    setSelected(new Set(failed.map((r) => r.account)));
    await load();
  }

  if (gated) return <GatedPanel decision={gated} headingLevel={1} />;
  if (loadFailed) {
    return (
      <ErrorState title={fm(m.loadFailed)} retryLabel={fm(m.retry)} onRetry={() => void load()} />
    );
  }
  if (!data) return <SkeletonTable rows={8} columns={4} />;

  const allShownSelected = shown.length > 0 && shown.every((a) => selected.has(a.id));
  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(m.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span aria-live="polite" data-testid="gifi-unmapped">
            <Badge tone={unmappedCount > 0 ? "warning" : "success"} dot>
              {fm(m.unmappedBadge, { count: unmappedCount })}
            </Badge>
          </span>
          {exportDialog ? exportDialog(String(data.date)) : null}
        </div>
      </header>
      {data.blocker_count > 0 ? (
        <p className="font-semibold text-fg-danger" role="status">
          {fm(m.blockersNote, { count: data.blocker_count })}
        </p>
      ) : null}
      <TaxBookFrame active>
        <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
          <section className="flex flex-col gap-3" aria-labelledby="gifi-accounts-heading">
            <div className="flex flex-wrap items-end gap-4">
              <h2 id="gifi-accounts-heading" className="text-lg font-semibold">
                {fm(m.accountsCaption)}
              </h2>
              <Switch
                checked={filterOn}
                onCheckedChange={(value) => setUnmappedOnly(value)}
                label={fm(m.unmappedOnly)}
              />
              <label className="flex flex-col text-sm">
                {fm(m.effectiveFrom)}
                <Input
                  type="date"
                  value={effectiveFrom}
                  onChange={(event) => setEffectiveFrom(event.target.value)}
                  aria-describedby="gifi-effective-hint"
                />
              </label>
            </div>
            <p id="gifi-effective-hint" className="text-xs text-fg-muted">
              {fm(m.effectiveHint)}
            </p>
            {shown.length === 0 ? (
              <p className="text-fg-muted">{fm(m.noAccounts)}</p>
            ) : (
              <div className="relative overflow-x-auto" data-table-scroll="">
                <table className="w-full text-sm">
                  <caption className="sr-only">{fm(m.accountsCaption)}</caption>
                  <thead>
                    <tr className="border-b border-border-strong text-start">
                      <th scope="col" className="w-8 py-2">
                        <Checkbox
                          checked={allShownSelected}
                          onCheckedChange={(value) =>
                            setSelected(
                              value === true ? new Set(shown.map((a) => a.id)) : new Set(),
                            )
                          }
                          aria-label={fm(m.selectAll)}
                        />
                      </th>
                      <th scope="col" className="py-2 text-start">
                        {fm(m.colAccount)}
                      </th>
                      <th scope="col" className="py-2 text-start">
                        {fm(m.colGifi)}
                      </th>
                      <th scope="col" className="py-2 text-end">
                        {fm(m.colBalance)}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {shown.map((account) => (
                      <AccountRow
                        key={account.id}
                        account={account}
                        checked={selected.has(account.id)}
                        dragIds={() => [...selected]}
                        onCheck={(value) =>
                          setSelected((current) => {
                            const next = new Set(current);
                            if (value) next.add(account.id);
                            else next.delete(account.id);
                            return next;
                          })
                        }
                      />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          <section className="flex flex-col gap-3" aria-labelledby="gifi-codes-heading">
            <h2 id="gifi-codes-heading" className="text-lg font-semibold">
              {fm(m.codesHeading)}
            </h2>
            <p className="text-sm" aria-live="polite" data-testid="gifi-selected">
              {fm(m.selected, { count: selected.size })}
            </p>
            {suggestible.length > 0 ? (
              <div>
                <Button
                  variant="secondary"
                  disabled={busy}
                  onClick={() =>
                    void map(suggestible.map((a) => ({ account: a.id, gifi: a.suggestion!.code })))
                  }
                >
                  {fm(m.acceptSuggestions, { count: suggestible.length })}
                </Button>
              </div>
            ) : null}
            <label className="flex flex-col text-sm">
              {fm(m.search)}
              <Input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </label>
            <CodeTree
              sections={sections}
              selectedCount={busy ? 0 : selected.size}
              onPick={(code) => void map([...selected].map((account) => ({ account, gifi: code })))}
              onDropIds={(ids, code) => void map(ids.map((account) => ({ account, gifi: code })))}
            />
          </section>
        </div>
      </TaxBookFrame>
      {notice ? (
        <div role="status" className="flex flex-col gap-1" data-testid="gifi-notice">
          <p className="font-semibold">{notice}</p>
          {refused.length > 0 ? (
            <ul className="list-disc ps-5 text-sm text-fg-danger">
              {refused.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
