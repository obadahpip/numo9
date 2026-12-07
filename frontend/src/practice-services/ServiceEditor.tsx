"use client";

import {
  Badge,
  Button,
  Checkbox,
  ChevronDownIcon,
  CloseIcon,
  CurrencyInput,
  Drawer,
  formatMoney,
  INPUT_BASE,
  Input,
  TaxCodePicker,
  todayIn,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState, type ReactNode } from "react";
import { Controller, useFieldArray, useForm, type Resolver } from "react-hook-form";
import { z } from "zod";

import { useAmountHint } from "@/components/useAmountHint";
import { useFormatMessage, type FormatMessage } from "@/i18n";

import {
  BILLING_TYPES,
  DELIVERABLE_KINDS,
  servicesApi,
  type BillingType,
  type Category,
  type Deliverable,
  type DeliverableKind,
  type Refusal,
  type Service,
  type ServicePrice,
  type TaxCodes,
} from "./api";
import { m } from "./messages";

const BILLING_LABELS = {
  one_off: m.billing_one_off,
  monthly: m.billing_monthly,
  quarterly: m.billing_quarterly,
  annual: m.billing_annual,
  per_unit: m.billing_per_unit,
} as const;

const KIND_LABELS = { task: m.kind_task, document: m.kind_document, review: m.kind_review };

export interface EditorValues {
  name: string;
  code: string;
  description: string;
  category: string;
  billing_type: BillingType;
  unit_label: string;
  default_tax_code: string;
  portal_visible: boolean;
  price: string | null;
  deliverables: { key: string; label: string; kind: DeliverableKind; days: string }[];
}

/** The form's rules (zod); messages are keys the form translates. */
export function editorSchema(creating: boolean) {
  return z
    .object({
      name: z.string().trim().min(1, "required"),
      code: z.string().trim().max(20),
      description: z.string().max(1000),
      category: z.string(),
      billing_type: z.enum(["one_off", "monthly", "quarterly", "annual", "per_unit"]),
      unit_label: z.string().trim().max(40),
      default_tax_code: z.string().min(1, "required"),
      portal_visible: z.boolean(),
      price: z.string().nullable(),
      deliverables: z.array(
        z.object({
          key: z.string(),
          label: z.string().trim().min(1, "required").max(120),
          kind: z.enum(["task", "document", "review"]),
          days: z.string().regex(/^(\d{1,3})?$/, "required"),
        }),
      ),
    })
    .superRefine((values, ctx) => {
      if (values.billing_type === "per_unit" && !values.unit_label.trim())
        ctx.addIssue({ code: "custom", path: ["unit_label"], message: "unitRequired" });
      if (creating && (values.price === null || Number(values.price) < 0))
        ctx.addIssue({ code: "custom", path: ["price"], message: "priceInvalid" });
    });
}

function zodResolver(creating: boolean): Resolver<EditorValues> {
  return async (values) => {
    const parsed = editorSchema(creating).safeParse(values);
    if (parsed.success) return { values, errors: {} };
    const errors: Record<string, unknown> = {};
    for (const issue of parsed.error.issues) {
      const path = issue.path.join(".");
      if (!(path in errors)) errors[path] = { type: "zod", message: issue.message };
    }
    // react-hook-form wants nested errors for array fields: deliverables.0.label → nested.
    const nested: Record<string, unknown> = {};
    for (const [path, error] of Object.entries(errors)) {
      const parts = path.split(".");
      let cursor = nested as Record<string, unknown>;
      parts.slice(0, -1).forEach((part) => {
        cursor[part] = (cursor[part] as Record<string, unknown>) ?? {};
        cursor = cursor[part] as Record<string, unknown>;
      });
      cursor[parts.at(-1)!] = error;
    }
    return { values: {}, errors: nested as never };
  };
}

/** A checklist item key from its label: "Bank statements" → "bank_statements". */
export function itemKey(label: string, taken: Set<string>): string {
  const base =
    label
      .normalize("NFKD")
      .replace(/[̀-ͯ]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 36) || "item";
  let key = base;
  for (let n = 2; taken.has(key); n += 1) key = `${base}_${n}`;
  taken.add(key);
  return key;
}

