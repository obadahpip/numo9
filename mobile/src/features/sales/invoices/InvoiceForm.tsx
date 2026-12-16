// Y-02-T16 / T18: the invoice form shared by create, draft edit and revise — customer (picker
// with create-new), invoice date (Today / Yesterday / pick), due date chips from the payment
// terms, reference, the lines (tap a line → line editor sheet; "Add line") and the tax preview:
// the server's totals and tax per component for the lines as they are (G-02: an Ontario customer
// shows HST 13 %). Nothing is computed here but the due date a chip shows (the server's rule).
import { useEffect, useMemo, useState, type Dispatch, type SetStateAction } from "react";
import { Pressable, View } from "react-native";

import { ApiError } from "@/api";
import { useFormat } from "@/format";
import { useLocale, useT } from "@/i18n";
import {
  AmountText,
  Button,
  Card,
  DateChips,
  Icon,
  ListRow,
  Text,
  TextField,
  useTheme,
} from "@/ui";

import { CustomerPickerSheet } from "./CustomerPickerSheet";
import {
  dueDateFor,
  emptyLine,
  usePaymentTerms,
  type DraftLine,
  type InvoiceDraftForm,
  type TaxPreview,
} from "./editorApi";
import { LineEditorSheet } from "./LineEditorSheet";

export interface InvoiceFormProps {
  orgId: string | null;
  form: InvoiceDraftForm;
  setForm: Dispatch<SetStateAction<InvoiceDraftForm>>;
  currency: string;
  /** The account a new free line starts on (the first revenue account). */
  defaultAccount: string | null;
  preview: TaxPreview | undefined;
  previewPending: boolean;
  previewError: unknown;
  errors: Record<string, string>;
  timeZone: string;
}

