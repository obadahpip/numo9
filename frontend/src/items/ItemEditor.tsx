"use client";

/**
 * Item editor (H-01-T17), `/o/:org/inventory/items/new` and `/o/:org/inventory/items/:id`.
 *
 * Progressive: an item starts with the basics — name, code, type, sale price and sales tax code;
 * Identifiers (SKU, barcode, category), Purchasing (cost, purchase account and tax code) and
 * Accounts (sales, and for tracked stock the inventory and COGS accounts) are collapsible
 * sections with defaults. The type chooser says what each type does; tracked stock is named but
 * locked without the Inventory product (gap-14). Pickers are filtered: the sales account offers
 * revenue (the `sales` context), the purchase account the `purchase` context, the inventory
 * account inventory assets and the COGS account cost-of-sales accounts; tax codes are of the
 * picker's side and in force today (gap-07).
 *
 * The account preview card (H-01-T08): a tracked item without inventory / COGS accounts shows the
 * accounts it will use — existing ones, or "1500 Inventory" and "5000 Cost of goods sold" that
 * saving creates (the save sends `provision_accounts: true`, so the card is the confirmation; no
 * chart-of-accounts setup first, gap-18). The type lock (409, H-01-T09) and field errors land on
 * their fields. Unsaved changes are guarded; Ctrl+Enter saves, Esc cancels.
 */
import {
  AccountPicker,
  Badge,
  Button,
  Checkbox,
  ErrorState,
  Input,
  RadioGroup,
  Skeleton,
  TaxCodePicker,
  UnsavedChangesDialog,
  useUnsavedChangesGuard,
  type PickerAccount,
  type PickerTaxCode,
} from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useState, type ReactNode } from "react";

import { accountsApi, type Account } from "@/accounts/api";
import { pickerAccount } from "@/accounts/picker";
import { pickerTaxCode } from "@/banking/MoneyForm";
import { useFormLabels } from "@/components/useFormLabels";
import { useDocumentLinesLabels } from "@/documents/labels";
import { useFeatureAllowed } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";
import { ItemTabs } from "@/inventory/StockCard";
import { tm } from "@/inventory/trackingMessages";
import { taxApi, type TaxCode } from "@/tax/api";

import {
  itemUrl,
  itemsApi,
  type AccountPreview,
  type AccountProposal,
  type Category,
  type Item,
  type ItemInput,
  type ItemRefusal,
  type ItemType,
  type TrackingMode,
} from "./api";
import { BarcodeField } from "./BarcodeField";
import { iem } from "./editorMessages";
import { ItemUnitsSection } from "./ItemUnitsSection";
import { um } from "./unitMessages";

/** What the editor holds: text fields as typed, references as ids. */
export interface ItemValues {
  name: string;
  code: string;
  type: ItemType;
  sales_price: string;
  sales_tax_code: string | null;
  sku: string;
  barcode: string;
  category: string | null;
  purchase_price: string;
  purchase_account: string | null;
  purchase_tax_code: string | null;
  is_purchased: boolean;
  sales_account: string | null;
  inventory_account: string | null;
  cogs_account: string | null;
  is_sold: boolean;
  description: string;
  /** Units (H-02-T12): unit ids; precision as a string "0"…"6". */
  base_unit: string | null;
  purchase_unit: string | null;
  sales_unit: string | null;
  quantity_precision: string;
  /** H-06-T02 / T12: batch / serial tracking of tracked stock. */
  tracking_mode: TrackingMode;
}

export const EMPTY_ITEM: ItemValues = {
  name: "",
  code: "",
  type: "service",
  sales_price: "",
  sales_tax_code: null,
  sku: "",
  barcode: "",
  category: null,
  purchase_price: "",
  purchase_account: null,
  purchase_tax_code: null,
  is_purchased: true,
  sales_account: null,
  inventory_account: null,
  cogs_account: null,
  is_sold: true,
  description: "",
  base_unit: null,
  purchase_unit: null,
  sales_unit: null,
  quantity_precision: "4",
  tracking_mode: "none",
};