function toValues(service: Service | null): EditorValues {
  return {
    name: service?.name ?? "",
    code: service?.code ?? "",
    description: service?.description ?? "",
    category: service?.category?.id ?? "",
    billing_type: service?.billing_type ?? "monthly",
    unit_label: service?.unit_label ?? "",
    default_tax_code: service?.default_tax_code ?? "",
    portal_visible: service?.portal_visible ?? false,
    price: null,
    deliverables: (service?.deliverables ?? []).map((d) => ({
      key: d.key,
      label: d.label,
      kind: d.kind,
      days: d.due_offset_days === null ? "" : String(d.due_offset_days),
    })),
  };
}

function deliverablesOf(values: EditorValues): Deliverable[] {
  const taken = new Set(values.deliverables.map((d) => d.key).filter(Boolean));
  return values.deliverables.map((d) => ({
    key: d.key || itemKey(d.label, taken),
    label: d.label.trim(),
    kind: d.kind,
    due_offset_days: d.days === "" ? null : Number(d.days),
  }));
}

function FieldRow({
  id,
  label,
  error,
  hint,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-semibold text-fg">
        {label}
      </label>
      {children}
      {hint ? (
        <p id={`${id}-hint`} className="text-xs text-fg-muted">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="text-sm font-medium text-fg-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

function errorText(t: FormatMessage, message: string | undefined): string | undefined {
  if (!message) return undefined;
  const key = message as keyof typeof m;
  return key in m ? t(m[key]) : message;
}

export interface ServiceEditorProps {
  practice: string;
  /** The service to edit; null = a new one. */
  service: Service | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: (service: Service) => void;
  /** Archive / restore and delete an existing service (O-01-T13); shown in the footer. */
  onArchive?: (service: Service) => void;
  onDelete?: (service: Service) => void;
  /** Rendered beside the form: the "Client sees" card, fed the live values (O-01-T12). */
  preview?: (values: EditorValues, taxCodes: TaxCodes | null) => ReactNode;
}

/**
 * Service editor drawer (O-01-T11, wireframe o01-601): name, code, description, category,
 * billing type (unit for per-unit), tax code — the design-system picker limited to *sales* codes
 * in force today in the practice's billing organisation — portal-visible, deliverables checklist
 * (kind, label, due days; reorder, remove) and, for a new service, its first price; editing a
 * service shows its dated price schedule ("$375.00 from 2027-01-01") where a future price is
 * added or withdrawn. react-hook-form + zod; refusals from the server land on their field.
 */
export function ServiceEditor({
  practice,
  service,
  open,
  onOpenChange,
  onSaved,
  onArchive,
  onDelete,
  preview,
}: ServiceEditorProps) {
  const t = useFormatMessage();
  const amountHint = useAmountHint();
  const locale = useLocale() as AppLocale;
  const creating = service === null;
  const formId = useId();
  const today = todayIn();
  const [taxCodes, setTaxCodes] = useState<TaxCodes | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [prices, setPrices] = useState<ServicePrice[]>([]);
  const [newPrice, setNewPrice] = useState<{ amount: string | null; from: string }>({
    amount: null,
    from: "",
  });
  const [serverError, setServerError] = useState<{ field: string; detail: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const form = useForm<EditorValues>({
    defaultValues: toValues(service),
    resolver: zodResolver(creating),
  });
  const { control, register, handleSubmit, reset, watch, formState } = form;
  const items = useFieldArray({ control, name: "deliverables" });
  const values = watch();

  useEffect(() => {
    if (!open) return;
    reset(toValues(service));
    setServerError(null);
    setNewPrice({ amount: null, from: "" });
    void servicesApi.taxCodes(practice).then((result) => {
      if (result.status !== 200) return;
      setTaxCodes(result.body);
      if (!service && result.body.codes.length > 0) {
        const preferred =
          result.body.codes.find((c) => c.code.endsWith(".standard")) ?? result.body.codes[0]!;
        form.setValue("default_tax_code", preferred.code);
      }
    });
    void servicesApi.categories(practice).then((result) => {
      if (result.status === 200) setCategories(result.body.categories);
    });
    if (service) void loadPrices(service.id);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- reload when the drawer opens
  }, [open, service, practice]);

  const loadPrices = async (id: string) => {
    const result = await servicesApi.prices(id);
    if (result.status === 200) setPrices(result.body.prices);
  };

  const fieldError = (name: keyof EditorValues | string): string | undefined => {
    if (serverError?.field === name) return serverError.detail;
    const error = (formState.errors as Record<string, { message?: string } | undefined>)[name];
    return errorText(t, error?.message);
  };

  const submit = handleSubmit(async (data) => {
    setBusy(true);
    setServerError(null);
    const body = {
      name: data.name,
      code: data.code,
      description: data.description,
      category: data.category || null,
      billing_type: data.billing_type,
      unit_label: data.billing_type === "per_unit" ? data.unit_label : "",
      default_tax_code: data.default_tax_code,
      portal_visible: data.portal_visible,
      deliverables: deliverablesOf(data),
    };
    const result = creating
      ? await servicesApi.create(practice, { ...body, price: data.price ?? "" })
      : await servicesApi.update(service.id, body);
    setBusy(false);
    if (result.status === 200 || result.status === 201) {
      onSaved(result.body);
      return;
    }
    const refused = result.body as Refusal;
    setServerError({
      field: refused.field ?? "form",
      detail: refused.detail ?? t(m.failed),
    });
  });

  const schedulePrice = async () => {
    if (!service || newPrice.amount === null || !newPrice.from) return;
    setServerError(null);
    const result = await servicesApi.schedulePrice(service.id, newPrice.amount, newPrice.from);
    if (result.status === 201) {
      setNewPrice({ amount: null, from: "" });
      await loadPrices(service.id);
    } else {
      const refused = result.body as Refusal;
      setServerError({ field: "schedule", detail: refused.detail ?? t(m.failed) });
    }
  };

  const withdraw = async (price: ServicePrice) => {
    if (!service) return;
    const result = await servicesApi.removePrice(service.id, price.id);
    if (result.status === 204) await loadPrices(service.id);
    else setServerError({ field: "schedule", detail: result.body.detail ?? t(m.failed) });
  };

  const id = (name: string) => `${formId}-${name}`;
  const pickerCodes = (taxCodes?.codes ?? []).map((code) => ({ ...code, id: code.code }));

  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      title={creating ? t(m.editorNewTitle) : t(m.editorEditTitle, { name: service.name })}
      closeLabel={t(m.close)}
      size="lg"
      footer={
        <>
          {service && onDelete ? (
            <Button variant="danger" onClick={() => onDelete(service)}>
              {t(m.deleteButton)}
            </Button>
          ) : null}
          {service && onArchive ? (
            <Button variant="secondary" onClick={() => onArchive(service)}>
              {service.archived ? t(m.unarchive) : t(m.archive)}
            </Button>
          ) : null}
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {t(m.cancel)}
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={busy}>
            {busy ? t(m.saving) : t(m.save)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-6 lg:flex-row">
        <form
          id={formId}
          noValidate
          onSubmit={(event) => void submit(event)}
          className="flex flex-1 flex-col gap-4"
          data-service-editor=""
        >
          {serverError?.field === "form" || serverError?.field === "non_field_errors" ? (
            <p role="alert" className="text-sm font-medium text-fg-danger">
              {serverError.detail}
            </p>
          ) : null}
          <div className="grid gap-4 sm:grid-cols-[1fr_10rem]">
            <FieldRow id={id("name")} label={t(m.fieldName)} error={fieldError("name")}>
              <Input
                id={id("name")}
                invalid={!!fieldError("name")}
                aria-describedby={fieldError("name") ? `${id("name")}-error` : undefined}
                {...register("name")}
              />
            </FieldRow>
            <FieldRow
              id={id("code")}
              label={t(m.fieldCode)}
              hint={creating ? t(m.fieldCodeHint) : undefined}
              error={fieldError("code")}
            >
              <Input id={id("code")} invalid={!!fieldError("code")} {...register("code")} />
            </FieldRow>
          </div>
          <FieldRow id={id("description")} label={t(m.fieldDescription)}>
            <textarea
              id={id("description")}
              rows={2}
              className={`${INPUT_BASE} border-border py-2`}
              {...register("description")}
            />
          </FieldRow>
          <div className="grid gap-4 sm:grid-cols-2">
            <FieldRow id={id("category")} label={t(m.fieldCategory)}>
              <select
                id={id("category")}
                className={`${INPUT_BASE} border-border`}
                {...register("category")}
              >
                <option value="">{t(m.noCategory)}</option>
                {categories.map((category) => (
                  <option key={category.id} value={category.id}>
                    {category.name}
                  </option>
                ))}
              </select>
            </FieldRow>
            <FieldRow id={id("billing")} label={t(m.fieldBilling)}>
              <select
                id={id("billing")}
                className={`${INPUT_BASE} border-border`}
                {...register("billing_type")}
              >
                {BILLING_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {t(BILLING_LABELS[type])}
                  </option>
                ))}
              </select>
            </FieldRow>
          </div>
          {values.billing_type === "per_unit" ? (
            <FieldRow id={id("unit")} label={t(m.fieldUnit)} error={fieldError("unit_label")}>
              <Input
                id={id("unit")}
                invalid={!!fieldError("unit_label")}
                {...register("unit_label")}
              />
            </FieldRow>
          ) : null}
          <FieldRow id={id("tax")} label={t(m.fieldTaxCode)} error={fieldError("default_tax_code")}>
            <Controller
              control={control}
              name="default_tax_code"
              render={({ field }) => (
                <TaxCodePicker
                  id={id("tax")}
                  codes={pickerCodes}
                  value={field.value || null}
                  onChange={(code) => field.onChange(code ?? "")}
                  side="sales"
                  date={today}
                  typeLabels={{
                    taxable: t(m.taxable),
                    zero_rated: t(m.zeroRated),
                    exempt: t(m.exempt),
                    out_of_scope: t(m.outOfScope),
                  }}
                  defaultLabel={t(m.taxCodesLabel)}
                  othersLabel={t(m.taxCodesLabel)}
                  expiredLabel={t(m.taxExpired)}
                  emptyMessage={t(m.taxNoMatch)}
                  invalid={!!fieldError("default_tax_code")}
                />
              )}
            />
          </FieldRow>
          {taxCodes && !taxCodes.registered ? (
            <div
              role="note"
              className="rounded-md border border-border bg-surface-warning-subtle p-3 text-sm"
              data-not-registered=""
            >
              <p className="font-semibold text-fg">{t(m.notRegisteredTitle)}</p>
              <p className="text-fg-muted">{t(m.notRegisteredBody)}</p>
            </div>
          ) : null}
          {creating ? (
            <FieldRow id={id("price")} label={t(m.fieldPrice)} error={fieldError("price")}>
              <Controller
                control={control}
                name="price"
                render={({ field }) => (
                  <CurrencyInput
                    id={id("price")}
                    value={field.value}
                    onChange={field.onChange}
                    locale={locale}
                    unreadableMessage={t(m.unreadable)}
                    ambiguousMessage={amountHint}
                    invalid={!!fieldError("price")}
                  />
                )}
              />
            </FieldRow>
          ) : (
            <section className="flex flex-col gap-2" aria-labelledby={id("schedule")}>
              <h3 id={id("schedule")} className="text-base font-bold text-fg">
                {t(m.schedule)}
              </h3>
              <ul className="flex flex-col gap-1" data-price-schedule="">
                {prices.map((price) => {
                  const future = price.effective_from > today;
                  const current =
                    !future && (price.effective_to === null || price.effective_to >= today);
                  return (
                    <li key={price.id} className="flex items-center gap-2 text-sm">
                      <span className="tabular-nums">
                        {t(m.scheduleRow, {
                          price: formatMoney(price.amount, { locale, currency: price.currency }),
                          date: price.effective_from,
                        })}
                      </span>
                      {current ? <Badge tone="success">{t(m.scheduleToday)}</Badge> : null}
                      {future ? (
                        <>
                          <Badge tone="info">{t(m.scheduleFuture)}</Badge>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => void withdraw(price)}
                            aria-label={t(m.scheduleWithdraw, { date: price.effective_from })}
                          >
                            <CloseIcon />
                          </Button>
                        </>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
              <div className="flex flex-wrap items-end gap-2">
                <FieldRow id={id("new-price")} label={t(m.scheduleAmount)}>
                  <CurrencyInput
                    id={id("new-price")}
                    value={newPrice.amount}
                    onChange={(amount) => setNewPrice({ ...newPrice, amount })}
                    locale={locale}
                    unreadableMessage={t(m.unreadable)}
                    ambiguousMessage={amountHint}
                  />
                </FieldRow>
                <FieldRow id={id("new-from")} label={t(m.scheduleFrom)}>
                  <Input
                    id={id("new-from")}
                    type="date"
                    min={today}
                    value={newPrice.from}
                    onChange={(event) => setNewPrice({ ...newPrice, from: event.target.value })}
                  />
                </FieldRow>
                <Button variant="secondary" onClick={() => void schedulePrice()}>
                  {t(m.scheduleAdd)}
                </Button>
              </div>
              <p className="text-xs text-fg-muted">{t(m.scheduleHint)}</p>
              {serverError?.field === "schedule" ||
              serverError?.field === "effective_from" ||
              serverError?.field === "amount" ? (
                <p role="alert" className="text-sm font-medium text-fg-danger">
                  {serverError.detail}
                </p>
              ) : null}
            </section>
          )}
          <section className="flex flex-col gap-2" aria-labelledby={id("deliverables")}>
            <h3 id={id("deliverables")} className="text-base font-bold text-fg">
              {t(m.deliverables)}
            </h3>
            <p className="text-xs text-fg-muted">{t(m.deliverablesHint)}</p>
            {fieldError("deliverables") ? (
              <p role="alert" className="text-sm font-medium text-fg-danger">
                {fieldError("deliverables")}
              </p>
            ) : null}
            <ol className="flex flex-col gap-2" data-deliverables="">
              {items.fields.map((item, index) => {
                const n = index + 1;
                const labelError = (
                  formState.errors.deliverables as { label?: { message?: string } }[] | undefined
                )?.[index]?.label?.message;
                return (
                  <li key={item.id} className="flex flex-wrap items-start gap-2">
                    <select
                      aria-label={t(m.itemKind, { n })}
                      className={`${INPUT_BASE} w-32 border-border`}
                      {...register(`deliverables.${index}.kind`)}
                    >
                      {DELIVERABLE_KINDS.map((kind) => (
                        <option key={kind} value={kind}>
                          {t(KIND_LABELS[kind])}
                        </option>
                      ))}
                    </select>
                    <div className="flex min-w-48 flex-1 flex-col">
                      <Input
                        aria-label={t(m.itemLabel, { n })}
                        invalid={!!labelError}
                        {...register(`deliverables.${index}.label`)}
                      />
                      {labelError ? (
                        <span className="text-sm text-fg-danger">{errorText(t, labelError)}</span>
                      ) : null}
                    </div>
                    <Input
                      aria-label={t(m.itemDays, { n })}
                      inputMode="numeric"
                      className="w-20"
                      {...register(`deliverables.${index}.days`)}
                    />
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={t(m.itemUp, { n })}
                      disabled={index === 0}
                      onClick={() => items.move(index, index - 1)}
                    >
                      <span className="inline-flex rotate-180">
                        <ChevronDownIcon />
                      </span>
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={t(m.itemRemove, { n })}
                      onClick={() => items.remove(index)}
                    >
                      <CloseIcon />
                    </Button>
                  </li>
                );
              })}
            </ol>
            <div>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => items.append({ key: "", label: "", kind: "task", days: "" })}
              >
                {t(m.addItem)}
              </Button>
            </div>
          </section>
          <Controller
            control={control}
            name="portal_visible"
            render={({ field }) => (
              <Checkbox
                label={t(m.fieldPortal)}
                checked={field.value}
                onCheckedChange={(checked) => field.onChange(checked === true)}
              />
            )}
          />
        </form>
        {preview ? <aside className="lg:w-72">{preview(values, taxCodes)}</aside> : null}
      </div>
    </Drawer>
  );
}
