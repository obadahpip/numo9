// Y-02-T16: invoice create (route /invoices/new) — the form, then "Save draft" through the send
// queue's "invoice-draft" job (one Idempotency-Key per draft: a dropped connection never loses or
// duplicates it).
//
// Y-02-T18: invoice edit (route /invoices/[id]/edit) — the form pre-filled from the CURRENT
// revision. A draft is saved in place (PATCH with its version). A posted invoice is revised
// (ADR-0006): a reason is required, "Review revision" asks the server what saving would post
// (revisions/preview: "Saving creates revision 101-1…", the total, AR change, payments that move
// to customer credit) in a ConfirmSheet; saving is online-only. A date in a filed GST/HST period
// shows the period from the API and offers the late adjustment; 409 (someone saved first)
// reloads the latest revision with the §3.5 message.
import { useQueryClient } from "@tanstack/react-query";
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ApiError, ConflictError } from "@/api";
import { useWriteGuard } from "@/entitlements";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useApi } from "@/shell/api";
import {
  Button,
  Card,
  ConfirmSheet,
  SkeletonList,
  Switch,
  Text,
  TextField,
  useSnackbar,
  useTheme,
  type ConfirmSummaryRow,
} from "@/ui";

import { invoiceKeys, useInvoice, type InvoiceDetail } from "./api";
import {
  invoiceBody,
  lineBodies,
  previewRevision,
  saveRevision,
  updateDraft,
  useDefaultRevenueAccount,
  useTaxPreview,
  type DraftLine,
  type InvoiceDraftForm,
  type RevisionBody,
  type RevisionPreview,
} from "./editorApi";
import { InvoiceForm } from "./InvoiceForm";
import { saveInvoiceDraft, setInvoiceDraftClient } from "./invoiceDraft";
import { invoiceRoutes } from "./navigation";

const POSTED = new Set(["approved", "sent", "partially_paid", "paid"]);

function todayIn(timeZone: string): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone }).format(new Date());
}

function trimQuantity(value: string): string {
  return value.includes(".") ? value.replace(/\.?0+$/, "") : value;
}

/** The form at the invoice's current revision (the detail's own figures). */
export function formFromInvoice(invoice: InvoiceDetail): InvoiceDraftForm {
  return {
    customer: { id: invoice.customer.id, name: invoice.customer.name, email: "", province: "" },
    date: invoice.date,
    dueDate: invoice.due_date,
    terms: null,
    reference: invoice.reference,
    lines: invoice.lines.map((line): DraftLine => ({
      key: line.id,
      item: line.item,
      description: line.description,
      quantity: trimQuantity(line.quantity),
      unitPrice: trimQuantity(line.unit_price),
      discountType:
        line.discount_type === "percent" || line.discount_type === "amount"
          ? line.discount_type
          : "none",
      discountValue: trimQuantity(line.discount_value),
      account: line.account?.id ?? null,
      taxCode: line.tax_code?.id ?? null,
      taxOverridden: line.tax_overridden ?? false,
    })),
  };
}

function useFormErrors() {
  const t = useT("mobileInvoices.editor");
  return (form: InvoiceDraftForm): Record<string, string> => {
    const found: Record<string, string> = {};
    if (!form.customer) found.customer = t("customerRequired");
    if (form.lines.length === 0) found.lines = t("linesRequired");
    return found;
  };
}

function ActionBar({ children }: { children: ReactNode }) {
  const theme = useTheme();
  const insets = useSafeAreaInsets();
  return (
    <View
      testID="invoice-editor-actions"
      style={{
        gap: theme.space["2"],
        paddingHorizontal: theme.space["4"],
        paddingTop: theme.space["3"],
        paddingBottom: theme.space["3"] + insets.bottom,
        borderTopWidth: 1,
        borderTopColor: theme.colors.border.default,
        backgroundColor: theme.colors.surface.default,
      }}
    >
      {children}
    </View>
  );
}

function Banner({ tone, text, testID }: { tone: "danger" | "info"; text: string; testID: string }) {
  const theme = useTheme();
  return (
    <View
      testID={testID}
      accessible
      accessibilityRole="alert"
      accessibilityLiveRegion="polite"
      style={{
        padding: theme.space["3"],
        borderRadius: theme.radius.md,
        backgroundColor:
          tone === "danger" ? theme.colors.surface.dangerSubtle : theme.colors.surface.infoSubtle,
      }}
    >
      <Text>{text}</Text>
    </View>
  );
}

