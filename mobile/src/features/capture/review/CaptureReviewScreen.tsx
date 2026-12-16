// Y-02-T34: route /captures/:id — review a receipt the E-05 reader has read (opened from the push
// "Receipt ready to review", a link, or the capture inbox):
//
// - supplier, date, total and tax with the server's confidence chip (High / Medium / Low — text +
//   icon, never colour alone);
// - gap-32: a LOW field is highlighted and blocks Create until the person edits it or taps "Looks
//   right"; the button says how many are left;
// - duplicate warning (same supplier invoice number / similar bills, from the server) before
//   creating; a "similar" refusal asks "It's a different bill — create it";
// - Create bill / Create expense (draft only, `POST …/confirm`) or Attach to an existing bill
//   (`POST /files/attachments`, then the item is taken out of the inbox with `…/dismiss`);
// - reading → "Reading the receipt…" (refreshes by itself); read failed → the reason, "Read
//   again", and the form to fill in by hand; already handled → what was created.
// Every action needs a connection (online-only, never queued).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ScrollView, View } from "react-native";

import { ApiError, ConflictError, unwrap } from "@/api";
import { QueryErrorView } from "@/errors";
import { useShell } from "@/features/shell/ShellProvider";
import { todayIn, useFormat } from "@/format";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";
import {
  AmountKeypadField,
  Button,
  Card,
  ConfirmSheet,
  DatePicker,
  EmptyState,
  ListRow,
  Picker,
  SearchField,
  SegmentedFilter,
  SkeletonList,
  StatusChip,
  Text,
  useSnackbar,
  useTheme,
  type PickerOption,
  type StatusTone,
} from "@/ui";

import {
  bandOf,
  confirmBody,
  initialValues,
  lowFields,
  missingValues,
  type Band,
  type CaptureItem,
  type CreateKind,
  type CreatedLink,
  type ReviewField,
  type ReviewValues,
  type SupplierChoice,
} from "./model";

type Action = CreateKind | "attach";
const READING_REFRESH_MS = 4000;
const BAND_TONES: Record<Band, StatusTone> = { high: "success", medium: "warning", low: "danger" };

export const captureItemKey = (orgId: string, id: string) => orgKey(orgId, "capture", "item", id);

interface BillRow {
  id: string;
  number: string;
  supplier: { id: string; name: string };
  supplier_invoice_no: string;
  date: string;
  total: string;
  status: string;
  status_label: string;
}

interface ContactRow {
  id: string;
  display_name: string;
}

export function CaptureReviewScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const api = useApi();
  const t = useT("mobileCapture.review");
  const theme = useTheme();

  const item = useQuery({
    queryKey: orgId && id ? captureItemKey(orgId, id) : userKey("capture", "item", "none"),
    queryFn: async () =>
      (await unwrap(
        api.GET("/api/v1/o/{org}/capture/items/{public_id}", {
          params: { path: { org: orgId as string, public_id: id as string } },
        }),
      )) as unknown as CaptureItem,
    enabled: !!orgId && !!id,
    staleTime: STALE_TIMES.detail,
    refetchInterval: (query) => {
      const status = (query.state.data as CaptureItem | undefined)?.status;
      return status === "queued" || status === "running" ? READING_REFRESH_MS : false;
    },
  });

  if (item.isPending) {
    return (
      <View style={{ flex: 1, padding: theme.space["4"] }} testID="capture-review-loading">
        <SkeletonList rows={5} />
      </View>
    );
  }
  if (item.isError) {
    return (
      <QueryErrorView
        error={item.error}
        onRetry={() => void item.refetch()}
        retrying={item.isRefetching}
        org={orgId}
        testID="capture-review-error"
      />
    );
  }
  const data = item.data;
  if (data.review_status !== "pending") {
    return <HandledState item={data} />;
  }
  if (data.status === "queued" || data.status === "running") {
    return (
      <View style={{ flex: 1, padding: theme.space["4"], justifyContent: "center" }}>
        <EmptyState
          icon="clock"
          title={t("reading.title")}
          body={t("reading.body")}
          testID="capture-review-reading"
        />
      </View>
    );
  }
  return <ReviewForm key={data.id} item={data} orgId={orgId as string} />;
}