export function InvoiceForm({
  orgId,
  form,
  setForm,
  currency,
  defaultAccount,
  preview,
  previewPending,
  previewError,
  errors,
  timeZone,
}: InvoiceFormProps) {
  const theme = useTheme();
  const t = useT("mobileInvoices.editor");
  const tProvince = useT("mobileInvoices.province");
  const [picking, setPicking] = useState(false);
  const [editing, setEditing] = useState<{ line: DraftLine; isNew: boolean } | null>(null);

  const saveLine = (line: DraftLine) => {
    setForm((current) => {
      const exists = current.lines.some((l) => l.key === line.key);
      return {
        ...current,
        lines: exists
          ? current.lines.map((l) => (l.key === line.key ? line : l))
          : [...current.lines, line],
      };
    });
    setEditing(null);
  };
  const removeLine = (key: string) => {
    setForm((current) => ({ ...current, lines: current.lines.filter((l) => l.key !== key) }));
    setEditing(null);
  };

  return (
    <View style={{ gap: theme.space["4"] }}>
      <Card testID="invoice-form-header">
        <View style={{ gap: theme.space["3"] }}>
          <View style={{ gap: theme.space["1"] }}>
            <Text variant="label">{t("customer")}</Text>
            <ListRow
              testID="invoice-customer"
              title={form.customer?.name ?? t("chooseCustomer")}
              subtitle={
                form.customer
                  ? [
                      form.customer.email,
                      form.customer.province
                        ? tProvince("name", { code: form.customer.province })
                        : "",
                    ]
                      .filter(Boolean)
                      .join(" · ")
                  : t("customerHint")
              }
              leadingIcon="search"
              accessibilityHint={t("customerHint")}
              onPress={() => setPicking(true)}
            />
            {errors.customer ? (
              <Text tone="danger" variant="caption" testID="invoice-customer-error">
                {errors.customer}
              </Text>
            ) : null}
          </View>
          <DateChips
            testID="invoice-date"
            label={t("date")}
            value={form.date}
            timeZone={timeZone}
            onChange={(date) => setForm((current) => ({ ...current, date }))}
          />
          <DueDateChips form={form} setForm={setForm} orgId={orgId} />
          <TextField
            testID="invoice-reference"
            label={t("reference")}
            value={form.reference}
            onChangeText={(reference) => setForm((current) => ({ ...current, reference }))}
            optional
          />
        </View>
      </Card>

      <Card testID="invoice-form-lines" padded={false}>
        <Text
          variant="subheading"
          accessibilityRole="header"
          style={{ paddingHorizontal: theme.space["4"], paddingTop: theme.space["4"] }}
        >
          {t("lines")}
        </Text>
        {form.lines.length === 0 ? (
          <Text tone="muted" style={{ padding: theme.space["4"] }} testID="invoice-no-lines">
            {t("noLines")}
          </Text>
        ) : (
          form.lines.map((line, index) => (
            <ListRow
              key={line.key}
              testID={`invoice-form-line-${index}`}
              title={line.description || line.item?.name || t("lineUntitled")}
              subtitle={[
                t("lineDetail", { quantity: line.quantity, price: line.unitPrice || "0" }),
                preview?.labels[line.key] ? t("lineTax", { code: preview.labels[line.key] }) : "",
              ]
                .filter(Boolean)
                .join(" · ")}
              value={
                preview?.lines[index] ? (
                  <AmountText value={preview.lines[index].net} currency={currency} />
                ) : undefined
              }
              accessibilityHint={t("lineHint")}
              onPress={() => setEditing({ line, isNew: false })}
            />
          ))
        )}
        <View style={{ padding: theme.space["4"] }}>
          <Button
            testID="invoice-add-line"
            variant="secondary"
            icon="plus"
            label={t("addLine")}
            onPress={() => setEditing({ line: emptyLine(defaultAccount), isNew: true })}
          />
          {errors.lines ? (
            <Text tone="danger" variant="caption" testID="invoice-lines-error">
              {errors.lines}
            </Text>
          ) : null}
        </View>
      </Card>

      <PreviewCard
        currency={currency}
        preview={form.lines.length ? preview : undefined}
        pending={previewPending}
        error={previewError}
      />

      <CustomerPickerSheet
        visible={picking}
        orgId={orgId}
        onClose={() => setPicking(false)}
        onPick={(customer) => {
          setPicking(false);
          setForm((current) => ({ ...current, customer }));
        }}
      />
      <LineEditorSheet
        visible={!!editing}
        orgId={orgId}
        line={editing?.line ?? null}
        isNew={editing?.isNew ?? true}
        customerId={form.customer?.id ?? null}
        date={form.date}
        currency={currency}
        onClose={() => setEditing(null)}
        onSave={saveLine}
        onRemove={() => editing && removeLine(editing.line.key)}
      />
    </View>
  );
}

function DueDateChips({
  form,
  setForm,
  orgId,
}: {
  form: InvoiceDraftForm;
  setForm: Dispatch<SetStateAction<InvoiceDraftForm>>;
  orgId: string | null;
}) {
  const theme = useTheme();
  const t = useT("mobileInvoices.editor");
  const locale = useLocale();
  const terms = usePaymentTerms(orgId);
  const chips = useMemo(
    () =>
      (terms.data ?? []).map((term) => ({
        id: term.id,
        label: term.name_i18n[locale.toLowerCase()] || term.name,
        due: dueDateFor(form.date, term.terms_type, term.days),
      })),
    [terms.data, locale, form.date],
  );
  const choose = (id: string | null, due: string | null) =>
    setForm((current) => ({ ...current, terms: id, dueDate: due }));
  // A changed invoice date moves the chosen term's due date with it.
  const chosen = chips.find((chip) => chip.id === form.terms);
  const moved = chosen && chosen.due !== form.dueDate ? chosen.due : undefined;
  useEffect(() => {
    if (moved !== undefined) setForm((current) => ({ ...current, dueDate: moved }));
  }, [moved, setForm]);

  return (
    <View style={{ gap: theme.space["1"] }}>
      <Text variant="label">{t("dueDate")}</Text>
      <View
        testID="invoice-due-chips"
        accessibilityRole="radiogroup"
        accessibilityLabel={t("dueDate")}
        style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}
      >
        <Chip
          testID="due-chip-default"
          label={t("dueDefault")}
          selected={form.terms === null && form.dueDate === null}
          onPress={() => choose(null, null)}
        />
        {chips.map((chip) => (
          <Chip
            key={chip.id}
            testID={`due-chip-${chip.id}`}
            label={chip.label}
            selected={form.terms === chip.id}
            onPress={() => choose(chip.id, chip.due)}
          />
        ))}
      </View>
      <DueText form={form} />
    </View>
  );
}