// ---- create (Y-02-T16) -----------------------------------------------------------------------

export function InvoiceCreateScreen() {
  const theme = useTheme();
  const t = useT("mobileInvoices.editor");
  const router = useRouter();
  const api = useApi();
  const snackbar = useSnackbar();
  const client = useQueryClient();
  const f = useFormat();
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const validate = useFormErrors();
  const account = useDefaultRevenueAccount(orgId);
  const [form, setForm] = useState<InvoiceDraftForm>(() => ({
    customer: null,
    date: todayIn(f.timeZone),
    dueDate: null,
    terms: null,
    reference: "",
    lines: [],
  }));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => setInvoiceDraftClient(() => api), [api]);
  const preview = useTaxPreview(orgId, {
    date: form.date,
    customer: form.customer?.id ?? null,
    lines: form.lines,
  });

  const save = () => {
    const found = validate(form);
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length || !orgId) return;
    if (preview.pending || !preview.data) {
      setFormError(t("waitForTotals"));
      return;
    }
    setSaving(true);
    const body = invoiceBody(form, preview.data.codes);
    void saveInvoiceDraft(orgId, body, t("queueDescription", { customer: form.customer?.name }))
      .then((outcome) => {
        if (outcome.kind === "refused") {
          setFormError(outcome.error.message ?? t("saveFailed"));
          return;
        }
        void client.invalidateQueries({ queryKey: invoiceKeys.all(orgId) });
        const leave = () =>
          router.canGoBack() ? router.back() : router.replace(invoiceRoutes.list());
        if (outcome.kind === "saved") {
          snackbar.show({ message: t("draftSaved") });
          if (outcome.id) router.replace(invoiceRoutes.detail(outcome.id));
          else leave();
        } else {
          snackbar.show({ message: t("draftQueued") });
          leave();
        }
      })
      .finally(() => setSaving(false));
  };

  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}>
      <Stack.Screen options={{ title: t("newTitle") }} />
      <ScrollView
        testID="invoice-create"
        contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
        keyboardShouldPersistTaps="handled"
      >
        <InvoiceForm
          orgId={orgId}
          form={form}
          setForm={setForm}
          currency="CAD"
          defaultAccount={account.data ?? null}
          preview={preview.data}
          previewPending={preview.pending}
          previewError={preview.error}
          errors={errors}
          timeZone={f.timeZone}
        />
        {formError ? <Banner tone="danger" testID="invoice-form-error" text={formError} /> : null}
      </ScrollView>
      <ActionBar>
        <Button
          testID="invoice-save-draft"
          label={t("saveDraft")}
          loading={saving}
          onPress={save}
        />
      </ActionBar>
    </View>
  );
}

// ---- edit / revise (Y-02-T18) ----------------------------------------------------------------

interface FiledPeriod {
  start: string;
  end: string;
}

function filedPeriodOf(error: unknown): FiledPeriod | null {
  if (!(error instanceof ApiError) || error.code !== "sales.invoice.filed_period") return null;
  const params = (error.body as { params?: { period?: FiledPeriod } } | null)?.params;
  return params?.period ?? { start: "", end: "" };
}