function HandledState({ item }: { item: CaptureItem }) {
  const t = useT("mobileCapture.review.handled");
  const theme = useTheme();
  const router = useRouter();
  const created = item.created;
  return (
    <View style={{ flex: 1, padding: theme.space["4"], justifyContent: "center" }}>
      <EmptyState
        icon="success"
        title={t(item.review_status === "dismissed" ? "dismissed" : "confirmed")}
        body={created ? t(`created.${created.kind}`) : undefined}
        {...(created && created.kind !== "asset"
          ? { action: { label: t("open"), onPress: () => router.replace(createdRoute(created)) } }
          : {})}
        testID="capture-review-handled"
      />
    </View>
  );
}

function createdRoute(created: CreatedLink): string {
  return created.kind === "expense" ? `/expense-claims/${created.id}` : `/bills/${created.id}`;
}

// ---- the form ------------------------------------------------------------------------------

function ReviewForm({ item, orgId }: { item: CaptureItem; orgId: string }) {
  const t = useT("mobileCapture.review");
  const tField = useT("capture.field");
  const theme = useTheme();
  const router = useRouter();
  const api = useApi();
  const queryClient = useQueryClient();
  const snackbar = useSnackbar();
  const online = useOnlineAction();
  const { activeOrg } = useShell();
  const format = useFormat(activeOrg?.time_zone ?? undefined);

  const [values, setValues] = useState<ReviewValues>(() => initialValues(item));
  const [touched, setTouched] = useState<Set<ReviewField>>(() => new Set());
  const [action, setAction] = useState<Action>("bill");
  const [confirming, setConfirming] = useState(false);
  const [similar, setSimilar] = useState<string[] | null>(null);
  const [submitError, setSubmitError] = useState<ApiError | null>(null);
  const [datePicker, setDatePicker] = useState(false);
  const [attachTo, setAttachTo] = useState<BillRow | null>(null);

  const low = useMemo(() => lowFields(item), [item]);
  const lowLeft = low.filter((name) => !touched.has(name));
  const failed = item.status === "failed";

  const touch = (name: ReviewField) =>
    setTouched((current) => (current.has(name) ? current : new Set([...current, name])));
  const change = <K extends ReviewField>(name: K, value: ReviewValues[K]) => {
    setValues((current) => ({ ...current, [name]: value }));
    touch(name);
  };

  const invalidate = () => queryClient.invalidateQueries({ queryKey: orgKey(orgId, "capture") });

  const confirm = useMutation({
    mutationFn: async ({ kind, acknowledge }: { kind: CreateKind; acknowledge: boolean }) =>
      (await unwrap(
        api.POST("/api/v1/o/{org}/capture/items/{public_id}/confirm", {
          params: { path: { org: orgId, public_id: item.id } },
          body: confirmBody(item, values, kind, acknowledge) as never,
        }),
      )) as unknown as { created: CreatedLink },
    onSuccess: async ({ created }, { kind }) => {
      setConfirming(false);
      setSimilar(null);
      snackbar.show({ message: t(`done.${kind}`) });
      await invalidate();
      router.replace(createdRoute(created));
    },
    onError: (error) => {
      setConfirming(false);
      if (error instanceof ConflictError && error.code === "capture.duplicate.similar") {
        const suspects = (error.latest as { suspects?: { message: string }[] }).suspects ?? [];
        setSimilar(suspects.map((s) => s.message).filter(Boolean));
        return;
      }
      setSimilar(null);
      setSubmitError(error instanceof ApiError ? error : null);
      if (!(error instanceof ApiError)) snackbar.show({ message: t("errors.generic") });
    },
  });

  const attach = useMutation({
    mutationFn: async (bill: BillRow) => {
      await unwrap(
        api.POST("/api/v1/o/{org}/files/attachments", {
          params: { path: { org: orgId } },
          body: { document: item.document.id, record_type: "purchases.Bill", record_id: bill.id },
        }),
      );
      await unwrap(
        api.POST("/api/v1/o/{org}/capture/items/{public_id}/dismiss", {
          params: { path: { org: orgId, public_id: item.id } },
        }),
      );
      return bill;
    },
    onSuccess: async (bill) => {
      setAttachTo(null);
      snackbar.show({ message: t("done.attach", { number: bill.number }) });
      await invalidate();
      router.replace(`/bills/${bill.id}`);
    },
    onError: (error) => {
      setAttachTo(null);
      setSubmitError(error instanceof ApiError ? error : null);
      if (!(error instanceof ApiError)) snackbar.show({ message: t("errors.generic") });
    },
  });

  const retry = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/o/{org}/capture/items/{public_id}/retry", {
          params: { path: { org: orgId, public_id: item.id } },
        }),
      ),
    onSuccess: () => invalidate(),
    onError: (error) => setSubmitError(error instanceof ApiError ? error : null),
  });

  const kind: CreateKind = action === "expense" ? "expense" : "bill";
  const missing = action === "attach" ? [] : missingValues(values, kind);
  const blockedReason =
    online.disabledReason ??
    (action !== "attach" && lowLeft.length > 0
      ? t("blocked.lowConfidence", { count: lowLeft.length })
      : missing.length > 0
        ? t("blocked.missing", { field: tField(fieldLabelKey(missing[0]!)) })
        : undefined);

  const money = (cents: number | null) =>
    cents === null
      ? t("empty")
      : format.money({ cents }, { currency: item.summary.currency || undefined });

  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }} testID="capture-review">
      <ScrollView contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["3"] }}>
        <Text variant="caption" tone="muted" numberOfLines={1}>
          {item.document.name}
        </Text>

        {failed ? (
          <Card tone="subtle" testID="capture-review-failed">
            <View style={{ gap: theme.space["2"] }}>
              <StatusChip label={t("failed.title")} tone="danger" />
              <Text>{item.error_message || t("failed.body")}</Text>
              <Button
                label={t("failed.retry")}
                icon="refresh"
                variant="secondary"
                loading={retry.isPending}
                disabledReason={online.disabledReason}
                onPress={online.guard(() => retry.mutate())}
                testID="capture-review-retry"
              />
            </View>
          </Card>
        ) : null}

        <DuplicateWarning item={item} />

        {low.length > 0 ? (
          <Text
            tone={lowLeft.length > 0 ? "danger" : "success"}
            accessibilityLiveRegion="polite"
            testID="capture-review-low-summary"
          >
            {lowLeft.length > 0 ? t("lowSummary", { count: lowLeft.length }) : t("lowDone")}
          </Text>
        ) : null}

        <ConfidenceField
          name="supplier"
          label={tField("supplier")}
          band={bandOf(item, "supplier")}
          touched={touched.has("supplier")}
          onLooksRight={() => touch("supplier")}
        >
          <SupplierPicker
            item={item}
            orgId={orgId}
            value={values.supplier}
            onChange={(v) => change("supplier", v)}
          />
        </ConfidenceField>

        <ConfidenceField
          name="date"
          label={tField("date")}
          band={bandOf(item, "date")}
          touched={touched.has("date")}
          onLooksRight={() => touch("date")}
        >
          <ListRow
            title={values.date ? format.date(values.date) : t("chooseDate")}
            leadingIcon="calendar"
            onPress={() => setDatePicker(true)}
            accessibilityLabel={t("dateLabel", {
              date: values.date ? format.date(values.date) : t("empty"),
            })}
            testID="capture-review-date"
          />
        </ConfidenceField>

        <ConfidenceField
          name="total"
          label={tField("total")}
          band={bandOf(item, "total")}
          touched={touched.has("total")}
          onLooksRight={() => touch("total")}
        >
          <AmountKeypadField
            label={tField("total")}
            value={values.total}
            onChange={(cents) => change("total", cents)}
            entry="keyboard"
            currency={item.summary.currency || undefined}
            invalidMessage={t("invalidAmount")}
            testID="capture-review-total"
          />
        </ConfidenceField>

        <ConfidenceField
          name="tax"
          label={tField("taxTotal")}
          band={bandOf(item, "tax")}
          touched={touched.has("tax")}
          onLooksRight={() => touch("tax")}
        >
          <AmountKeypadField
            label={tField("taxTotal")}
            value={values.tax}
            onChange={(cents) => change("tax", cents)}
            entry="keyboard"
            currency={item.summary.currency || undefined}
            invalidMessage={t("invalidAmount")}
            testID="capture-review-tax"
          />
        </ConfidenceField>

        <Text variant="heading" accessibilityRole="header" style={{ marginTop: theme.space["2"] }}>
          {t("action.title")}
        </Text>
        <SegmentedFilter<Action>
          options={[
            { value: "bill", label: t("action.bill") },
            { value: "expense", label: t("action.expense") },
            { value: "attach", label: t("action.attach") },
          ]}
          value={action}
          onChange={(next) => {
            setAction(next);
            setSubmitError(null);
          }}
          accessibilityLabel={t("action.title")}
          testID="capture-review-action"
        />

        {action === "attach" ? (
          <BillChooser
            orgId={orgId}
            supplierId={values.supplier?.kind === "existing" ? values.supplier.id : null}
            onChoose={setAttachTo}
            disabledReason={online.disabledReason}
          />
        ) : (
          <>
            <Text tone="muted">{t("draftRule")}</Text>
            <Button
              label={t(`submit.${kind}`)}
              icon="check"
              disabledReason={blockedReason}
              loading={confirm.isPending}
              onPress={online.guard(() => {
                setSubmitError(null);
                setConfirming(true);
              })}
              testID="capture-review-submit"
            />
          </>
        )}

        {submitError ? (
          <Card tone="subtle" testID="capture-review-submit-error">
            <Text tone="danger" accessibilityRole="alert">
              {submitError.message || t("errors.generic")}
            </Text>
            {submitError.reference ? (
              <Text variant="caption" tone="muted" selectable>
                {t("reference", { code: submitError.reference })}
              </Text>
            ) : null}
          </Card>
        ) : null}
      </ScrollView>

      <DatePicker
        visible={datePicker}
        value={values.date}
        today={todayIn(activeOrg?.time_zone ?? undefined)}
        onChange={(date) => {
          change("date", date);
          setDatePicker(false);
        }}
        onClose={() => setDatePicker(false)}
        title={tField("date")}
        testID="capture-review-date-picker"
      />

      <ConfirmSheet
        visible={confirming || similar !== null}
        title={similar !== null ? t("similar.title") : t(`confirm.title.${kind}`)}
        rows={[
          { label: tField("supplier"), value: values.supplier?.name ?? t("empty") },
          { label: tField("date"), value: values.date ? format.date(values.date) : t("empty") },
          { label: tField("total"), value: money(values.total) },
          { label: tField("taxTotal"), value: money(values.tax) },
        ]}
        message={
          similar !== null ? [t("similar.message"), ...similar].join("\n") : t("confirm.message")
        }
        confirmLabel={similar !== null ? t("similar.confirm") : t(`submit.${kind}`)}
        loading={confirm.isPending}
        confirmDisabledReason={online.disabledReason}
        onConfirm={online.guard(() => confirm.mutate({ kind, acknowledge: similar !== null }))}
        onCancel={() => {
          setConfirming(false);
          setSimilar(null);
        }}
        testID="capture-review-confirm"
      />

      <ConfirmSheet
        visible={attachTo !== null}
        title={t("attach.confirmTitle", { number: attachTo?.number ?? "" })}
        rows={
          attachTo
            ? [
                { label: tField("supplier"), value: attachTo.supplier.name },
                { label: tField("date"), value: format.date(attachTo.date) },
                { label: tField("total"), value: format.money(attachTo.total) },
              ]
            : []
        }
        message={t("attach.confirmMessage")}
        confirmLabel={t("attach.confirm")}
        loading={attach.isPending}
        confirmDisabledReason={online.disabledReason}
        onConfirm={online.guard(() => {
          if (attachTo) attach.mutate(attachTo);
        })}
        onCancel={() => setAttachTo(null)}
        testID="capture-review-attach-confirm"
      />
    </View>
  );
}

