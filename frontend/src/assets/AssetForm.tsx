"use client";

/**
 * The asset form (I-01-T17, wireframe i01-118), `/o/:org/accounting/fixed-assets/new` and
 * `/…/fixed-assets/:id`: the header (name, number, type with its three accounts, serial,
 * location, purchase and in-service dates, cost, source), then two clear columns — **Accounting
 * book** (method, useful life or rate, residual, convention, opening accumulated amortization for
 * an asset bought before the register's start date) and **Tax book (CCA)** (the CCA class picker,
 * half-year rule, AII, immediate expensing — options a class doesn't allow are disabled with the
 * reason) — and the live five-year schedule preview on the right, recalculated
 * `PREVIEW_DEBOUNCE_MS` after the last change (well under 300 ms) through `POST
 * assets/schedule-preview` — nothing is saved by the preview.
 *
 * A new asset takes its type's defaults (book method, life, CCA class); "Save draft" or "Save and
 * register"; a draft has Register and Delete; a registered asset stays editable (the history
 * keeps every change); a disposed one is read-only. `?document=` (the inbox's "Create a fixed
 * asset", I-01-T12) saves through `assets/from-document`, attaching the file. Refusals show
 * under their fields (400) or as an alert (409).
 */
import { Button, ErrorState, Input, Skeleton, formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useRef, useState, type FormEvent } from "react";

import { RecordHistory } from "@/audit/RecordHistory";
import { apiRequest } from "@/auth/client";
import type { FileDocument } from "@/files/api";
import { useFormatMessage } from "@/i18n";

import {
  assetUrl,
  assetsApi,
  fieldError,
  registerUrl,
  type Asset,
  type AssetInput,
  type AssetRefusal,
  type AssetType,
  type BookMethod,
  type CCAClass,
  type Convention,
} from "./api";
import { CCAClassPicker } from "./CCAClassPicker";
import { DisposalDrawer } from "./disposals/DisposalDrawer";
import { DisposalList } from "./disposals/DisposalList";
import { dm } from "./disposals/messages";
import { afm } from "./formMessages";
import { assetLabels } from "./messages";
import { SchedulePreview, type PreviewState } from "./SchedulePreview";

/** Wait after the last change before recalculating the preview. */
export const PREVIEW_DEBOUNCE_MS = 150;

export interface FormValues {
  name: string;
  number: string;
  asset_type: string;
  serial_number: string;
  location: string;
  purchase_date: string;
  in_service_date: string;
  cost: string;
  residual_value: string;
  book_method: BookMethod;
  book_rate: string;
  useful_life_months: string;
  convention: Convention;
  cca_class_no: string;
  half_year_rule: boolean;
  aii_flag: boolean;
  immediate_expensing: boolean;
  opening_accum_dep: string;
}

const EMPTY: FormValues = {
  name: "",
  number: "",
  asset_type: "",
  serial_number: "",
  location: "",
  purchase_date: "",
  in_service_date: "",
  cost: "",
  residual_value: "",
  book_method: "sl",
  book_rate: "",
  useful_life_months: "",
  convention: "full_month",
  cca_class_no: "",
  half_year_rule: true,
  aii_flag: false,
  immediate_expensing: false,
  opening_accum_dep: "",
};

export function valuesOf(asset: Asset): FormValues {
  return {
    name: asset.name,
    number: asset.number,
    asset_type: asset.asset_type.id,
    serial_number: asset.serial_number,
    location: asset.location,
    purchase_date: asset.purchase_date ?? "",
    in_service_date: asset.in_service_date ?? "",
    cost: asset.cost,
    residual_value: asset.residual_value === "0.00" ? "" : asset.residual_value,
    book_method: asset.book_method,
    book_rate: asset.book_rate ?? "",
    useful_life_months: asset.useful_life_months ? String(asset.useful_life_months) : "",
    convention: asset.convention,
    cca_class_no: asset.cca_class?.class_no ?? "",
    half_year_rule: asset.half_year_rule,
    aii_flag: asset.aii_flag,
    immediate_expensing: asset.immediate_expensing,
    opening_accum_dep: asset.opening_accum_dep === "0.00" ? "" : asset.opening_accum_dep,
  };
}