export function InvoiceEditScreen() {
  const theme = useTheme();
  const t = useT("mobileInvoices.editor");
  const tr = useT("mobileInvoices.revise");
  const router = useRouter();
  const api = useApi();
  const client = useQueryClient();
  const snackbar = useSnackbar();
  const f = useFormat();
  // Y-02-T45: online + not read-only + sales invoices in the package.
  const online = useWriteGuard("accounting.sales_invoices.write");
  const params = useLocalSearchParams<{ id?: string }>();
  const id = typeof params.id === "string" ? params.id : null;
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const invoice = useInvoice(orgId, id, { alwaysRefetch: true });
  const account = useDefaultRevenueAccount(orgId);
  const validate = useFormErrors();

  const [loaded, setLoaded] = useState<InvoiceDetail | null>(null);
  const [form, setForm] = useState<InvoiceDraftForm | null>(null);
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const [filed, setFiled] = useState<FiledPeriod | null>(null);
  const [lateAdjustment, setLateAdjustment] = useState(false);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<RevisionPreview | null>(null);

  // Fill the form once from the fresh answer (again after a 409 reload).
  const data = invoice.data;
  if (data && invoice.isFetchedAfterMount && loaded === null) {
    setLoaded(data);
    setForm(formFromInvoice(data));
  }

  const preview = useTaxPreview(orgId, {
    date: form?.date ?? "",
    customer: form?.customer?.id ?? null,
    lines: form?.lines ?? [],
  });
  const revising = !!loaded && POSTED.has(loaded.status);
  const number = loaded ? loaded.number_display || loaded.number : "";
  const nextNumber = loaded ? `${loaded.number}-${(loaded.revision ?? 0) + 1}` : "";

  const reload = async () => {
    const fresh = await invoice.refetch();
    if (fresh.data) {
      setLoaded(fresh.data);
      setForm(formFromInvoice(fresh.data));
    }
    setConfirm(null);
    setConflict(true);
  };

  const fail = (error: unknown) => {
    if (error instanceof ConflictError) {
      void reload();
      return;
    }
    const period = filedPeriodOf(error);
    if (period) {
      setFiled(period);
      setConfirm(null);
      return;
    }
    setFormError(error instanceof ApiError ? error.message : t("saveFailed"));
  };

  const revisionBody = (current: InvoiceDraftForm): RevisionBody => ({
    reason: reason.trim(),
    late_adjustment: lateAdjustment,
    customer: current.customer?.id,
    date: current.date,
    due_date: current.dueDate,
    reference: current.reference,
    ...(current.terms ? { terms: current.terms } : {}),
    lines: lineBodies(current.lines, preview.data?.codes ?? {}),
  });

  const check = (current: InvoiceDraftForm): boolean => {
    const found = validate(current);
    if (revising && !reason.trim()) found.reason = tr("reasonRequired");
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length) return false;
    if (preview.pending || !preview.data) {
      setFormError(t("waitForTotals"));
      return false;
    }
    return true;
  };

  const review = online.guard(() => {
    if (!form || !loaded || !orgId || !id || !check(form)) return;
    setConflict(false);
    setBusy(true);
    void previewRevision(api, orgId, id, loaded.version, revisionBody(form))
      .then((answer) => {
        setFiled(answer.late_adjustment ? filed : null);
        setConfirm(answer);
      })
      .catch(fail)
      .finally(() => setBusy(false));
  });

  const submitRevision = online.guard(() => {
    if (!form || !loaded || !orgId || !id) return;
    setBusy(true);
    void saveRevision(api, orgId, id, loaded.version, revisionBody(form))
      .then((answer) => {
        setConfirm(null);
        void client.invalidateQueries({ queryKey: invoiceKeys.all(orgId) });
        snackbar.show({ message: tr("saved", { number: answer.revision.number_display }) });
        router.replace(invoiceRoutes.detail(id));
      })
      .catch(fail)
      .finally(() => setBusy(false));
  });

  const saveDraft = online.guard(() => {
    if (!form || !loaded || !orgId || !id || !check(form)) return;
    setConflict(false);
    setBusy(true);
    void updateDraft(api, orgId, id, invoiceBody(form, preview.data?.codes ?? {}, loaded.version))
      .then(() => {
        void client.invalidateQueries({ queryKey: invoiceKeys.all(orgId) });
        snackbar.show({ message: t("draftSaved") });
        router.replace(invoiceRoutes.detail(id));
      })
      .catch(fail)
      .finally(() => setBusy(false));
  });

  let content: ReactNode;
  if (!form || !loaded) {
    content =
      invoice.isError && !invoice.data ? (
        <View style={{ flex: 1, padding: theme.space["4"] }}>
          <QueryErrorView
            testID="invoice-edit-error"
            error={invoice.error}
            org={orgId}
            onRetry={() => void invoice.refetch()}
            retrying={invoice.isFetching}
          />
        </View>
      ) : (
        <View testID="invoice-edit-loading" style={{ padding: theme.space["4"] }}>
          <SkeletonList rows={6} />
        </View>
      );
  } else {
    content = (
      <>
        <ScrollView
          testID="invoice-edit"
          contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
          keyboardShouldPersistTaps="handled"
        >
          {conflict ? <Banner tone="info" testID="invoice-conflict" text={tr("conflict")} /> : null}
          {revising ? (
            <Card testID="invoice-revise-intro">
              <Text>{tr("intro", { number, next: nextNumber })}</Text>
            </Card>
          ) : null}
          <InvoiceForm
            orgId={orgId}
            form={form}
            setForm={(update) =>
              setForm((current) =>
                current ? (typeof update === "function" ? update(current) : update) : current,
              )
            }
            currency={loaded.currency}
            defaultAccount={account.data ?? null}
            preview={preview.data}
            previewPending={preview.pending}
            previewError={preview.error}
            errors={errors}
            timeZone={f.timeZone}
          />
          {revising ? (
            <Card testID="invoice-revise-reason">
              <View style={{ gap: theme.space["3"] }}>
                <TextField
                  testID="invoice-reason"
                  label={tr("reason")}
                  hint={tr("reasonHint")}
                  value={reason}
                  onChangeText={setReason}
                  error={errors.reason ?? null}
                />
                {filed ? (
                  <View style={{ gap: theme.space["2"] }}>
                    <Banner
                      tone="info"
                      testID="invoice-filed-period"
                      text={
                        filed.start && filed.end
                          ? tr("filedPeriod", {
                              start: f.date(filed.start),
                              end: f.date(filed.end),
                            })
                          : tr("filedPeriodUnknown")
                      }
                    />
                    <Switch
                      testID="invoice-late-adjustment"
                      label={tr("lateAdjustment")}
                      value={lateAdjustment}
                      onValueChange={setLateAdjustment}
                    />
                  </View>
                ) : null}
              </View>
            </Card>
          ) : null}
          {formError ? <Banner tone="danger" testID="invoice-form-error" text={formError} /> : null}
        </ScrollView>
        <ActionBar>
          {revising ? (
            <Button
              testID="invoice-review-revision"
              label={tr("review", { number: nextNumber })}
              loading={busy && !confirm}
              disabledReason={online.disabledReason}
              onPress={review}
            />
          ) : (
            <Button
              testID="invoice-save-draft"
              label={t("saveDraft")}
              loading={busy}
              disabledReason={online.disabledReason}
              onPress={saveDraft}
            />
          )}
        </ActionBar>
        <RevisionConfirmSheet
          invoice={loaded}
          preview={confirm}
          filed={filed && lateAdjustment ? filed : null}
          loading={busy}
          disabledReason={online.disabledReason}
          onCancel={() => setConfirm(null)}
          onConfirm={submitRevision}
        />
      </>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}>
      <Stack.Screen
        options={{
          title: loaded
            ? revising
              ? tr("title", { number })
              : t("editTitle", { number: number || t("draft") })
            : "",
        }}
      />
      {content}
    </View>
  );
}