function fieldLabelKey(name: ReviewField): string {
  return name === "tax" ? "taxTotal" : name;
}

// ---- pieces --------------------------------------------------------------------------------

function ConfidenceField({
  name,
  label,
  band,
  touched,
  onLooksRight,
  children,
}: {
  name: ReviewField;
  label: string;
  band: Band;
  touched: boolean;
  onLooksRight: () => void;
  children: ReactNode;
}) {
  const t = useT("mobileCapture.review");
  const theme = useTheme();
  const mustConfirm = band === "low" && !touched;
  return (
    <View
      style={{
        gap: theme.space["2"],
        padding: theme.space["3"],
        borderRadius: theme.radius.lg,
        borderWidth: mustConfirm ? 2 : 1,
        borderColor: mustConfirm ? theme.colors.border.danger : theme.colors.border.default,
        backgroundColor: mustConfirm
          ? theme.colors.surface.dangerSubtle
          : theme.colors.surface.default,
      }}
      testID={`capture-field-${name}`}
    >
      <View
        style={{
          flexDirection: "row",
          alignItems: "center",
          justifyContent: "space-between",
          gap: theme.space["2"],
        }}
      >
        <Text variant="label">{label}</Text>
        <StatusChip
          label={t(`band.${band}`)}
          tone={BAND_TONES[band]}
          testID={`capture-field-${name}-band`}
        />
      </View>
      {children}
      {band === "low" ? (
        touched ? (
          <Text tone="success" testID={`capture-field-${name}-checked`}>
            {t("checked")}
          </Text>
        ) : (
          <View style={{ gap: theme.space["2"] }}>
            <Text tone="danger">{t("lowHint")}</Text>
            <Button
              label={t("looksRight")}
              variant="secondary"
              icon="check"
              accessibilityHint={t("looksRightHint", { field: label })}
              onPress={onLooksRight}
              testID={`capture-field-${name}-confirm`}
            />
          </View>
        )
      ) : null}
    </View>
  );
}