function DueText({ form }: { form: InvoiceDraftForm }) {
  const t = useT("mobileInvoices.editor");
  const formatDate = useDateText();
  return (
    <Text variant="caption" tone="muted" testID="invoice-due-date">
      {form.dueDate ? t("dueOn", { date: formatDate(form.dueDate) }) : t("dueDefaultHint")}
    </Text>
  );
}

function useDateText() {
  const f = useFormat();
  return (iso: string) => f.date(iso);
}

function Chip({
  label,
  selected,
  onPress,
  testID,
}: {
  label: string;
  selected: boolean;
  onPress: () => void;
  testID?: string;
}) {
  const theme = useTheme();
  return (
    <Pressable
      testID={testID}
      accessibilityRole="radio"
      accessibilityLabel={label}
      accessibilityState={{ selected, checked: selected }}
      onPress={onPress}
      style={{
        minHeight: 44,
        justifyContent: "center",
        paddingHorizontal: theme.space["3"],
        borderRadius: theme.radius.full,
        borderWidth: 1,
        borderColor: selected ? theme.colors.border.strong : theme.colors.border.default,
        backgroundColor: selected
          ? theme.colors.surface.accentSubtle
          : theme.colors.surface.default,
        flexDirection: "row",
        alignItems: "center",
        gap: theme.space["1"],
      }}
    >
      {selected ? <Icon name="check" /> : null}
      <Text variant="label" maxFontSizeMultiplier={2}>
        {label}
      </Text>
    </Pressable>
  );
}

function PreviewCard({
  currency,
  preview,
  pending,
  error,
}: {
  currency: string;
  preview: TaxPreview | undefined;
  pending: boolean;
  error: unknown;
}) {
  const theme = useTheme();
  const t = useT("mobileInvoices.editor");
  if (!preview && !pending && !error) return null;
  return (
    <Card testID="invoice-preview">
      <View
        style={{ gap: theme.space["2"] }}
        accessibilityLiveRegion="polite"
        accessibilityState={{ busy: pending }}
      >
        <Text variant="subheading" accessibilityRole="header">
          {t("previewTitle")}
        </Text>
        {pending ? (
          <Text variant="caption" tone="muted" testID="invoice-preview-pending">
            {t("previewUpdating")}
          </Text>
        ) : null}
        {error && !pending ? (
          <Text tone="danger" testID="invoice-preview-error">
            {error instanceof ApiError ? error.message : t("previewFailed")}
          </Text>
        ) : null}
        {preview ? (
          <>
            <Row label={t("subtotal")} value={preview.subtotal} currency={currency} />
            {preview.tax_by_component.map((tax) => (
              <Row
                key={tax.key}
                testID={`invoice-preview-tax-${tax.key}`}
                label={tax.name}
                value={tax.amount}
                currency={currency}
              />
            ))}
            <Row
              testID="invoice-preview-total"
              label={t("total")}
              value={preview.total}
              currency={currency}
              strong
            />
          </>
        ) : null}
      </View>
    </Card>
  );
}

function Row({
  label,
  value,
  currency,
  strong = false,
  testID,
}: {
  label: string;
  value: string;
  currency: string;
  strong?: boolean;
  testID?: string;
}) {
  const theme = useTheme();
  return (
    <View
      testID={testID}
      style={{ flexDirection: "row", justifyContent: "space-between", gap: theme.space["2"] }}
    >
      <Text variant={strong ? "bodyStrong" : "body"} style={{ flexShrink: 1 }}>
        {label}
      </Text>
      <AmountText value={value} currency={currency} variant={strong ? "amountLarge" : "amount"} />
    </View>
  );
}
