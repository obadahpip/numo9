"use client";

import {
  Badge,
  Button,
  Combobox,
  Dialog,
  EmptyState,
  ErrorState,
  Input,
  LoadingRegion,
  Select,
  SkeletonTable,
  Switch,
  formatDate,
  todayIn,
  type AppLocale,
  type ComboboxOption,
  type IsoDate,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import {
  changeBaseCurrency,
  enableCurrency,
  firstError,
  getCurrencies,
  getHistory,
  parseRate,
  removeOverride,
  setCurrencyEnabled,
  setOverride,
  setShowCurrencyCode,
  type CurrenciesPayload,
  type ExchangeRateRow,
  type FieldErrors,
  type HistoryPayload,
  type OrgCurrency,
} from "./api";
import { RateHistoryChart } from "./RateHistoryChart";

const m = defineMessages({
  title: { id: "currencies.settings.title", defaultMessage: "Currencies", description: "Heading" },
  intro: {
    id: "currencies.settings.intro",
    defaultMessage:
      "Turn on the currencies you invoice, bill or bank in. Numo9 takes the Bank of Canada rate of each document's date; enter your own rate for a day when your bank used another one.",
    description: "Text under the heading",
  },
  baseHeading: {
    id: "currencies.settings.baseHeading",
    defaultMessage: "Base currency",
    description: "Section heading",
  },
  baseValue: {
    id: "currencies.settings.baseValue",
    defaultMessage: "{code} — {name}",
    description: "The base currency: code and name",
  },
  baseLocked: {
    id: "currencies.settings.baseLocked",
    defaultMessage:
      "Locked: the first journal was posted on {date}, so the ledger is kept in {code}.",
    description: "Base currency status after the first posting",
  },
  baseOpen: {
    id: "currencies.settings.baseOpen",
    defaultMessage: "You can change it until the first journal is posted.",
    description: "Base currency status before any posting",
  },
  revalue: {
    id: "currencies.settings.revalue",
    defaultMessage: "Revalue foreign balances",
    description: "Link to the exchange revaluation wizard (R-02-T10)",
  },
  revalueHelp: {
    id: "currencies.settings.revalueHelp",
    defaultMessage:
      "At a period end, post the unrealised exchange gain or loss on open foreign balances.",
    description: "Text beside the revaluation link",
  },
  documentsHeading: {
    id: "currencies.settings.documentsHeading",
    defaultMessage: "On documents",
    description: "Section heading: how amounts print on invoices, credit notes and quotes (R-02)",
  },
  showCode: {
    id: "currencies.settings.showCode",
    defaultMessage: "Always show the currency code",
    description: "Switch label: print every amount with its currency code",
  },
  showCodeHelp: {
    id: "currencies.settings.showCodeHelp",
    defaultMessage:
      "Amounts print as “{base} 1,000.00”. Documents in another currency always show their code (“USD 1,000.00”).",
    description: "Help under the switch; {base} is the base currency code",
  },
  showCodeSaved: {
    id: "currencies.settings.showCodeSaved",
    defaultMessage: "Documents will show the currency code.",
    description: "Status after turning the option on",
  },
  showCodeOff: {
    id: "currencies.settings.showCodeOff",
    defaultMessage: "Documents will show the currency code only for other currencies.",
    description: "Status after turning the option off",
  },
  changeBase: {
    id: "currencies.settings.changeBase",
    defaultMessage: "Change base currency",
    description: "Button",
  },
  listHeading: {
    id: "currencies.settings.listHeading",
    defaultMessage: "Foreign currencies",
    description: "Section heading",
  },
  tableLabel: {
    id: "currencies.settings.tableLabel",
    defaultMessage: "Foreign currencies",
    description: "Accessible name of the currencies table",
  },
  colCurrency: {
    id: "currencies.settings.colCurrency",
    defaultMessage: "Currency",
    description: "Column",
  },
  colRate: {
    id: "currencies.settings.colRate",
    defaultMessage: "Latest rate",
    description: "Column",
  },
  colOn: { id: "currencies.settings.colOn", defaultMessage: "Turned on", description: "Column" },
  noRate: {
    id: "currencies.settings.noRate",
    defaultMessage: "No rate in the last 10 days",
    description: "Latest rate cell when the feed has nothing",
  },
  toggle: {
    id: "currencies.settings.toggle",
    defaultMessage: "{code} turned on",
    description: "Accessible name of a currency's switch",
  },
  viewRates: {
    id: "currencies.settings.viewRates",
    defaultMessage: "Rates",
    description: "Button: show a currency's rate history",
  },
  viewRatesLabel: {
    id: "currencies.settings.viewRatesLabel",
    defaultMessage: "Rates of {code}",
    description: "Accessible name of the Rates button",
  },
  emptyTitle: {
    id: "currencies.settings.emptyTitle",
    defaultMessage: "No foreign currencies yet",
    description: "Empty state",
  },
  emptyBody: {
    id: "currencies.settings.emptyBody",
    defaultMessage:
      "Turn on a currency to invoice customers, pay suppliers or keep a bank account in it.",
    description: "Empty state",
  },
  addLabel: {
    id: "currencies.settings.addLabel",
    defaultMessage: "Currency to turn on",
    description: "Combobox label",
  },
  addPlaceholder: {
    id: "currencies.settings.addPlaceholder",
    defaultMessage: "Search by code or name, e.g. USD",
    description: "Combobox placeholder",
  },
  noMatch: {
    id: "currencies.settings.noMatch",
    defaultMessage: "No currency matches",
    description: "Combobox empty",
  },
  add: { id: "currencies.settings.add", defaultMessage: "Turn on", description: "Button" },
  added: {
    id: "currencies.settings.added",
    defaultMessage: "{code} is turned on.",
    description: "Status",
  },
  turnedOff: {
    id: "currencies.settings.turnedOff",
    defaultMessage: "{code} is turned off. Its rates are kept.",
    description: "Status",
  },
  historyHeading: {
    id: "currencies.settings.historyHeading",
    defaultMessage: "{code} to {base} rates",
    description: "Section heading",
  },
  chartLabel: {
    id: "currencies.settings.chartLabel",
    defaultMessage: "{code} to {base}, last {days} days",
    description: "Accessible name of the chart",
  },
  range: { id: "currencies.settings.range", defaultMessage: "Period", description: "Select label" },
  days: {
    id: "currencies.settings.days",
    defaultMessage: "Last {days} days",
    description: "Period option",
  },
  published: {
    id: "currencies.settings.published",
    defaultMessage: "Bank of Canada",
    description: "Series / column: the published rate",
  },
  used: {
    id: "currencies.settings.used",
    defaultMessage: "Rate used",
    description: "Series / column: the rate documents use",
  },
  colDate: { id: "currencies.settings.colDate", defaultMessage: "Date", description: "Column" },
  colOverride: {
    id: "currencies.settings.colOverride",
    defaultMessage: "Your rate",
    description: "Column",
  },
  historyTable: {
    id: "currencies.settings.historyTable",
    defaultMessage: "{code} to {base} rates by day",
    description: "Accessible name of the history table",
  },
  noHistory: {
    id: "currencies.settings.noHistory",
    defaultMessage: "No rates in this period yet.",
    description: "History empty",
  },
  overrideBadge: {
    id: "currencies.settings.overrideBadge",
    defaultMessage: "Entered",
    description: "Badge on an entered rate",
  },
  enterRate: {
    id: "currencies.settings.enterRate",
    defaultMessage: "Enter a rate",
    description: "Button",
  },
  remove: { id: "currencies.settings.remove", defaultMessage: "Remove", description: "Button" },
  removeLabel: {
    id: "currencies.settings.removeLabel",
    defaultMessage: "Remove the rate of {date}",
    description: "Accessible name of the Remove button",
  },
  overrideTitle: {
    id: "currencies.settings.overrideTitle",
    defaultMessage: "Enter the {code} rate for a day",
    description: "Dialog title",
  },
  overrideBody: {
    id: "currencies.settings.overrideBody",
    defaultMessage:
      "Documents dated that day use your rate instead of the Bank of Canada rate. The change is recorded in the audit log.",
    description: "Dialog text",
  },
  date: { id: "currencies.settings.date", defaultMessage: "Date", description: "Field" },
  rate: {
    id: "currencies.settings.rate",
    defaultMessage: "1 {code} = ? {base}",
    description: "Field label: the rate",
  },
  rateBad: {
    id: "currencies.settings.rateBad",
    defaultMessage: "Enter a rate above zero, e.g. 1.3684.",
    description: "Client-side error",
  },
  reason: { id: "currencies.settings.reason", defaultMessage: "Reason", description: "Field" },
  reasonHint: {
    id: "currencies.settings.reasonHint",
    defaultMessage: "For example “Rate on the bank statement”.",
    description: "Hint",
  },
  reasonNeeded: {
    id: "currencies.settings.reasonNeeded",
    defaultMessage: "Say why this rate replaces the published one.",
    description: "Client-side error",
  },
  saveRate: {
    id: "currencies.settings.saveRate",
    defaultMessage: "Save rate",
    description: "Button",
  },
  rateSaved: {
    id: "currencies.settings.rateSaved",
    defaultMessage: "Rate of {date} saved.",
    description: "Status",
  },
  removeTitle: {
    id: "currencies.settings.removeTitle",
    defaultMessage: "Remove your rate of {date}?",
    description: "Dialog title",
  },
  removeBody: {
    id: "currencies.settings.removeBody",
    defaultMessage: "Documents dated that day go back to the Bank of Canada rate.",
    description: "Dialog text",
  },
  removed: {
    id: "currencies.settings.removed",
    defaultMessage: "Rate of {date} removed.",
    description: "Status",
  },
  baseTitle: {
    id: "currencies.settings.baseTitle",
    defaultMessage: "Change the base currency",
    description: "Dialog title",
  },
  baseBody: {
    id: "currencies.settings.baseBody",
    defaultMessage:
      "The base currency is the currency of the ledger and every report. It locks when the first journal is posted.",
    description: "Dialog text",
  },
  baseField: {
    id: "currencies.settings.baseField",
    defaultMessage: "New base currency",
    description: "Field",
  },
  baseSave: { id: "currencies.settings.baseSave", defaultMessage: "Change", description: "Button" },
  baseChanged: {
    id: "currencies.settings.baseChanged",
    defaultMessage: "The base currency is now {code}.",
    description: "Status",
  },
  cancel: { id: "currencies.settings.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "currencies.settings.close", defaultMessage: "Close", description: "Button" },
  failed: {
    id: "currencies.settings.failed",
    defaultMessage: "That didn't save. Try again.",
    description: "Error",
  },
  loading: {
    id: "currencies.settings.loading",
    defaultMessage: "Loading currencies…",
    description: "Loading",
  },
  loadFailed: {
    id: "currencies.settings.loadFailed",
    defaultMessage: "Currencies couldn't be loaded",
    description: "Error",
  },
  loadFailedBody: {
    id: "currencies.settings.loadFailedBody",
    defaultMessage: "Verify your connection, then try again.",
    description: "Error body",
  },
  retry: { id: "currencies.settings.retry", defaultMessage: "Try again", description: "Retry" },
  none: { id: "currencies.settings.none", defaultMessage: "—", description: "Empty cell" },
});

const RANGES = [30, 90, 365] as const;

type Range = (typeof RANGES)[number];

/**
 * Settings → Currencies (R-01-T09): the base currency (locked after the first posting, R-01-T06),
 * the foreign currencies turned on with their latest rate, and for the chosen one the rate
 * history — chart and table — where a person who may manage currencies enters or removes their
 * own rate for a day (with a reason, audited, R-01-T05).
 */
export function CurrenciesScreen({
  org,
  canManage,
}: Readonly<{ org: string; canManage: boolean }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<CurrenciesPayload | null>(null);
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const [changingBase, setChangingBase] = useState(false);

  const load = useCallback(async () => {
    setFailed(false);
    const answer = await getCurrencies(org, true);
    if (answer.status === 200) {
      setData(answer.body);
      setSelected((current) => current ?? answer.body.results[0]?.code ?? null);
    } else setFailed(true);
  }, [org]);
  useEffect(() => {
    void load();
  }, [load]);

  const day = useCallback((iso: string) => formatDate(iso as IsoDate, { locale }), [locale]);

  const showCode = async (on: boolean) => {
    const answer = await setShowCurrencyCode(org, on);
    if (answer.status === 200) {
      setData((current) => (current ? { ...current, show_currency_code: on } : current));
      setStatus(fm(on ? m.showCodeSaved : m.showCodeOff));
    }
  };

  if (failed) {
    return (
      <ErrorState
        title={fm(m.loadFailed)}
        body={fm(m.loadFailedBody)}
        retryLabel={fm(m.retry)}
        onRetry={() => void load()}
      />
    );
  }
  if (data === null) {
    return (
      <LoadingRegion label={fm(m.loading)}>
        <SkeletonTable rows={4} columns={3} />
      </LoadingRegion>
    );
  }
  const names = new Map((data.available ?? []).map((c) => [c.code, c.name]));
  const base = data.base_currency;
  const current = data.results.find((row) => row.code === selected) ?? null;

  return (
    <div className="flex flex-col gap-8" data-currencies-screen="">
      <header className="flex max-w-3xl flex-col gap-2">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(m.title)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
      </header>
      <p role="status" aria-live="polite" className="text-fg-muted" data-currencies-status>
        {status}
      </p>

      <section aria-labelledby="currencies-base" className="flex max-w-3xl flex-col gap-2">
        <h2 id="currencies-base" className="text-lg font-semibold">
          {fm(m.baseHeading)}
        </h2>
        <p className="font-medium" data-base-currency={base}>
          {fm(m.baseValue, { code: base, name: names.get(base) ?? base })}
        </p>
        <p className="text-sm text-fg-muted">
          {data.base_locked && data.first_posting_date
            ? fm(m.baseLocked, { date: day(data.first_posting_date), code: base })
            : fm(m.baseOpen)}
        </p>
        {canManage && !data.base_locked ? (
          <div>
            <Button size="sm" onClick={() => setChangingBase(true)}>
              {fm(m.changeBase)}
            </Button>
          </div>
        ) : null}
      </section>

      <p className="flex max-w-3xl flex-wrap items-center gap-2 text-sm">
        <Link
          href={`/o/${org}/settings/currencies/revaluation`}
          className="font-medium text-fg-link hover:underline"
        >
          {fm(m.revalue)}
        </Link>
        <span className="text-fg-muted">{fm(m.revalueHelp)}</span>
      </p>

      <section aria-labelledby="currencies-documents" className="flex max-w-3xl flex-col gap-2">
        <h2 id="currencies-documents" className="text-lg font-semibold">
          {fm(m.documentsHeading)}
        </h2>
        <div className="flex items-center gap-3">
          <Switch
            id="currencies-show-code"
            aria-describedby="currencies-show-code-help"
            checked={Boolean(data.show_currency_code)}
            disabled={!canManage}
            onCheckedChange={(on) => void showCode(on)}
          />
          <label htmlFor="currencies-show-code" className="font-medium">
            {fm(m.showCode)}
          </label>
        </div>
        <p id="currencies-show-code-help" className="text-sm text-fg-muted">
          {fm(m.showCodeHelp, { base })}
        </p>
      </section>

      <section aria-labelledby="currencies-list" className="flex max-w-4xl flex-col gap-4">
        <h2 id="currencies-list" className="text-lg font-semibold">
          {fm(m.listHeading)}
        </h2>
        {data.results.length === 0 ? (
          <EmptyState title={fm(m.emptyTitle)} body={fm(m.emptyBody)} compact headingLevel={3} />
        ) : (
          <CurrencyTable
            org={org}
            rows={data.results}
            canManage={canManage}
            selected={selected}
            onSelect={setSelected}
            onChanged={(row) => {
              setData({
                ...data,
                results: data.results.map((r) => (r.code === row.code ? row : r)),
              });
              setStatus(fm(row.is_enabled ? m.added : m.turnedOff, { code: row.code }));
            }}
          />
        )}
        {canManage ? (
          <AddCurrency
            org={org}
            data={data}
            onAdded={(row) => {
              const rest = data.results.filter((r) => r.code !== row.code);
              setData({
                ...data,
                results: [...rest, row].sort((a, b) => a.code.localeCompare(b.code)),
              });
              setSelected(row.code);
              setStatus(fm(m.added, { code: row.code }));
            }}
          />
        ) : null}
      </section>

      {current ? (
        <RateHistory
          key={current.code}
          org={org}
          currency={current}
          base={base}
          canManage={canManage}
          formatDay={day}
          locale={locale}
          onStatus={setStatus}
        />
      ) : null}

      {changingBase ? (
        <BaseDialog
          org={org}
          data={data}
          onClose={() => setChangingBase(false)}
          onChanged={(code) => {
            setChangingBase(false);
            setStatus(fm(m.baseChanged, { code }));
            void load();
          }}
        />
      ) : null}
    </div>
  );
}

function CurrencyTable({
  org,
  rows,
  canManage,
  selected,
  onSelect,
  onChanged,
}: Readonly<{
  org: string;
  rows: OrgCurrency[];
  canManage: boolean;
  selected: string | null;
  onSelect: (code: string) => void;
  onChanged: (row: OrgCurrency) => void;
}>) {
  const fm = useFormatMessage();
  const [busy, setBusy] = useState<string | null>(null);
  const toggle = async (row: OrgCurrency, on: boolean) => {
    setBusy(row.code);
    const answer = on
      ? await enableCurrency(org, row.code)
      : await setCurrencyEnabled(org, row.code, false);
    setBusy(null);
    if (answer.status === 200 || answer.status === 201) onChanged(answer.body as OrgCurrency);
  };
  return (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table className="w-full text-start" aria-label={fm(m.tableLabel)}>
        <thead>
          <tr className="border-b border-border text-sm text-fg-muted">
            <th scope="col" className="py-2 text-start font-medium">
              {fm(m.colCurrency)}
            </th>
            <th scope="col" className="py-2 text-start font-medium">
              {fm(m.colRate)}
            </th>
            <th scope="col" className="py-2 text-start font-medium">
              {fm(m.colOn)}
            </th>
            <th scope="col" className="py-2">
              <span className="sr-only">{fm(m.viewRates)}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={row.code}
              className="border-b border-border"
              data-currency={row.code}
              aria-current={row.code === selected ? "true" : undefined}
            >
              <th scope="row" className="py-3 text-start font-normal">
                <span className="inline-flex gap-2">
                  <span className="font-medium">{row.code}</span>
                  <span className="text-fg-muted">{row.name}</span>
                </span>
              </th>
              <td className="py-3 text-sm tabular-nums">
                {row.latest_rate ? row.latest_rate.label : fm(m.noRate)}
              </td>
              <td className="py-3">
                <Switch
                  aria-label={fm(m.toggle, { code: row.code })}
                  checked={row.is_enabled}
                  disabled={!canManage || busy === row.code}
                  onCheckedChange={(on) => void toggle(row, on)}
                />
              </td>
              <td className="py-3 text-end">
                <Button
                  size="sm"
                  variant="ghost"
                  aria-label={fm(m.viewRatesLabel, { code: row.code })}
                  onClick={() => onSelect(row.code)}
                >
                  {fm(m.viewRates)}
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AddCurrency({
  org,
  data,
  onAdded,
}: Readonly<{ org: string; data: CurrenciesPayload; onAdded: (row: OrgCurrency) => void }>) {
  const fm = useFormatMessage();
  const id = useId();
  const [code, setCode] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const taken = new Set([
    data.base_currency,
    ...data.results.filter((r) => r.is_enabled).map((r) => r.code),
  ]);
  const options: ComboboxOption[] = (data.available ?? [])
    .filter((c) => !taken.has(c.code))
    .map((c) => ({ value: c.code, label: `${c.code} — ${c.name}`, keywords: c.code }));
  const add = async () => {
    if (!code) return;
    setBusy(true);
    const answer = await enableCurrency(org, code);
    setBusy(false);
    if (answer.status === 201) {
      onAdded(answer.body as OrgCurrency);
      setCode(null);
      setError(null);
    } else if (answer.status === 400) {
      setError(firstError(answer.body as FieldErrors) ?? fm(m.failed));
    } else setError(fm(m.failed));
  };
  return (
    <div className="flex flex-wrap items-end gap-3" data-add-currency="">
      <div className="flex min-w-64 flex-col gap-1">
        <label htmlFor={`${id}-add`} className="text-sm font-medium">
          {fm(m.addLabel)}
        </label>
        <Combobox
          id={`${id}-add`}
          options={options}
          value={code}
          onChange={(value) => setCode(value)}
          emptyMessage={fm(m.noMatch)}
          placeholder={fm(m.addPlaceholder)}
          aria-describedby={error ? `${id}-add-error` : undefined}
          invalid={Boolean(error)}
        />
      </div>
      <Button variant="primary" disabled={!code} loading={busy} onClick={() => void add()}>
        {fm(m.add)}
      </Button>
      {error ? (
        <span id={`${id}-add-error`} role="alert" className="w-full text-sm text-fg-danger">
          {error}
        </span>
      ) : null}
    </div>
  );
}

function RateHistory({
  org,
  currency,
  base,
  canManage,
  formatDay,
  locale,
  onStatus,
}: Readonly<{
  org: string;
  currency: OrgCurrency;
  base: string;
  canManage: boolean;
  formatDay: (iso: string) => string;
  locale: AppLocale;
  onStatus: (text: string) => void;
}>) {
  const fm = useFormatMessage();
  const id = useId();
  const [range, setRange] = useState<Range>(90);
  const [history, setHistory] = useState<HistoryPayload | null>(null);
  const [entering, setEntering] = useState(false);
  const [removing, setRemoving] = useState<ExchangeRateRow | null>(null);
  const today = todayIn();

  const load = useCallback(async () => {
    const from = new Date(`${today}T12:00:00Z`);
    from.setUTCDate(from.getUTCDate() - range);
    const answer = await getHistory(org, {
      currency: currency.code,
      to: base,
      date_from: from.toISOString().slice(0, 10),
      date_to: today,
    });
    if (answer.status === 200) setHistory(answer.body);
  }, [org, currency.code, base, range, today]);
  useEffect(() => {
    void load();
  }, [load]);

  const rateFormat = useMemo(
    () => new Intl.NumberFormat(locale, { maximumFractionDigits: 6 }),
    [locale],
  );
  const shownRate = (value: string | null) =>
    value === null ? "—" : rateFormat.format(Number(value));
  const days = history?.results ?? [];

  return (
    <section
      aria-labelledby={`${id}-heading`}
      className="flex max-w-4xl flex-col gap-4"
      data-rate-history={currency.code}
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id={`${id}-heading`} className="text-lg font-semibold">
          {fm(m.historyHeading, { code: currency.code, base })}
        </h2>
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <span id={`${id}-range`} className="text-sm font-medium">
              {fm(m.range)}
            </span>
            <Select
              aria-labelledby={`${id}-range`}
              value={String(range)}
              onValueChange={(value) => setRange(Number(value) as Range)}
              options={RANGES.map((d) => ({ value: String(d), label: fm(m.days, { days: d }) }))}
            />
          </div>
          {canManage ? (
            <Button variant="primary" onClick={() => setEntering(true)}>
              {fm(m.enterRate)}
            </Button>
          ) : null}
        </div>
      </div>
      <RateHistoryChart
        label={fm(m.chartLabel, { code: currency.code, base, days: range })}
        days={days}
        publishedLabel={fm(m.published)}
        usedLabel={fm(m.used)}
        formatDate={formatDay}
        formatRate={(value) => rateFormat.format(value)}
      />
      {history !== null && days.length === 0 ? (
        <p className="text-fg-muted">{fm(m.noHistory)}</p>
      ) : (
        <div className="max-h-96 overflow-auto">
          <table
            className="w-full text-start"
            aria-label={fm(m.historyTable, { code: currency.code, base })}
          >
            <thead>
              <tr className="border-b border-border text-sm text-fg-muted">
                <th scope="col" className="py-2 text-start font-medium">
                  {fm(m.colDate)}
                </th>
                <th scope="col" className="py-2 text-end font-medium">
                  {fm(m.published)}
                </th>
                <th scope="col" className="py-2 text-end font-medium">
                  {fm(m.colOverride)}
                </th>
                <th scope="col" className="py-2 text-end font-medium">
                  {fm(m.used)}
                </th>
                {canManage ? (
                  <th scope="col" className="py-2">
                    <span className="sr-only">{fm(m.remove)}</span>
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {[...days].reverse().map((row) => (
                <tr key={row.date} className="border-b border-border" data-rate-day={row.date}>
                  <th scope="row" className="py-2 text-start font-normal">
                    {formatDay(row.date)}
                  </th>
                  <td className="py-2 text-end tabular-nums">{shownRate(row.feed_rate)}</td>
                  <td className="py-2 text-end tabular-nums">
                    {row.override ? (
                      <span className="inline-flex items-center gap-2" title={row.override.reason}>
                        <Badge tone="warning">{fm(m.overrideBadge)}</Badge>
                        {shownRate(row.override.rate)}
                      </span>
                    ) : (
                      fm(m.none)
                    )}
                  </td>
                  <td className="py-2 text-end font-medium tabular-nums">{shownRate(row.rate)}</td>
                  {canManage ? (
                    <td className="py-2 text-end">
                      {row.override ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label={fm(m.removeLabel, { date: formatDay(row.date) })}
                          onClick={() => setRemoving(row.override)}
                        >
                          {fm(m.remove)}
                        </Button>
                      ) : null}
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {entering ? (
        <OverrideDialog
          org={org}
          code={currency.code}
          base={base}
          today={today}
          onClose={() => setEntering(false)}
          onSaved={(row) => {
            setEntering(false);
            onStatus(fm(m.rateSaved, { date: formatDay(row.date) }));
            void load();
          }}
        />
      ) : null}
      {removing ? (
        <RemoveDialog
          org={org}
          row={removing}
          date={formatDay(removing.date)}
          onClose={() => setRemoving(null)}
          onRemoved={() => {
            onStatus(fm(m.removed, { date: formatDay(removing.date) }));
            setRemoving(null);
            void load();
          }}
        />
      ) : null}
    </section>
  );
}

function OverrideDialog({
  org,
  code,
  base,
  today,
  onClose,
  onSaved,
}: Readonly<{
  org: string;
  code: string;
  base: string;
  today: string;
  onClose: () => void;
  onSaved: (row: ExchangeRateRow) => void;
}>) {
  const fm = useFormatMessage();
  const id = useId();
  const [date, setDate] = useState(today);
  const [rate, setRate] = useState("");
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const save = async () => {
    const parsed = parseRate(rate);
    const found: Record<string, string> = {};
    if (parsed === null) found.rate = fm(m.rateBad);
    if (!reason.trim()) found.reason = fm(m.reasonNeeded);
    setErrors(found);
    if (parsed === null || Object.keys(found).length) return;
    setBusy(true);
    const answer = await setOverride(org, {
      currency: code,
      to: base,
      date,
      rate: parsed,
      reason: reason.trim(),
    });
    setBusy(false);
    if (answer.status === 201) onSaved(answer.body as ExchangeRateRow);
    else if (answer.status === 400) {
      const body = answer.body as FieldErrors;
      const next: Record<string, string> = {};
      for (const field of ["date", "rate", "reason", "from_currency", "to_currency"]) {
        const message = firstError(body, field);
        if (message)
          next[field === "date" || field === "rate" || field === "reason" ? field : "other"] =
            message;
      }
      setErrors(Object.keys(next).length ? next : { other: firstError(body) ?? fm(m.failed) });
    } else setErrors({ other: fm(m.failed) });
  };
  const error = (field: string) =>
    errors[field] ? (
      <span id={`${id}-${field}-error`} role="alert" className="text-sm text-fg-danger">
        {errors[field]}
      </span>
    ) : null;
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? null : onClose())}
      title={fm(m.overrideTitle, { code })}
      description={fm(m.overrideBody)}
      closeLabel={fm(m.close)}
      footer={
        <>
          <Button onClick={onClose}>{fm(m.cancel)}</Button>
          <Button variant="primary" loading={busy} onClick={() => void save()}>
            {fm(m.saveRate)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-date`} className="font-medium">
            {fm(m.date)}
          </label>
          <Input
            id={`${id}-date`}
            type="date"
            value={date}
            max={today}
            onChange={(e) => setDate(e.target.value)}
          />
          {error("date")}
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-rate`} className="font-medium">
            {fm(m.rate, { code, base })}
          </label>
          <Input
            id={`${id}-rate`}
            inputMode="decimal"
            value={rate}
            onChange={(e) => setRate(e.target.value)}
            invalid={Boolean(errors.rate)}
            aria-describedby={errors.rate ? `${id}-rate-error` : undefined}
          />
          {error("rate")}
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-reason`} className="font-medium">
            {fm(m.reason)}
          </label>
          <span id={`${id}-reason-hint`} className="text-xs text-fg-muted">
            {fm(m.reasonHint)}
          </span>
          <Input
            id={`${id}-reason`}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            aria-required
            invalid={Boolean(errors.reason)}
            aria-describedby={`${id}-reason-hint${errors.reason ? ` ${id}-reason-error` : ""}`}
          />
          {error("reason")}
        </div>
        {error("other")}
      </div>
    </Dialog>
  );
}

function RemoveDialog({
  org,
  row,
  date,
  onClose,
  onRemoved,
}: Readonly<{
  org: string;
  row: ExchangeRateRow;
  date: string;
  onClose: () => void;
  onRemoved: () => void;
}>) {
  const fm = useFormatMessage();
  const id = useId();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const remove = async () => {
    if (!reason.trim()) {
      setError(fm(m.reasonNeeded));
      return;
    }
    setBusy(true);
    const answer = await removeOverride(org, row.id, reason.trim());
    setBusy(false);
    if (answer.status === 204) onRemoved();
    else setError(firstError((answer.body ?? {}) as FieldErrors) ?? fm(m.failed));
  };
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? null : onClose())}
      title={fm(m.removeTitle, { date })}
      description={fm(m.removeBody)}
      closeLabel={fm(m.close)}
      footer={
        <>
          <Button onClick={onClose}>{fm(m.cancel)}</Button>
          <Button variant="danger" loading={busy} onClick={() => void remove()}>
            {fm(m.remove)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-reason`} className="font-medium">
          {fm(m.reason)}
        </label>
        <Input
          id={`${id}-reason`}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          aria-required
          invalid={Boolean(error)}
          aria-describedby={error ? `${id}-reason-error` : undefined}
        />
        {error ? (
          <span id={`${id}-reason-error`} role="alert" className="text-sm text-fg-danger">
            {error}
          </span>
        ) : null}
      </div>
    </Dialog>
  );
}

function BaseDialog({
  org,
  data,
  onClose,
  onChanged,
}: Readonly<{
  org: string;
  data: CurrenciesPayload;
  onClose: () => void;
  onChanged: (code: string) => void;
}>) {
  const fm = useFormatMessage();
  const id = useId();
  const [code, setCode] = useState<string | null>(data.base_currency);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const options: ComboboxOption[] = (data.available ?? []).map((c) => ({
    value: c.code,
    label: `${c.code} — ${c.name}`,
    keywords: c.code,
  }));
  const save = async () => {
    if (!code) return;
    setBusy(true);
    const answer = await changeBaseCurrency(org, code);
    setBusy(false);
    if (answer.status === 200) onChanged(code);
    else setError(firstError(answer.body as FieldErrors) ?? fm(m.failed));
  };
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? null : onClose())}
      title={fm(m.baseTitle)}
      description={fm(m.baseBody)}
      closeLabel={fm(m.close)}
      footer={
        <>
          <Button onClick={onClose}>{fm(m.cancel)}</Button>
          <Button variant="primary" loading={busy} disabled={!code} onClick={() => void save()}>
            {fm(m.baseSave)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-base`} className="font-medium">
          {fm(m.baseField)}
        </label>
        <Combobox
          id={`${id}-base`}
          options={options}
          value={code}
          onChange={(value) => setCode(value)}
          emptyMessage={fm(m.noMatch)}
          invalid={Boolean(error)}
          aria-describedby={error ? `${id}-base-error` : undefined}
        />
        {error ? (
          <span id={`${id}-base-error`} role="alert" className="text-sm text-fg-danger">
            {error}
          </span>
        ) : null}
      </div>
    </Dialog>
  );
}