function DuplicateWarning({ item }: { item: CaptureItem }) {
  const t = useT("mobileCapture.review.duplicate");
  const theme = useTheme();
  const { existing, suspects } = item.duplicates;
  if (!existing && suspects.length === 0) return null;
  return (
    <Card tone="subtle" testID="capture-review-duplicate">
      <View style={{ gap: theme.space["2"] }}>
        <StatusChip label={t("title")} tone="warning" />
        {existing ? (
          <Text testID="capture-review-duplicate-existing">
            {t("existing", { number: existing.number, invoice: existing.supplier_invoice_no })}
          </Text>
        ) : null}
        {suspects.map((suspect) => (
          <Text key={suspect.id}>{suspect.message}</Text>
        ))}
      </View>
    </Card>
  );
}

function SupplierPicker({
  item,
  orgId,
  value,
  onChange,
}: {
  item: CaptureItem;
  orgId: string;
  value: SupplierChoice | null;
  onChange: (value: SupplierChoice) => void;
}) {
  const t = useT("mobileCapture.review.supplier");
  const api = useApi();
  const suppliers = useQuery({
    queryKey: orgKey(orgId, "contacts", { role: "supplier" }),
    queryFn: async () =>
      (
        (await unwrap(
          api.GET("/api/v1/o/{org}/contacts", {
            params: { path: { org: orgId }, query: { role: "supplier", limit: 200 } },
          }),
        )) as unknown as { results: ContactRow[] }
      ).results,
    staleTime: STALE_TIMES.reference,
  });
  const readName = item.fields.find((f) => f.name === "supplier_name")?.value || "";
  const options = useMemo(() => {
    const seen = new Set<string>();
    const list: PickerOption[] = [];
    const add = (id: string, name: string, description?: string) => {
      if (seen.has(id)) return;
      seen.add(id);
      list.push({ value: id, label: name, ...(description ? { description } : {}) });
    };
    if (item.supplier) add(item.supplier.id, item.supplier.name, t("matched"));
    for (const candidate of item.supplier_match.candidates ?? [])
      add(candidate.id, candidate.name, t("suggested"));
    for (const contact of suppliers.data ?? []) add(contact.id, contact.display_name);
    const newName = value?.kind === "new" ? value.name : readName;
    if (newName) list.push({ value: `new:${newName}`, label: t("create", { name: newName }) });
    return list;
  }, [item, suppliers.data, value, readName, t]);
  const names = useMemo(() => new Map(options.map((o) => [o.value, o.label])), [options]);
  const selected = value ? (value.kind === "existing" ? value.id : `new:${value.name}`) : null;
  return (
    <Picker
      label={t("label")}
      options={options}
      value={selected}
      placeholder={t("placeholder")}
      onChange={(next) => {
        if (next.startsWith("new:")) onChange({ kind: "new", name: next.slice(4) });
        else onChange({ kind: "existing", id: next, name: names.get(next) ?? next });
      }}
      testID="capture-review-supplier"
    />
  );
}