/** The values as the API's input (empty text left out; the method's other field cleared). */
export function inputOf(values: FormValues): AssetInput {
  const money = (text: string) => text.replace(/[$,\s]/g, "");
  const input: AssetInput = {
    name: values.name.trim(),
    number: values.number.trim(),
    serial_number: values.serial_number.trim(),
    location: values.location.trim(),
    purchase_date: values.purchase_date || null,
    in_service_date: values.in_service_date || null,
    book_method: values.book_method,
    convention: values.convention,
    cca_class_no: values.cca_class_no,
    half_year_rule: values.half_year_rule,
    aii_flag: values.aii_flag,
    immediate_expensing: values.immediate_expensing,
  };
  if (values.asset_type) input.asset_type = values.asset_type;
  if (values.cost.trim()) input.cost = money(values.cost);
  input.residual_value = values.residual_value.trim() ? money(values.residual_value) : "0";
  input.opening_accum_dep = values.opening_accum_dep.trim() ? money(values.opening_accum_dep) : "0";
  if (values.book_method === "sl") {
    input.book_rate = null;
    input.useful_life_months = values.useful_life_months.trim()
      ? Number(values.useful_life_months)
      : null;
  } else {
    input.useful_life_months = null;
    input.book_rate = values.book_rate.trim() ? values.book_rate.replace("%", "").trim() : null;
  }
  return input;
}

export interface AssetFormProps {
  org: string;
  id?: string;
  documentId?: string | null;
  navigate?: (href: string) => void;
}

const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
const select = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm font-normal";