const money = (value: string | null) => (value === null ? "" : String(Number(value)));

export function valuesOf(item: Item): ItemValues {
  return {
    name: item.name,
    code: item.code,
    type: item.type,
    sales_price: money(item.sales_price),
    sales_tax_code: item.sales_tax_code?.id ?? null,
    sku: item.sku ?? "",
    barcode: item.barcode ?? "",
    category: item.category?.id ?? null,
    purchase_price: money(item.purchase_price),
    purchase_account: item.purchase_account?.id ?? null,
    purchase_tax_code: item.purchase_tax_code?.id ?? null,
    is_purchased: item.is_purchased,
    sales_account: item.sales_account?.id ?? null,
    inventory_account: item.inventory_account?.id ?? null,
    cogs_account: item.cogs_account?.id ?? null,
    is_sold: item.is_sold,
    description: item.description,
    base_unit: item.base_unit?.id ?? null,
    purchase_unit: item.purchase_unit?.id ?? null,
    sales_unit: item.sales_unit?.id ?? null,
    quantity_precision: String(item.quantity_precision ?? 4),
    tracking_mode: item.tracking_mode ?? "none",
  };
}

/** The editor's values as the API takes them (empty text → null for optional fields). */
export function inputOf(values: ItemValues): ItemInput {
  const text = (value: string) => (value.trim() ? value.trim() : null);
  const tracked = values.type === "tracked";
  return {
    name: values.name.trim(),
    code: values.code.trim(),
    type: values.type,
    sales_price: text(values.sales_price),
    sales_tax_code: values.sales_tax_code,
    sku: text(values.sku),
    barcode: text(values.barcode),
    category: values.category,
    purchase_price: text(values.purchase_price),
    purchase_account: values.purchase_account,
    purchase_tax_code: values.purchase_tax_code,
    is_purchased: values.is_purchased,
    sales_account: values.sales_account,
    inventory_account: tracked ? values.inventory_account : null,
    cogs_account: tracked ? values.cogs_account : null,
    is_sold: values.is_sold,
    description: values.description,
    // Empty base unit on a new item: the server takes the organisation's "ea" (each).
    ...(values.base_unit ? { base_unit: values.base_unit } : {}),
    purchase_unit: values.purchase_unit,
    sales_unit: values.sales_unit,
    quantity_precision: Number(values.quantity_precision),
    tracking_mode: tracked ? values.tracking_mode : "none",
  };
}

/** Field errors of a refusal: `{field: [message]}` and the 409 type lock. */
export function fieldErrors(body: ItemRefusal | null): Record<string, string> {
  if (!body) return {};
  const out: Record<string, string> = {};
  if (body.code === "inventory.item.type_locked" && body.detail) out.type = body.detail;
  if (body.code === "inventory.item.base_unit_locked" && body.detail) out.base_unit = body.detail;
  if (body.code === "inventory.item.tracking_locked" && body.detail)
    out.tracking_mode = body.detail;
  for (const [field, value] of Object.entries(body)) {
    if (Array.isArray(value) && typeof value[0] === "string") out[field] = value[0];
  }
  return out;
}

const today = () => new Date().toISOString().slice(0, 10);

function Section({
  title,
  open,
  children,
  id,
}: {
  title: string;
  open?: boolean;
  children: ReactNode;
  id: string;
}) {
  return (
    <details open={open} className="rounded-md border border-border p-4" data-section={id}>
      <summary className="cursor-pointer text-base font-semibold text-fg">{title}</summary>
      <div className="mt-4 grid gap-4 md:grid-cols-2">{children}</div>
    </details>
  );
}