function BillChooser({
  orgId,
  supplierId,
  onChoose,
  disabledReason,
}: {
  orgId: string;
  supplierId: string | null;
  onChoose: (bill: BillRow) => void;
  disabledReason: string | undefined;
}) {
  const t = useT("mobileCapture.review.attach");
  const theme = useTheme();
  const api = useApi();
  const format = useFormat();
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setQuery(search.trim()), 300);
    return () => clearTimeout(timer);
  }, [search]);
  const bills = useQuery({
    queryKey: orgKey(orgId, "bills", "attach", { q: query, supplier: query ? null : supplierId }),
    queryFn: async () =>
      (
        (await unwrap(
          api.GET("/api/v1/o/{org}/bills", {
            params: {
              path: { org: orgId },
              query: {
                ...(query ? { q: query } : {}),
                ...(!query && supplierId ? { supplier: supplierId } : {}),
              },
            },
          }),
        )) as unknown as { results: BillRow[] }
      ).results,
    staleTime: STALE_TIMES.list,
  });
  return (
    <View style={{ gap: theme.space["2"] }} testID="capture-review-bills">
      <Text tone="muted">{t("intro")}</Text>
      <SearchField
        value={search}
        onChangeText={setSearch}
        label={t("search")}
        testID="capture-review-bill-search"
      />
      {bills.isPending ? (
        <SkeletonList rows={3} />
      ) : bills.isError ? (
        <QueryErrorView error={bills.error} compact onRetry={() => void bills.refetch()} />
      ) : bills.data.length === 0 ? (
        <Text tone="muted" testID="capture-review-bills-empty">
          {t("empty")}
        </Text>
      ) : (
        bills.data.map((bill) => (
          <Card key={bill.id} padded={false}>
            <ListRow
              title={`${bill.number} · ${bill.supplier.name}`}
              subtitle={[bill.supplier_invoice_no, format.date(bill.date)]
                .filter(Boolean)
                .join(" · ")}
              value={format.money(bill.total)}
              detail={<StatusChip label={bill.status_label} tone="neutral" />}
              onPress={disabledReason ? undefined : () => onChoose(bill)}
              disabled={!!disabledReason}
              accessibilityHint={disabledReason ?? t("chooseHint")}
              testID={`capture-review-bill-${bill.id}`}
            />
          </Card>
        ))
      )}
    </View>
  );
}
