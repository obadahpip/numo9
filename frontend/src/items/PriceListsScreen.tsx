"use client";

/**
 * Price lists (H-01-T19), `/o/:org/inventory/price-lists`: the organisation's lists (one is the
 * default), a list's item prices with quantity breaks and effective dates (add, remove), a bulk
 * percentage change — previewed with the old and new price of every row, applied only by "Apply"
 * (one audited batch on the server) — and the customers who buy from the list (assign a
 * customer: their next invoices take its prices, H-01-T07 precedence).
 */
import {
  Badge,
  Button,
  EmptyState,
  Input,
  formatDate,
  formatMoney,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";

import { contactsApi, type ContactSummary } from "@/contacts/api";
import { useFormatMessage } from "@/i18n";

import {
  itemsApi,
  priceListsApi,
  type BulkPriceResult,
  type ItemRow,
  type PriceEntry,
  type PriceList,
} from "./api";
import { plm } from "./priceListMessages";

/** The first refusal message of a `{field: [message]}` body, if any. */
export function refusalText(body: unknown): string {
  if (typeof body !== "object" || body === null) return "";
  for (const value of Object.values(body as Record<string, unknown>)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
    if (typeof value === "string" && value) return value;
  }
  return "";
}

export function PriceListsScreen({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [lists, setLists] = useState<PriceList[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [entries, setEntries] = useState<PriceEntry[]>([]);
  const [items, setItems] = useState<ItemRow[]>([]);
  const [customers, setCustomers] = useState<ContactSummary[]>([]);
  const [newName, setNewName] = useState("");
  const [newCurrency, setNewCurrency] = useState("CAD");
  const [draft, setDraft] = useState({ item: "", price: "", min_qty: "1", from: "", to: "" });
  const [percent, setPercent] = useState("");
  const [preview, setPreview] = useState<BulkPriceResult | null>(null);
  const [customer, setCustomer] = useState("");
  const [notice, setNotice] = useState("");
  const [problem, setProblem] = useState("");
  const list = lists.find((l) => l.id === selected) ?? null;

  const loadLists = useCallback(() => {
    void priceListsApi.list(org).then((r) => {
      if (r.status === 200) setLists(r.body.results);
    });
  }, [org]);
  const loadEntries = useCallback(
    (id: string) =>
      void priceListsApi.entries(org, id).then((r) => {
        if (r.status === 200) setEntries(r.body.results);
      }),
    [org],
  );

  useEffect(() => {
    loadLists();
    void itemsApi
      .list(org, { sold: true, limit: 200 })
      .then((r) => setItems(r.status === 200 ? r.body.results : []))
      .catch(() => setItems([]));
    void contactsApi
      .list(org, { role: "customer", status: "active" })
      .then((r) => setCustomers(r.status === 200 ? r.body.results : []))
      .catch(() => setCustomers([]));
  }, [org, loadLists]);

  useEffect(() => {
    setPreview(null);
    setNotice("");
    setProblem("");
    if (selected) loadEntries(selected);
    else setEntries([]);
  }, [selected, loadEntries]);

  const refused = (body: unknown) => {
    const reason = refusalText(body);
    setProblem(reason ? fm(plm.failed, { reason }) : fm(plm.failedPlain));
  };

  const createList = async () => {
    if (!newName.trim()) return;
    const r = await priceListsApi.create(org, { name: newName.trim(), currency: newCurrency });
    if (r.status === 201) {
      setNewName("");
      loadLists();
      setSelected(r.body.id);
    } else refused(r.body);
  };

  const makeDefault = async () => {
    if (!list) return;
    const r = await priceListsApi.update(org, list.id, { is_default: true });
    if (r.status === 200) loadLists();
    else refused(r.body);
  };

  const addPrice = async () => {
    if (!list || !draft.item || !draft.price) return;
    const r = await priceListsApi.addEntry(org, list.id, {
      item: draft.item,
      price: draft.price,
      min_qty: draft.min_qty || "1",
      valid_from: draft.from || null,
      valid_to: draft.to || null,
    });
    if (r.status === 201) {
      setDraft({ item: "", price: "", min_qty: "1", from: "", to: "" });
      setProblem("");
      loadEntries(list.id);
      loadLists();
    } else refused(r.body);
  };

  const removePrice = async (entry: PriceEntry) => {
    if (!list) return;
    const r = await priceListsApi.removeEntry(org, list.id, entry.id);
    if (r.status === 204 || r.status === 200) {
      loadEntries(list.id);
      loadLists();
    } else refused(r.body);
  };

  const runBulk = async (apply: boolean) => {
    if (!list || !percent.trim()) return;
    const r = await priceListsApi.bulkChange(org, list.id, { percent: percent.trim(), apply });
    if (r.status !== 200) return refused(r.body);
    setProblem("");
    if (apply) {
      setPreview(null);
      setPercent("");
      setNotice(
        fm(plm.applied, {
          count: r.body.results.filter((x) => x.old_price !== x.new_price).length,
        }),
      );
      loadEntries(list.id);
    } else setPreview(r.body);
  };

  const assign = async () => {
    if (!list || !customer) return;
    const r = await priceListsApi.assign(org, customer, list.id);
    if (r.status === 200) {
      const who = customers.find((c) => c.id === customer)?.display_name ?? "";
      setNotice(fm(plm.assigned, { customer: who, list: list.name }));
      setCustomer("");
      loadLists();
    } else refused(r.body);
  };

  const money = (value: string, currency: string) => formatMoney(value, { locale, currency });
  const day = (value: string | null) => (value ? formatDate(value, { locale }) : fm(plm.always));
  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
  const select = "min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg";

  return (
    <div className="flex flex-col gap-5" data-price-lists-page="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(plm.title)}</h1>
        <Link href={`/o/${org}/inventory/items`} className="text-sm text-fg-link underline">
          {fm(plm.itemsLink)}
        </Link>
      </div>
      {notice ? (
        <p role="status" className="text-sm text-fg-success">
          {notice}
        </p>
      ) : null}
      {problem ? (
        <p role="alert" className="text-sm text-fg-danger">
          {problem}
        </p>
      ) : null}
      <div className="flex flex-col gap-5 lg:flex-row lg:items-start">
        <aside className="flex flex-col gap-4 lg:w-72">
          <nav aria-label={fm(plm.lists)}>
            {lists.length === 0 ? (
              <EmptyState title={fm(plm.none)} compact />
            ) : (
              <ul className="flex flex-col gap-1">
                {lists.map((l) => (
                  <li key={l.id}>
                    <button
                      type="button"
                      aria-pressed={selected === l.id}
                      onClick={() => setSelected(l.id)}
                      className={`flex w-full items-center justify-between gap-2 rounded-md px-3 py-2 text-start text-sm ${selected === l.id ? "bg-surface-muted font-semibold text-fg" : "text-fg"}`}
                    >
                      <span>
                        {fm(plm.listButton, {
                          name: l.name,
                          currency: l.currency,
                          items: l.item_count ?? 0,
                        })}
                      </span>
                      {l.is_default ? <Badge tone="accent">{fm(plm.defaultBadge)}</Badge> : null}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </nav>
          <form
            className="flex flex-col gap-2 rounded-md border border-border p-3"
            onSubmit={(e) => {
              e.preventDefault();
              void createList();
            }}
          >
            <h2 className="text-sm font-semibold text-fg">{fm(plm.newList)}</h2>
            <label className={field}>
              {fm(plm.name)}
              <Input value={newName} onChange={(e) => setNewName(e.target.value)} />
            </label>
            <label className={field}>
              {fm(plm.currency)}
              <Input
                value={newCurrency}
                maxLength={3}
                onChange={(e) => setNewCurrency(e.target.value.toUpperCase())}
              />
            </label>
            <Button type="submit">{fm(plm.create)}</Button>
          </form>
        </aside>

        <section className="flex min-w-0 flex-1 flex-col gap-5">
          {!list ? (
            <p className="text-sm text-fg-muted">{fm(plm.choose)}</p>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-lg font-semibold text-fg">
                  {fm(plm.prices, { name: list.name })}
                </h2>
                {!list.is_default ? (
                  <Button size="sm" onClick={() => void makeDefault()}>
                    {fm(plm.makeDefault)}
                  </Button>
                ) : null}
              </div>
              <div className="relative overflow-x-auto" data-table-scroll="">
                <table className="w-full text-sm" data-price-grid="">
                  <thead>
                    <tr className="border-b border-border text-start text-fg-muted">
                      <th scope="col" className="py-2 text-start">
                        {fm(plm.item)}
                      </th>
                      <th scope="col" className="py-2 text-end">
                        {fm(plm.minQty)}
                      </th>
                      <th scope="col" className="py-2 text-end">
                        {fm(plm.price)}
                      </th>
                      <th scope="col" className="py-2 text-start">
                        {fm(plm.validFrom)}
                      </th>
                      <th scope="col" className="py-2 text-start">
                        {fm(plm.validTo)}
                      </th>
                      <th scope="col" className="py-2">
                        <span className="sr-only">{fm(plm.actions)}</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {entries.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="py-3 text-fg-muted">
                          {fm(plm.noPrices)}
                        </td>
                      </tr>
                    ) : (
                      entries.map((entry) => (
                        <tr key={entry.id} className="border-b border-border">
                          <td className="py-2">
                            {entry.item.code} {entry.item.name}
                          </td>
                          <td className="py-2 text-end tabular-nums">{entry.min_qty}</td>
                          <td className="py-2 text-end tabular-nums">
                            {money(entry.price, list.currency)}
                          </td>
                          <td className="py-2">{day(entry.valid_from)}</td>
                          <td className="py-2">{day(entry.valid_to)}</td>
                          <td className="py-2 text-end">
                            <Button
                              size="sm"
                              variant="ghost"
                              aria-label={fm(plm.remove, { item: entry.item.code })}
                              onClick={() => void removePrice(entry)}
                            >
                              {fm(plm.removeShort)}
                            </Button>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
              <form
                className="grid gap-2 rounded-md border border-border p-3 md:grid-cols-6"
                onSubmit={(e) => {
                  e.preventDefault();
                  void addPrice();
                }}
              >
                <label className={`${field} md:col-span-2`}>
                  {fm(plm.item)}
                  <select
                    className={select}
                    value={draft.item}
                    onChange={(e) => setDraft({ ...draft, item: e.target.value })}
                  >
                    <option value="">{fm(plm.chooseItem)}</option>
                    {items.map((i) => (
                      <option key={i.id} value={i.id}>
                        {i.code} {i.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className={field}>
                  {fm(plm.price)}
                  <Input
                    inputMode="decimal"
                    value={draft.price}
                    onChange={(e) => setDraft({ ...draft, price: e.target.value })}
                  />
                </label>
                <label className={field}>
                  {fm(plm.minQty)}
                  <Input
                    inputMode="decimal"
                    value={draft.min_qty}
                    onChange={(e) => setDraft({ ...draft, min_qty: e.target.value })}
                  />
                </label>
                <label className={field}>
                  {fm(plm.validFrom)}
                  <Input
                    type="date"
                    value={draft.from}
                    onChange={(e) => setDraft({ ...draft, from: e.target.value })}
                  />
                </label>
                <label className={field}>
                  {fm(plm.validTo)}
                  <Input
                    type="date"
                    value={draft.to}
                    onChange={(e) => setDraft({ ...draft, to: e.target.value })}
                  />
                </label>
                <div className="md:col-span-6">
                  <Button type="submit">{fm(plm.addPrice)}</Button>
                </div>
              </form>

              <section
                aria-labelledby={`${ids}-bulk`}
                className="flex flex-col gap-3 rounded-md border border-border p-3"
              >
                <h3 id={`${ids}-bulk`} className="text-base font-semibold text-fg">
                  {fm(plm.bulkTitle)}
                </h3>
                <div className="flex flex-wrap items-end gap-2">
                  <label className={field} htmlFor={`${ids}-percent`}>
                    {fm(plm.percent)}
                  </label>
                  <Input
                    id={`${ids}-percent`}
                    className="max-w-32"
                    inputMode="decimal"
                    value={percent}
                    aria-describedby={`${ids}-percent-hint`}
                    onChange={(e) => {
                      setPercent(e.target.value.replace("%", "").trim());
                      setPreview(null);
                    }}
                  />
                  <Button onClick={() => void runBulk(false)} disabled={!percent.trim()}>
                    {fm(plm.preview)}
                  </Button>
                </div>
                <p id={`${ids}-percent-hint`} className="text-xs text-fg-muted">
                  {fm(plm.percentHint)}
                </p>
                {preview ? (
                  <>
                    <div className="relative overflow-x-auto" data-table-scroll="">
                      <table className="w-full text-sm" data-bulk-preview="">
                        <thead>
                          <tr className="border-b border-border text-fg-muted">
                            <th scope="col" className="py-2 text-start">
                              {fm(plm.item)}
                            </th>
                            <th scope="col" className="py-2 text-end">
                              {fm(plm.minQty)}
                            </th>
                            <th scope="col" className="py-2 text-end">
                              {fm(plm.old)}
                            </th>
                            <th scope="col" className="py-2 text-end">
                              {fm(plm.new)}
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {preview.results.map((row) => (
                            <tr key={row.id} className="border-b border-border">
                              <td className="py-2">
                                {row.item.code} {row.item.name}
                              </td>
                              <td className="py-2 text-end tabular-nums">{row.min_qty}</td>
                              <td className="py-2 text-end tabular-nums">
                                {money(row.old_price, list.currency)}
                              </td>
                              <td className="py-2 text-end font-semibold tabular-nums">
                                {money(row.new_price, list.currency)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <div className="flex gap-2">
                      <Button variant="primary" onClick={() => void runBulk(true)}>
                        {fm(plm.apply, { count: preview.count })}
                      </Button>
                      <Button onClick={() => setPreview(null)}>{fm(plm.discard)}</Button>
                    </div>
                  </>
                ) : null}
              </section>

              <section
                aria-labelledby={`${ids}-assign`}
                className="flex flex-col gap-3 rounded-md border border-border p-3"
              >
                <h3 id={`${ids}-assign`} className="text-base font-semibold text-fg">
                  {fm(plm.assignTitle)}
                </h3>
                <p className="text-sm text-fg">
                  {fm(plm.assignCount, { count: list.customer_count ?? 0 })}
                </p>
                <div className="flex flex-wrap items-end gap-2">
                  <label className={field}>
                    {fm(plm.customer)}
                    <select
                      className={select}
                      value={customer}
                      onChange={(e) => setCustomer(e.target.value)}
                    >
                      <option value="">{fm(plm.chooseCustomer)}</option>
                      {customers.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.display_name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <Button onClick={() => void assign()} disabled={!customer}>
                    {fm(plm.assign)}
                  </Button>
                </div>
              </section>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