function RevisionConfirmSheet({
  invoice,
  preview,
  filed,
  loading,
  disabledReason,
  onCancel,
  onConfirm,
}: {
  invoice: InvoiceDetail;
  preview: RevisionPreview | null;
  filed: FiledPeriod | null;
  loading: boolean;
  disabledReason: string | undefined;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const tr = useT("mobileInvoices.revise");
  const f = useFormat();
  const currency = invoice.currency;
  const rows = useMemo<ConfirmSummaryRow[]>(() => {
    if (!preview) return [];
    const out: ConfirmSummaryRow[] = [
      { label: tr("totalBefore"), amount: preview.totals.total.before, currency },
      { label: tr("totalAfter"), amount: preview.totals.total.after, currency, strong: true },
      {
        label: tr("arChange", { customer: preview.ar.customer.name }),
        amount: preview.ar.delta,
        currency,
      },
    ];
    for (const tax of preview.tax) {
      out.push({ label: tr("taxChange", { name: tax.name }), amount: tax.delta, currency });
    }
    if (/[1-9]/.test(preview.credit_released)) {
      out.push({ label: tr("creditReleased"), amount: preview.credit_released, currency });
    }
    return out;
  }, [preview, tr, currency]);
  if (!preview) return null;
  const paid = invoice.payments.length > 0 || /[1-9]/.test(invoice.amount_paid);
  const messages = [
    tr("confirmMessage", { number: preview.number_display }),
    tr("reposted"),
    paid
      ? /[1-9]/.test(preview.credit_released)
        ? tr("paymentsCredit", { amount: f.money(preview.credit_released, { currency }) })
        : tr("paymentsStay")
      : "",
    filed ? tr("lateAdjustmentNote") : "",
  ].filter(Boolean);
  return (
    <ConfirmSheet
      testID="revision-confirm"
      visible
      title={tr("confirmTitle", { number: preview.number_display })}
      rows={rows}
      message={messages.join(" ")}
      confirmLabel={tr("confirm", { number: preview.number_display })}
      loading={loading}
      confirmDisabledReason={disabledReason}
      onCancel={onCancel}
      onConfirm={onConfirm}
    />
  );
}