function FieldBox({
  label,
  htmlFor,
  error,
  hint,
  children,
  wide,
}: {
  label: string;
  htmlFor: string;
  error?: string;
  hint?: string;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <div className={`flex flex-col gap-1 ${wide ? "md:col-span-2" : ""}`}>
      <label htmlFor={htmlFor} className="text-sm font-semibold text-fg">
        {label}
      </label>
      {children}
      {hint ? (
        <p id={`${htmlFor}-hint`} className="text-xs text-fg-muted">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${htmlFor}-error`} className="text-sm text-fg-danger" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export function AccountPreviewCard({ accounts }: { accounts: readonly AccountProposal[] }) {
  const fm = useFormatMessage();
  const creating = accounts.some((a) => a.action === "create");
  return (
    <section
      aria-labelledby="item-account-preview"
      className="rounded-md border border-border-accent bg-surface-accent-subtle p-4"
      data-account-preview=""
    >
      <h2 id="item-account-preview" className="text-base font-semibold text-fg">
        {fm(iem.previewTitle)}
      </h2>
      <p className="text-sm text-fg">{fm(creating ? iem.previewCreate : iem.previewExisting)}</p>
      <ul className="mt-2 flex flex-col gap-1">
        {accounts.map((account) => (
          <li key={account.role} className="flex flex-wrap items-center gap-2 text-sm text-fg">
            <span className="text-fg-muted">{fm(iem.previewRole, { role: account.role })}</span>
            <span className="font-semibold">
              {fm(iem.previewRow, { code: account.code, name: account.name })}
            </span>
            {account.action === "create" ? (
              <Badge tone="accent">{fm(iem.previewNew, { gifi: account.gifi })}</Badge>
            ) : null}
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-fg-muted">{fm(iem.previewEdit)}</p>
    </section>
  );
}

export interface ItemEditorProps {
  org: string;
  /** An existing item; empty for a new one. */
  id?: string;
  /** Without the Inventory product, tracked stock is offered locked. */
  inventoryIncluded?: boolean;
  /** Open the camera scanner on arrival (`?scan=1` from the empty items list). */
  scan?: boolean;
  navigate?: (href: string) => void;
}

export function ItemEditor({
  org,
  id,
  inventoryIncluded = true,
  scan = false,
  navigate = (href) => window.location.assign(href),
}: Readonly<ItemEditorProps>) {
  const fm = useFormatMessage();
  const analytics = useFeatureAllowed("inventory.analytics.read"); // H-09-T10: Analytics tab
  const ids = useId();
  const formLabels = useFormLabels();
  const lineLabels = useDocumentLinesLabels("sales");
  const [item, setItem] = useState<Item | null>(null);
  const [values, setValues] = useState<ItemValues>(EMPTY_ITEM);
  const [initial, setInitial] = useState<ItemValues>(EMPTY_ITEM);
  const [loading, setLoading] = useState(Boolean(id));
  const [failed, setFailed] = useState(false);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [salesCodes, setSalesCodes] = useState<TaxCode[]>([]);
  const [purchaseCodes, setPurchaseCodes] = useState<TaxCode[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [preview, setPreview] = useState<AccountPreview | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const dirty = JSON.stringify(values) !== JSON.stringify(initial);
  const guard = useUnsavedChangesGuard(dirty && !busy, navigate);
  const date = today();

  useEffect(() => {
    void accountsApi
      .list(org, "active")
      .then((r) => setAccounts(r.status === 200 ? r.body.results : []))
      .catch(() => setAccounts([]));
    void taxApi
      .codes(org, { side: "sales", date })
      .then((r) => setSalesCodes(r.status === 200 ? r.body.results : []))
      .catch(() => setSalesCodes([]));
    void taxApi
      .codes(org, { side: "purchase", date })
      .then((r) => setPurchaseCodes(r.status === 200 ? r.body.results : []))
      .catch(() => setPurchaseCodes([]));
    void itemsApi
      .categories(org)
      .then((r) => setCategories(r.status === 200 ? r.body.results : []))
      .catch(() => setCategories([]));
  }, [org, date]);

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    void itemsApi.get(org, id).then((result) => {
      setLoading(false);
      if (result.status === 200 && result.body.id) {
        setItem(result.body);
        setValues(valuesOf(result.body));
        setInitial(valuesOf(result.body));
      } else setFailed(true);
    });
  }, [org, id]);

  // The account preview: a tracked item without its inventory or COGS account (H-01-T08).
  const tracked = values.type === "tracked";
  const needsAccounts = tracked && (!values.inventory_account || !values.cogs_account);
  useEffect(() => {
    if (!needsAccounts || !inventoryIncluded) {
      setPreview(null);
      return;
    }
    let cancelled = false;
    void itemsApi
      .accountPreview(org)
      .then((r) => !cancelled && setPreview(r.status === 200 ? r.body : null))
      .catch(() => !cancelled && setPreview(null));
    return () => {
      cancelled = true;
    };
  }, [org, needsAccounts, inventoryIncluded]);

  const picker = useMemo(() => accounts.map(pickerAccount), [accounts]);
  const inventoryAccounts = useMemo<PickerAccount[]>(
    () => picker.filter((a) => a.subtype === "inventory"),
    [picker],
  );
  const cogsAccounts = useMemo<PickerAccount[]>(
    () => picker.filter((a) => a.subtype === "cost_of_sales"),
    [picker],
  );
  const salesPicker = useMemo<PickerTaxCode[]>(() => salesCodes.map(pickerTaxCode), [salesCodes]);
  const purchasePicker = useMemo<PickerTaxCode[]>(
    () => purchaseCodes.map(pickerTaxCode),
    [purchaseCodes],
  );

  const set = <K extends keyof ItemValues>(key: K, value: ItemValues[K]) =>
    setValues((current) => ({ ...current, [key]: value }));

  const save = useCallback(async () => {
    setBusy(true);
    setNotice("");
    const body: ItemInput = inputOf(values);
    if (needsAccounts && preview) body.provision_accounts = true;
    const result = item
      ? await itemsApi.update(org, item.id, body)
      : await itemsApi.create(org, body);
    setBusy(false);
    if ((result.status === 200 || result.status === 201) && result.body.id) {
      setErrors({});
      setItem(result.body);
      const saved = valuesOf(result.body);
      setValues(saved);
      setInitial(saved);
      setNotice(fm(iem.saved));
      if (!item) navigate(itemUrl(org, result.body.id));
      return;
    }
    if (result.body?.code === "inventory.item.accounts_needed" && result.body.accounts) {
      setPreview({ accounts: result.body.accounts, needs_confirmation: true });
    }
    setErrors({ ...fieldErrors(result.body), _form: fm(iem.failed) });
  }, [values, needsAccounts, preview, item, org, fm, navigate]);

  const cancel = useCallback(() => {
    if (item) {
      setValues(initial);
      setErrors({});
    } else navigate(`/o/${org}/inventory/items`);
  }, [item, initial, navigate, org]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        if (!busy) void save();
      } else if (event.key === "Escape" && !guard.pending) {
        const target = event.target as HTMLElement | null;
        if (target?.closest('[role="listbox"], [role="dialog"]')) return;
        cancel();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [save, cancel, busy, guard.pending]);

  const archive = async (restore: boolean) => {
    if (!item) return;
    setBusy(true);
    const result = restore
      ? await itemsApi.restore(org, item.id)
      : await itemsApi.archive(org, item.id);
    setBusy(false);
    if (result.status === 200) {
      setItem(result.body);
      setValues(valuesOf(result.body));
      setInitial(valuesOf(result.body));
    }
  };

  if (loading) return <Skeleton className="h-96" />;
  if (failed)
    return (
      <ErrorState
        title={fm(iem.loadFailed)}
        retryLabel={fm(iem.retry)}
        onRetry={() => window.location.reload()}
      />
    );

  const fid = (name: string) => `${ids}-${name}`;
  const described = (name: string, hint = false) =>
    [hint ? `${fid(name)}-hint` : "", errors[name] ? `${fid(name)}-error` : ""]
      .filter(Boolean)
      .join(" ") || undefined;
  const typeOptions = [
    {
      value: "tracked",
      label: fm(iem.typeTracked),
      description: inventoryIncluded ? fm(iem.typeTrackedHelp) : fm(iem.typeGated),
      disabled: !inventoryIncluded && values.type !== "tracked",
    },
    { value: "untracked", label: fm(iem.typeUntracked), description: fm(iem.typeUntrackedHelp) },
    { value: "service", label: fm(iem.typeService), description: fm(iem.typeServiceHelp) },
  ];
  const taxLabels = {
    typeLabels: lineLabels.taxTypes,
    defaultLabel: lineLabels.taxDefault,
    othersLabel: lineLabels.taxOthers,
    expiredLabel: lineLabels.taxExpired,
    emptyMessage: lineLabels.noTaxCodes,
  };

  return (
    <form
      className="flex max-w-4xl flex-col gap-5"
      data-item-editor=""
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">
          {item ? fm(iem.title, { code: item.code, name: item.name }) : fm(iem.newTitle)}
        </h1>
        <Link href={`/o/${org}/inventory/items`} className="text-sm text-fg-link underline">
          {fm(iem.backToList)}
        </Link>
      </div>
      {item && (item.type === "tracked" || analytics) ? (
        <ItemTabs
          org={org}
          item={item.id}
          current="details"
          tracking={(item.tracking_mode ?? "none") !== "none"}
          stock={item.type === "tracked"}
          analytics={analytics}
        />
      ) : null}
      {item?.archived ? (
        <p className="rounded-md bg-surface-muted p-3 text-sm text-fg">{fm(iem.archivedNotice)}</p>
      ) : null}
      {errors._form ? (
        <p
          role="alert"
          className="rounded-md border border-border-danger p-3 text-sm text-fg-danger"
        >
          {errors._form}
        </p>
      ) : null}
      {notice ? (
        <p role="status" className="text-sm text-fg-success">
          {notice}
        </p>
      ) : null}

      <section aria-labelledby={fid("basics")} className="rounded-md border border-border p-4">
        <h2 id={fid("basics")} className="text-base font-semibold text-fg">
          {fm(iem.basics)}
        </h2>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <FieldBox label={fm(iem.name)} htmlFor={fid("name")} error={errors.name}>
            <Input
              id={fid("name")}
              value={values.name}
              required
              aria-invalid={errors.name ? true : undefined}
              aria-describedby={described("name")}
              onChange={(e) => set("name", e.target.value)}
            />
          </FieldBox>
          <FieldBox
            label={fm(iem.code)}
            htmlFor={fid("code")}
            error={errors.code}
            hint={fm(iem.codeHint)}
          >
            <Input
              id={fid("code")}
              value={values.code}
              required
              aria-invalid={errors.code ? true : undefined}
              aria-describedby={described("code", true)}
              onChange={(e) => set("code", e.target.value)}
            />
          </FieldBox>
          <fieldset className="flex flex-col gap-2 md:col-span-2" data-type-chooser="">
            <legend className="text-sm font-semibold text-fg">{fm(iem.type)}</legend>
            <RadioGroup
              aria-label={fm(iem.type)}
              options={typeOptions}
              value={values.type}
              invalid={Boolean(errors.type)}
              onValueChange={(value) => set("type", value as ItemType)}
            />
            {errors.type ? (
              <p className="text-sm text-fg-danger" role="alert" data-type-error="">
                {errors.type}
              </p>
            ) : null}
          </fieldset>
          <FieldBox
            label={fm(iem.salesPrice)}
            htmlFor={fid("sales_price")}
            error={errors.sales_price}
          >
            <Input
              id={fid("sales_price")}
              inputMode="decimal"
              value={values.sales_price}
              aria-invalid={errors.sales_price ? true : undefined}
              onChange={(e) => set("sales_price", e.target.value)}
            />
          </FieldBox>
          <FieldBox
            label={fm(iem.salesTax)}
            htmlFor={fid("sales_tax_code")}
            error={errors.sales_tax_code}
          >
            <TaxCodePicker
              id={fid("sales_tax_code")}
              codes={salesPicker}
              value={values.sales_tax_code}
              onChange={(code) => set("sales_tax_code", code)}
              side="sales"
              date={date}
              {...taxLabels}
            />
          </FieldBox>
        </div>
      </section>

      {tracked && preview && needsAccounts ? (
        <AccountPreviewCard accounts={preview.accounts} />
      ) : null}

      <Section
        id="identifiers"
        title={fm(iem.identifiers)}
        open={Boolean(values.sku || values.barcode || scan)}
      >
        <FieldBox label={fm(iem.sku)} htmlFor={fid("sku")} error={errors.sku}>
          <Input
            id={fid("sku")}
            value={values.sku}
            aria-invalid={errors.sku ? true : undefined}
            onChange={(e) => set("sku", e.target.value)}
          />
        </FieldBox>
        <BarcodeField
          org={org}
          id={fid("barcode")}
          label={fm(iem.barcode)}
          value={values.barcode}
          onChange={(barcode) => set("barcode", barcode)}
          error={errors.barcode}
          exclude={item?.id}
          autoScan={scan}
        />
        <FieldBox label={fm(iem.category)} htmlFor={fid("category")} error={errors.category}>
          <select
            id={fid("category")}
            value={values.category ?? ""}
            onChange={(e) => set("category", e.target.value || null)}
            className="min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg"
          >
            <option value="">{fm(iem.noCategory)}</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.full_name}
              </option>
            ))}
          </select>
        </FieldBox>
      </Section>

      <Section id="purchasing" title={fm(iem.purchasing)} open={Boolean(values.purchase_price)}>
        <FieldBox
          label={fm(iem.purchasePrice)}
          htmlFor={fid("purchase_price")}
          error={errors.purchase_price}
        >
          <Input
            id={fid("purchase_price")}
            inputMode="decimal"
            value={values.purchase_price}
            aria-invalid={errors.purchase_price ? true : undefined}
            onChange={(e) => set("purchase_price", e.target.value)}
          />
        </FieldBox>
        <FieldBox
          label={fm(iem.purchaseAccount)}
          htmlFor={fid("purchase_account")}
          error={errors.purchase_account}
        >
          <AccountPicker
            id={fid("purchase_account")}
            accounts={picker}
            context="purchase"
            value={values.purchase_account}
            onChange={(account) => set("purchase_account", account)}
            typeLabels={lineLabels.accountTypes}
            emptyMessage={fm(iem.noAccounts)}
          />
        </FieldBox>
        <FieldBox
          label={fm(iem.purchaseTax)}
          htmlFor={fid("purchase_tax_code")}
          error={errors.purchase_tax_code}
        >
          <TaxCodePicker
            id={fid("purchase_tax_code")}
            codes={purchasePicker}
            value={values.purchase_tax_code}
            onChange={(code) => set("purchase_tax_code", code)}
            side="purchase"
            date={date}
            {...taxLabels}
          />
        </FieldBox>
        <div className="flex items-end">
          <Checkbox
            label={fm(iem.isPurchased)}
            checked={values.is_purchased}
            onCheckedChange={(checked) => set("is_purchased", checked === true)}
          />
        </div>
      </Section>

      <Section
        id="accounts"
        title={fm(iem.accounts)}
        open={Boolean(errors.sales_account || errors.inventory_account || errors.cogs_account)}
      >
        <FieldBox
          label={fm(iem.salesAccount)}
          htmlFor={fid("sales_account")}
          error={errors.sales_account}
        >
          <AccountPicker
            id={fid("sales_account")}
            accounts={picker}
            context="sales"
            value={values.sales_account}
            onChange={(account) => set("sales_account", account)}
            typeLabels={lineLabels.accountTypes}
            emptyMessage={fm(iem.noAccounts)}
          />
        </FieldBox>
        <div className="flex items-end">
          <Checkbox
            label={fm(iem.isSold)}
            checked={values.is_sold}
            onCheckedChange={(checked) => set("is_sold", checked === true)}
          />
        </div>
        {tracked ? (
          <>
            <FieldBox
              label={fm(iem.inventoryAccount)}
              htmlFor={fid("inventory_account")}
              error={errors.inventory_account}
            >
              <AccountPicker
                id={fid("inventory_account")}
                accounts={inventoryAccounts}
                value={values.inventory_account}
                onChange={(account) => set("inventory_account", account)}
                typeLabels={lineLabels.accountTypes}
                emptyMessage={fm(iem.noAccounts)}
              />
            </FieldBox>
            <FieldBox
              label={fm(iem.cogsAccount)}
              htmlFor={fid("cogs_account")}
              error={errors.cogs_account}
            >
              <AccountPicker
                id={fid("cogs_account")}
                accounts={cogsAccounts}
                value={values.cogs_account}
                onChange={(account) => set("cogs_account", account)}
                typeLabels={lineLabels.accountTypes}
                emptyMessage={fm(iem.noAccounts)}
              />
            </FieldBox>
          </>
        ) : null}
      </Section>

      <Section
        id="units"
        title={fm(um.section)}
        open={Boolean(tracked || values.purchase_unit || values.sales_unit || errors.base_unit)}
      >
        <ItemUnitsSection
          org={org}
          itemId={item?.id ?? null}
          values={values}
          onChange={(key, value) => setValues((current) => ({ ...current, [key]: value }))}
          locked={item?.base_unit_locked ?? null}
          errors={{
            base_unit: errors.base_unit,
            purchase_unit: errors.purchase_unit,
            sales_unit: errors.sales_unit,
          }}
        />
      </Section>

      {tracked ? (
        <Section
          id="tracking"
          title={fm(tm.modeLabel)}
          open={values.tracking_mode !== "none" || Boolean(errors.tracking_mode)}
        >
          <FieldBox
            label={fm(tm.modeLabel)}
            htmlFor={fid("tracking_mode")}
            error={errors.tracking_mode}
            wide
          >
            <select
              id={fid("tracking_mode")}
              value={values.tracking_mode}
              disabled={Boolean(item?.tracking_locked)}
              onChange={(e) => set("tracking_mode", e.target.value as TrackingMode)}
              className="min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg"
            >
              <option value="none">{fm(tm.modeNone)}</option>
              <option value="batch">{fm(tm.modeBatch)}</option>
              <option value="serial">{fm(tm.modeSerial)}</option>
            </select>
          </FieldBox>
          {item?.tracking_locked ? (
            <p className="text-sm text-fg-warning" data-tracking-locked="">
              {item.tracking_locked}
            </p>
          ) : null}
        </Section>
      ) : null}

      <Section id="description" title={fm(iem.more)} open={Boolean(values.description)}>
        <FieldBox
          label={fm(iem.description)}
          htmlFor={fid("description")}
          error={errors.description}
          wide
        >
          <textarea
            id={fid("description")}
            value={values.description}
            rows={3}
            onChange={(e) => set("description", e.target.value)}
            className="rounded-md border border-border bg-surface p-2 text-sm text-fg"
          />
        </FieldBox>
      </Section>

      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" variant="primary" disabled={busy} aria-keyshortcuts="Control+Enter">
          {busy ? fm(iem.saving) : fm(iem.save)}
        </Button>
        <Button type="button" onClick={cancel} disabled={busy} aria-keyshortcuts="Escape">
          {fm(iem.cancel)}
        </Button>
        {item ? (
          <Button type="button" onClick={() => void archive(item.archived)} disabled={busy}>
            {item.archived ? fm(iem.restore) : fm(iem.archive)}
          </Button>
        ) : null}
        <span className="text-xs text-fg-muted">{fm(iem.keyboardHint)}</span>
      </div>
      <UnsavedChangesDialog guard={guard} labels={formLabels} />
    </form>
  );
}