export function AssetForm({
  org,
  id,
  documentId = null,
  navigate = (href) => window.location.assign(href),
}: Readonly<AssetFormProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [values, setValues] = useState<FormValues>(EMPTY);
  const [asset, setAsset] = useState<Asset | null>(null);
  const [types, setTypes] = useState<AssetType[]>([]);
  const [startDate, setStartDate] = useState<string>("");
  const [loading, setLoading] = useState<"loading" | "ready" | "failed">(id ? "loading" : "ready");
  const [attempt, setAttempt] = useState(0);
  const [errors, setErrors] = useState<AssetRefusal | null>(null);
  const [alert, setAlert] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<PreviewState>({ kind: "idle" });
  const [cca, setCca] = useState<CCAClass | null>(null);
  const [documentName, setDocumentName] = useState("");
  const [disposing, setDisposing] = useState(false);
  const [disposals, setDisposals] = useState(0);
  const sequence = useRef(0);

  useEffect(() => {
    if (id || !documentId) return;
    let cancelled = false;
    void apiRequest<FileDocument>(`/api/v1/o/${encodeURIComponent(org)}/files/${documentId}`).then(
      (result) => {
        if (cancelled || result.status !== 200 || !result.body?.name) return;
        const name = result.body.name;
        setDocumentName(name);
        setValues((current) =>
          current.name ? current : { ...current, name: name.replace(/\.[A-Za-z0-9]{1,5}$/, "") },
        );
      },
    );
    return () => {
      cancelled = true;
    };
  }, [org, id, documentId]);

  useEffect(() => {
    let cancelled = false;
    void assetsApi.types(org).then((result) => {
      if (cancelled || result.status !== 200 || !Array.isArray(result.body?.results)) return;
      setTypes(result.body.results);
      if (!id && result.body.results.length === 1)
        setValues((v) => ({ ...v, asset_type: v.asset_type || result.body.results[0]!.id }));
    });
    void assetsApi.overview(org).then((result) => {
      if (!cancelled && result.status === 200 && result.body?.start_date)
        setStartDate(result.body.start_date);
    });
    return () => {
      cancelled = true;
    };
  }, [org, id]);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setLoading("loading");
    void assetsApi.get(org, id).then((result) => {
      if (cancelled) return;
      if (result.status === 200 && result.body?.id) {
        setAsset(result.body);
        setValues(valuesOf(result.body));
        setCca(result.body.cca_class);
        setLoading("ready");
      } else setLoading("failed");
    });
    return () => {
      cancelled = true;
    };
  }, [org, id, attempt]);

  const kind = types.find((t) => t.id === values.asset_type) ?? null;
  const set = <K extends keyof FormValues>(key: K, value: FormValues[K]) =>
    setValues((current) => ({ ...current, [key]: value }));

  // A new asset (or a draft whose type changes) takes the type's defaults.
  const chooseType = (typeId: string) => {
    const chosen = types.find((t) => t.id === typeId);
    setValues((current) => {
      const next = { ...current, asset_type: typeId };
      if (chosen && (!asset || asset.status === "draft")) {
        // The published depreciation template for the type wins over its defaults (I-04-T06).
        const start = chosen.starting;
        const life = start ? start.useful_life_months : chosen.default_useful_life_months;
        next.book_method = start ? start.book_method : chosen.default_book_method;
        next.useful_life_months = life ? String(life) : "";
        next.book_rate = (start ? start.book_rate : chosen.default_book_rate) ?? "";
        next.cca_class_no = start ? start.cca_class_no : chosen.default_cca_class_no;
        if (start) {
          next.convention = start.convention;
          if (start.half_year_rule !== null) next.half_year_rule = start.half_year_rule;
        }
      }
      return next;
    });
  };

  const input = useMemo(() => inputOf(values), [values]);
  const previewKey = JSON.stringify(input);

  useEffect(() => {
    if (!values.asset_type && !asset) {
      setPreview({ kind: "idle" });
      return;
    }
    const mine = ++sequence.current;
    setPreview((current) => ({
      kind: "loading",
      last:
        current.kind === "ready" ? current.data : current.kind === "loading" ? current.last : null,
    }));
    const timer = setTimeout(() => {
      void assetsApi
        .preview(org, asset ? { ...input, id: asset.id } : input)
        .then((result) => {
          if (mine !== sequence.current) return; // a newer change is on its way
          if (result.status === 200 && Array.isArray(result.body?.rows))
            setPreview({ kind: "ready", data: result.body });
          else setPreview({ kind: "failed" });
        })
        .catch(() => mine === sequence.current && setPreview({ kind: "failed" }));
    }, PREVIEW_DEBOUNCE_MS);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- previewKey stands for input
  }, [org, previewKey, asset?.id]);

  const refuse = useCallback(
    (body: AssetRefusal, code: number) => {
      if (code === 409 || typeof body.detail === "string") {
        setAlert(String(body.detail ?? ""));
        setErrors(null);
      } else {
        setErrors(body);
        setAlert(fm(afm.fixErrors));
      }
    },
    [fm],
  );

  const save = async (then: "save" | "register", event?: FormEvent) => {
    event?.preventDefault();
    setBusy(true);
    setStatus("");
    setAlert("");
    setErrors(null);
    let result;
    if (asset) {
      result = await assetsApi.update(org, asset.id, input);
      if (result.status === 200 && then === "register" && result.body.can_register)
        result = await assetsApi.register(org, asset.id);
    } else if (documentId) {
      result = await assetsApi.fromDocument(org, { ...input, document: documentId });
      if (result.status === 201 && then === "register")
        result = await assetsApi.register(org, result.body.id);
    } else {
      result = await assetsApi.create(org, { ...input, register: then === "register" });
    }
    setBusy(false);
    if ((result.status === 200 || result.status === 201) && result.body?.id) {
      setAsset(result.body);
      setValues(valuesOf(result.body));
      setCca(result.body.cca_class);
      setStatus(
        fm(result.body.status === "registered" && then === "register" ? afm.registered : afm.saved),
      );
      if (!id) navigate(assetUrl(org, result.body.id));
      return;
    }
    refuse(result.body ?? {}, result.status);
  };

  const remove = async () => {
    if (!asset) return;
    setBusy(true);
    const result = await assetsApi.remove(org, asset.id);
    setBusy(false);
    if (result.status === 204) navigate(registerUrl(org));
    else refuse(result.body ?? {}, result.status);
  };

  if (loading === "loading") return <Skeleton className="h-96 w-full" />;
  if (loading === "failed")
    return (
      <ErrorState
        title={fm(afm.loadFailed)}
        retryLabel={fm(afm.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
      />
    );

  const editable = !asset || asset.can_edit;
  const err = (name: string) => fieldError(errors, name);
  const described = (name: string) => (err(name) ? `${ids}-${name}-error` : undefined);
  const errorText = (name: string) =>
    err(name) ? (
      <span id={`${ids}-${name}-error`} className="text-xs font-normal text-fg-danger">
        {err(name)}
      </span>
    ) : null;
  const before = Boolean(
    startDate &&
    (values.purchase_date || values.in_service_date) &&
    (values.purchase_date || values.in_service_date) < startDate,
  );
  const lifeYears = Number(values.useful_life_months) / 12;

  return (
    <div className="flex flex-col gap-5" data-asset-form="">
      <div className="flex flex-wrap items-center gap-3">
        <Link href={registerUrl(org)} className="text-sm text-fg-link underline">
          {fm(afm.back)}
        </Link>
        <h1 className="text-2xl font-semibold tracking-tight text-fg">
          {asset ? fm(afm.title, { number: asset.number, name: asset.name }) : fm(afm.newTitle)}
        </h1>
        {asset ? (
          <>
            <span className="text-sm text-fg-muted">
              {fm(assetLabels.status, { status: asset.status })}
            </span>
            <RecordHistory org={org} type="assets.FixedAsset" id={asset.id} label={asset.name} />
            {asset.can_dispose ? (
              <Button type="button" variant="secondary" onClick={() => setDisposing(true)}>
                {fm(dm.dispose)}
              </Button>
            ) : null}
          </>
        ) : null}
      </div>
      {documentId && !asset ? (
        <p className="rounded-md bg-surface-info-subtle p-3 text-sm text-fg" role="note">
          {fm(afm.document, { name: documentName || documentId })}
        </p>
      ) : null}
      {asset?.status === "registered" && asset.registered_at ? (
        <p className="text-sm text-fg-muted" role="note">
          {fm(afm.registeredNote, {
            date: formatDate(asset.registered_at.slice(0, 10), { locale }),
          })}
        </p>
      ) : null}
      {asset && !asset.can_edit ? (
        <p className="rounded-md bg-surface-info-subtle p-3 text-sm text-fg" role="note">
          {fm(afm.readOnly)}
        </p>
      ) : null}
      <form
        onSubmit={(event) => void save("save", event)}
        className="grid gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]"
        aria-label={fm(afm.form)}
        noValidate
      >
        <div className="flex min-w-0 flex-col gap-5">
          <fieldset disabled={!editable} className="grid gap-4 sm:grid-cols-2">
            <label className={field}>
              {fm(afm.name)}
              <Input
                value={values.name}
                onChange={(e) => set("name", e.target.value)}
                aria-invalid={err("name") ? true : undefined}
                aria-describedby={described("name")}
              />
              {errorText("name")}
            </label>
            <label className={field}>
              {fm(afm.number)}
              <Input
                value={values.number}
                onChange={(e) => set("number", e.target.value)}
                aria-invalid={err("number") ? true : undefined}
                aria-describedby={described("number")}
              />
              <span className="text-xs font-normal text-fg-muted">{fm(afm.numberHint)}</span>
              {errorText("number")}
            </label>
            <label className={field}>
              {fm(afm.type)}
              <select
                className={select}
                value={values.asset_type}
                onChange={(e) => chooseType(e.target.value)}
                aria-invalid={err("asset_type") ? true : undefined}
                aria-describedby={described("asset_type")}
              >
                <option value="">{fm(afm.chooseType)}</option>
                {types.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
              {kind ? (
                <span className="text-xs font-normal text-fg-muted" data-type-accounts="">
                  {fm(afm.accounts, {
                    cost: kind.cost_account?.code ?? "",
                    accumulated: kind.accum_dep_account?.code ?? "",
                    expense: kind.dep_expense_account?.code ?? "",
                  })}
                </span>
              ) : null}
              {errorText("asset_type")}
            </label>
            <label className={field}>
              {fm(afm.serial)}
              <Input
                value={values.serial_number}
                onChange={(e) => set("serial_number", e.target.value)}
              />
            </label>
            <label className={field}>
              {fm(afm.location)}
              <Input value={values.location} onChange={(e) => set("location", e.target.value)} />
            </label>
            <label className={field}>
              {fm(afm.cost)}
              <Input
                inputMode="decimal"
                value={values.cost}
                onChange={(e) => set("cost", e.target.value)}
                aria-invalid={err("cost") ? true : undefined}
                aria-describedby={described("cost")}
              />
              <span className="text-xs font-normal text-fg-muted">{fm(afm.costHint)}</span>
              {errorText("cost")}
            </label>
            <label className={field}>
              {fm(afm.purchaseDate)}
              <Input
                type="date"
                value={values.purchase_date}
                onChange={(e) => set("purchase_date", e.target.value)}
              />
            </label>
            <label className={field}>
              {fm(afm.inServiceDate)}
              <Input
                type="date"
                value={values.in_service_date}
                onChange={(e) => set("in_service_date", e.target.value)}
                aria-invalid={err("in_service_date") ? true : undefined}
                aria-describedby={described("in_service_date")}
              />
              {errorText("in_service_date")}
            </label>
          </fieldset>

          <div className="grid gap-5 md:grid-cols-2">
            <fieldset
              disabled={!editable}
              className="flex flex-col gap-3 rounded-md border border-border p-3"
              data-book-column=""
            >
              <legend className="px-1 font-semibold text-fg">{fm(afm.bookTitle)}</legend>
              <label className={field}>
                {fm(afm.method)}
                <select
                  className={select}
                  value={values.book_method}
                  onChange={(e) => set("book_method", e.target.value as BookMethod)}
                >
                  {(["sl", "db"] as const).map((method) => (
                    <option key={method} value={method}>
                      {fm(assetLabels.method, { method })}
                    </option>
                  ))}
                </select>
              </label>
              {values.book_method === "sl" ? (
                <label className={field}>
                  {fm(afm.life)}
                  <Input
                    inputMode="numeric"
                    value={values.useful_life_months}
                    onChange={(e) => set("useful_life_months", e.target.value)}
                    aria-invalid={err("useful_life_months") ? true : undefined}
                    aria-describedby={described("useful_life_months")}
                  />
                  {lifeYears > 0 ? (
                    <span className="text-xs font-normal text-fg-muted">
                      {fm(afm.lifeHint, { years: Math.round(lifeYears * 10) / 10 })}
                    </span>
                  ) : null}
                  {errorText("useful_life_months")}
                </label>
              ) : (
                <label className={field}>
                  {fm(afm.rate)}
                  <Input
                    inputMode="decimal"
                    value={values.book_rate}
                    onChange={(e) => set("book_rate", e.target.value)}
                    aria-invalid={err("book_rate") ? true : undefined}
                    aria-describedby={described("book_rate")}
                    data-book-rate=""
                  />
                  {errorText("book_rate")}
                </label>
              )}
              <label className={field}>
                {fm(afm.residual)}
                <Input
                  inputMode="decimal"
                  value={values.residual_value}
                  onChange={(e) => set("residual_value", e.target.value)}
                  aria-invalid={err("residual_value") ? true : undefined}
                  aria-describedby={described("residual_value")}
                />
                {errorText("residual_value")}
              </label>
              <label className={field}>
                {fm(afm.convention)}
                <select
                  className={select}
                  value={values.convention}
                  onChange={(e) => set("convention", e.target.value as Convention)}
                >
                  {(["full_month", "half_month"] as const).map((convention) => (
                    <option key={convention} value={convention}>
                      {fm(assetLabels.convention, { convention })}
                    </option>
                  ))}
                </select>
              </label>
              {before || Number(values.opening_accum_dep) > 0 ? (
                <label className={field}>
                  {fm(afm.openingAccum)}
                  <Input
                    inputMode="decimal"
                    value={values.opening_accum_dep}
                    onChange={(e) => set("opening_accum_dep", e.target.value)}
                    aria-invalid={err("opening_accum_dep") ? true : undefined}
                    aria-describedby={described("opening_accum_dep")}
                  />
                  {startDate ? (
                    <span className="text-xs font-normal text-fg-muted">
                      {fm(afm.openingHint, { date: formatDate(startDate, { locale }) })}
                    </span>
                  ) : null}
                  {errorText("opening_accum_dep")}
                </label>
              ) : null}
            </fieldset>

            <fieldset
              disabled={!editable}
              className="flex flex-col gap-3 rounded-md border border-border p-3"
              data-tax-column=""
            >
              <legend className="px-1 font-semibold text-fg">{fm(afm.taxTitle)}</legend>
              <CCAClassPicker
                org={org}
                label={fm(afm.ccaClass)}
                value={values.cca_class_no}
                on={values.in_service_date || values.purchase_date || undefined}
                onChange={(chosen) => {
                  setCca(chosen);
                  setValues((current) => ({
                    ...current,
                    cca_class_no: chosen?.class_no ?? "",
                    half_year_rule: chosen ? chosen.half_year_rule : current.half_year_rule,
                    aii_flag: chosen?.aii_eligible ? current.aii_flag : false,
                    immediate_expensing: chosen?.immediate_expensing_eligible
                      ? current.immediate_expensing
                      : false,
                  }));
                }}
                error={err("cca_class") ?? err("cca_class_no")}
              />
              <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
                <input
                  type="checkbox"
                  checked={values.half_year_rule}
                  onChange={(e) => set("half_year_rule", e.target.checked)}
                />
                {fm(afm.halfYear)}
              </label>
              <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
                <input
                  type="checkbox"
                  checked={values.aii_flag}
                  disabled={cca !== null && !cca.aii_eligible}
                  onChange={(e) => set("aii_flag", e.target.checked)}
                />
                {fm(afm.aii)}
                {cca !== null && !cca.aii_eligible ? (
                  <span className="text-xs text-fg-muted">{fm(afm.notEligible)}</span>
                ) : null}
              </label>
              <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
                <input
                  type="checkbox"
                  checked={values.immediate_expensing}
                  disabled={cca !== null && !cca.immediate_expensing_eligible}
                  onChange={(e) => set("immediate_expensing", e.target.checked)}
                />
                {fm(afm.immediate)}
                {cca !== null && !cca.immediate_expensing_eligible ? (
                  <span className="text-xs text-fg-muted">{fm(afm.notEligible)}</span>
                ) : null}
              </label>
              {errorText("aii_flag")}
              {errorText("immediate_expensing")}
            </fieldset>
          </div>

          {alert ? (
            <p
              role="alert"
              className="rounded-md border border-border-danger p-3 text-sm font-semibold text-fg-danger"
            >
              {alert}
            </p>
          ) : null}
          <p role="status" className="text-sm text-fg">
            {status}
          </p>
          {editable ? (
            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" disabled={busy}>
                {busy
                  ? fm(afm.saving)
                  : asset && asset.status !== "draft"
                    ? fm(afm.save)
                    : fm(afm.saveDraft)}
              </Button>
              {!asset || asset.can_register ? (
                <Button
                  type="button"
                  variant="primary"
                  disabled={busy}
                  onClick={() => void save("register")}
                >
                  {asset ? fm(afm.register) : fm(afm.saveRegister)}
                </Button>
              ) : null}
              {asset?.can_delete ? (
                <Button
                  type="button"
                  variant="secondary"
                  disabled={busy}
                  onClick={() => void remove()}
                >
                  {fm(afm.delete)}
                </Button>
              ) : null}
              <span className="text-xs text-fg-muted">{fm(afm.registerHint)}</span>
            </div>
          ) : null}
        </div>
        <SchedulePreview state={preview} />
      </form>
      {asset && asset.status !== "draft" ? (
        <DisposalList
          org={org}
          asset={asset.id}
          refreshKey={disposals}
          onChanged={() => setAttempt((n) => n + 1)}
        />
      ) : null}
      {asset && disposing ? (
        <DisposalDrawer
          org={org}
          asset={{ id: asset.id, number: asset.number, name: asset.name }}
          open={disposing}
          onOpenChange={setDisposing}
          onPosted={(posted) => {
            setStatus(fm(dm.posted, { journal: posted.journal?.number ?? "" }));
            setDisposals((n) => n + 1);
            setAttempt((n) => n + 1);
          }}
        />
      ) : null}
    </div>
  );
}
