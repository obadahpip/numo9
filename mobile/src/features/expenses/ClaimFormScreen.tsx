// Y-03-T15…T18: the claim form (route /claims/new; ?kind=mileage starts with a trip; ?id=<claim>
// edits your draft or rejected claim). A claim has several lines (T17): receipts — photo, amount
// (tax included), date, category, tax code (the organisation's G-02 default), project (J-01,
// optional), merchant, description — and trips (T16) — kilometres, or from / to with the
// distance, the CRA per-km rate from the server with the year's tiers, the estimated amount and
// the purpose. Totals are previews: the server prices mileage and totals the claim on save.
//
// "Save draft" goes through the send queue ("expense-draft"): if the connection drops while saving,
// the draft and its photos stay on the phone and are sent once it is back. "Submit" / "Resubmit"
// is online only, after a ConfirmSheet: the claim is saved, then submitted (a rejected claim is
// sent again — a new submission in its history, T18).
import { useQueryClient } from "@tanstack/react-query";
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { ScrollView, View } from "react-native";

import { ApiError } from "@/api";
import { QueryErrorView } from "@/errors";
import { useEmployeeOrg } from "@/features/pay/api";
import { centsToDecimal, todayIn, toCents, useFormat, type IsoDate } from "@/format";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { useApi } from "@/shell/api";
import {
  AmountKeypadField,
  AmountText,
  Button,
  Card,
  ConfirmSheet,
  DatePicker,
  Picker,
  SkeletonList,
  Switch,
  Text,
  TextField,
  useSnackbar,
  useTheme,
} from "@/ui";

import {
  claimKeys,
  saveClaim,
  submitClaim,
  useCategories,
  useClaim,
  useMileageRate,
  useProjects,
  type ClaimDetail,
  type ClaimInput,
  type MileageRate,
} from "./api";
import {
  pendingReceipts,
  sendExpenseDraft,
  setExpenseDraftClient,
  withUploadedReceipts,
} from "./claimDraft";
import { kmTenths, mileagePreview, tenthsToKm } from "./mileage";
import { ReceiptPhotoField, type ReceiptPhoto } from "./ReceiptPhotoField";
import { resultId } from "./sendJob";

export interface LineDraft {
  key: string;
  kind: "receipt" | "mileage";
  date: IsoDate;
  description: string;
  /** Integer cents (receipts). */
  amount: number | null;
  account: string | null;
  taxCode: string | null;
  merchant: string;
  receipt: ReceiptPhoto | null;
  project: string | null;
  /** Trip entered as from / to (else just the kilometres). */
  route: boolean;
  fromPlace: string;
  toPlace: string;
  km: string;
}

let nextKey = 0;
const key = () => `line-${(nextKey += 1)}`;

export function newLine(kind: LineDraft["kind"], date: IsoDate, taxCode: string | null): LineDraft {
  return {
    key: key(),
    kind,
    date,
    description: "",
    amount: null,
    account: null,
    taxCode: kind === "receipt" ? taxCode : null,
    merchant: "",
    receipt: null,
    project: null,
    route: false,
    fromPlace: "",
    toPlace: "",
    km: "",
  };
}

function fromDetail(claim: ClaimDetail): LineDraft[] {
  return claim.lines.map((line) => ({
    key: key(),
    kind: line.kind,
    date: line.date as IsoDate,
    description: line.description,
    amount: line.kind === "receipt" ? toCents(line.amount) : null,
    account: line.account?.id ?? null,
    taxCode: line.tax_code?.id ?? null,
    merchant: line.merchant ?? "",
    receipt: line.receipt
      ? { id: line.receipt.id, name: line.receipt.name, uri: null, size: 0, mimeType: "" }
      : null,
    project: line.project?.id ?? null,
    route: !!(line.from_place || line.to_place),
    fromPlace: line.from_place ?? "",
    toPlace: line.to_place ?? "",
    km: line.distance_km ?? "",
  }));
}

/** The claim body of the form (ClaimSerializer). */
export function claimInput(title: string, notes: string, lines: readonly LineDraft[]): ClaimInput {
  return {
    title,
    notes,
    lines: lines.map((line) => {
      const mileage = line.kind === "mileage";
      const tenths = mileage ? kmTenths(line.km) : null;
      return {
        kind: line.kind,
        date: line.date,
        description: line.description.trim(),
        account: mileage ? null : line.account,
        amount: mileage ? "0.00" : centsToDecimal(line.amount ?? 0),
        merchant: mileage ? "" : line.merchant.trim(),
        tax_code: mileage ? null : line.taxCode,
        receipt: mileage ? null : (line.receipt?.id ?? null),
        from_place: mileage && line.route ? line.fromPlace.trim() : "",
        to_place: mileage && line.route ? line.toPlace.trim() : "",
        distance_km: tenths ? tenthsToKm(tenths) : null,
        project: line.project,
      };
    }),
  };
}

/** Estimated cents of every line (mileage tiers counted in line order). */
export function linePreviews(lines: readonly LineDraft[], rate: MileageRate | undefined) {
  let prior = 0;
  return lines.map((line) => {
    if (line.kind === "receipt") return line.amount ?? 0;
    const tenths = kmTenths(line.km);
    if (!tenths || !rate?.first_tier_rate) return null;
    const preview = mileagePreview(tenths, rate, prior);
    prior += tenths;
    return preview.cents;
  });
}

function DateButton({
  label,
  value,
  onChange,
  today,
  testID,
}: {
  label: string;
  value: IsoDate;
  onChange: (date: IsoDate) => void;
  today: IsoDate;
  testID: string;
}) {
  const { timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const [open, setOpen] = useState(false);
  return (
    <View>
      <Button
        label={`${label}: ${f.date(value, { style: "long" })}`}
        variant="secondary"
        icon="calendar"
        onPress={() => setOpen(true)}
        testID={testID}
      />
      <DatePicker
        visible={open}
        value={value}
        today={today}
        max={today}
        title={label}
        onChange={(date) => {
          onChange(date);
          setOpen(false);
        }}
        onClose={() => setOpen(false)}
        testID={`${testID}-picker`}
      />
    </View>
  );
}

interface LineEditorProps {
  line: LineDraft;
  index: number;
  number: number;
  preview: number | null;
  rate: MileageRate | undefined;
  rateError: boolean;
  canRemove: boolean;
  onChange: (patch: Partial<LineDraft>) => void;
  onRemove: () => void;
}

function LineEditor({
  line,
  index,
  number,
  preview,
  rate,
  rateError,
  canRemove,
  onChange,
  onRemove,
}: LineEditorProps) {
  const theme = useTheme();
  const t = useT("mobileEmployee.claims.form");
  const { timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const today = todayIn(timeZone);
  const categories = useCategories();
  const projects = useProjects();
  const id = `claim-line-${index}`;
  const projectOptions = (projects.data?.projects ?? []).map((p) => ({
    value: p.id,
    label: `${p.code} · ${p.name}`,
    description: p.customer ?? undefined,
    keywords: [p.code],
  }));

  return (
    <Card testID={id}>
      <View style={{ gap: theme.space["3"] }}>
        <View style={{ flexDirection: "row", alignItems: "center" }}>
          <Text variant="subheading" accessibilityRole="header" style={{ flex: 1 }}>
            {line.kind === "mileage" ? t("lineMileage", { number }) : t("lineReceipt", { number })}
          </Text>
          {canRemove ? (
            <Button
              label={t("removeLine")}
              variant="ghost"
              fullWidth={false}
              onPress={onRemove}
              testID={`${id}-remove`}
            />
          ) : null}
        </View>
        {line.kind === "receipt" ? (
          <>
            <ReceiptPhotoField
              value={line.receipt}
              onChange={(receipt) => onChange({ receipt })}
              testID={`${id}-receipt`}
            />
            <AmountKeypadField
              label={t("amount")}
              value={line.amount}
              onChange={(amount) => onChange({ amount })}
              entry="keyboard"
              testID={`${id}-amount`}
            />
            <DateButton
              label={t("date")}
              value={line.date}
              onChange={(date) => onChange({ date })}
              today={today}
              testID={`${id}-date`}
            />
            <TextField
              label={t("merchant")}
              optional
              value={line.merchant}
              onChangeText={(merchant) => onChange({ merchant })}
              maxLength={200}
              testID={`${id}-merchant`}
            />
            <Picker
              label={t("category")}
              placeholder={t("chooseCategory")}
              value={line.account}
              onChange={(account) => onChange({ account })}
              options={(categories.data?.categories ?? []).map((c) => ({
                value: c.id,
                label: c.name,
                keywords: [c.code],
              }))}
              disabled={!categories.data}
              testID={`${id}-category`}
            />
            <Picker
              label={t("taxCode")}
              placeholder={t("chooseTax")}
              value={line.taxCode}
              onChange={(taxCode) => onChange({ taxCode })}
              options={(categories.data?.tax_codes ?? []).map((c) => ({
                value: c.id,
                label: c.name,
                keywords: [c.code],
              }))}
              disabled={!categories.data}
              testID={`${id}-tax`}
            />
          </>
        ) : (
          <>
            <DateButton
              label={t("date")}
              value={line.date}
              onChange={(date) => onChange({ date })}
              today={today}
              testID={`${id}-date`}
            />
            <Switch
              label={t("route")}
              value={line.route}
              onValueChange={(route) => onChange({ route })}
              testID={`${id}-route`}
            />
            {line.route ? (
              <>
                <TextField
                  label={t("from")}
                  value={line.fromPlace}
                  onChangeText={(fromPlace) => onChange({ fromPlace })}
                  maxLength={200}
                  testID={`${id}-from`}
                />
                <TextField
                  label={t("to")}
                  value={line.toPlace}
                  onChangeText={(toPlace) => onChange({ toPlace })}
                  maxLength={200}
                  testID={`${id}-to`}
                />
              </>
            ) : null}
            <TextField
              label={line.route ? t("distance") : t("km")}
              value={line.km}
              onChangeText={(km) => onChange({ km })}
              keyboardType="decimal-pad"
              maxLength={8}
              testID={`${id}-km`}
            />
            <TextField
              label={t("purpose")}
              value={line.description}
              onChangeText={(description) => onChange({ description })}
              maxLength={500}
              testID={`${id}-purpose`}
            />
            <View testID={`${id}-rate`} style={{ gap: theme.space["1"] }}>
              {rate ? (
                <>
                  <Text variant="caption" tone="muted">
                    {t("rate", {
                      first: f.money(rate.first_tier_rate),
                      threshold: rate.tier_threshold_km,
                      second: f.money(rate.second_tier_rate),
                    })}
                  </Text>
                  {Number(rate.year_to_date_km) > 0 ? (
                    <Text variant="caption" tone="muted">
                      {t("yearToDate", { km: Number(rate.year_to_date_km) })}
                    </Text>
                  ) : null}
                </>
              ) : rateError ? (
                <Text variant="caption" tone="danger">
                  {t("rateUnavailable")}
                </Text>
              ) : null}
            </View>
          </>
        )}
        {line.kind === "mileage" && preview !== null ? (
          <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
            <Text tone="muted">{t("estimated")}</Text>
            <AmountText value={centsToDecimal(preview)} testID={`${id}-preview`} />
          </View>
        ) : null}
        {projectOptions.length > 0 ? (
          <Picker
            label={t("project")}
            placeholder={t("noProject")}
            value={line.project}
            onChange={(project) => onChange({ project })}
            options={projectOptions}
            testID={`${id}-project`}
          />
        ) : null}
        {line.kind === "receipt" ? (
          <TextField
            label={t("description")}
            optional
            value={line.description}
            onChangeText={(description) => onChange({ description })}
            maxLength={500}
            testID={`${id}-description`}
          />
        ) : null}
      </View>
    </Card>
  );
}

export function ClaimFormScreen() {
  const theme = useTheme();
  const t = useT("mobileEmployee.claims.form");
  const params = useLocalSearchParams<{ id?: string; kind?: string }>();
  const editing = params.id ?? null;
  const router = useRouter();
  const api = useApi();
  const queryClient = useQueryClient();
  const snackbar = useSnackbar();
  const online = useOnlineAction();
  const { orgId, timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const today = todayIn(timeZone);
  const categories = useCategories();
  const existing = useClaim(editing);

  const [claimId, setClaimId] = useState<string | null>(editing);
  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<LineDraft[]>(() => [
    newLine(params.kind === "mileage" ? "mileage" : "receipt", today, null),
  ]);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [filled, setFilled] = useState(false);
  const [defaulted, setDefaulted] = useState(false);

  useEffect(() => setExpenseDraftClient(() => api), [api]);

  // The claim being edited fills the form once (state adjusted while rendering).
  if (editing && existing.data && !filled) {
    setFilled(true);
    setTitle(existing.data.title);
    setNotes(existing.data.notes);
    const found = fromDetail(existing.data);
    if (found.length > 0) setLines(found);
  }

  // The organisation's default purchase tax code (G-02) on the new receipt lines.
  const defaultTax = categories.data?.default_tax_code ?? null;
  if (defaultTax && !defaulted && !editing) {
    setDefaulted(true);
    setLines((rows) =>
      rows.map((row) =>
        row.kind === "receipt" && !row.taxCode ? { ...row, taxCode: defaultTax } : row,
      ),
    );
  }

  const firstTrip = lines.find((line) => line.kind === "mileage");
  const rate = useMileageRate(firstTrip ? firstTrip.date : null, claimId);
  const previews = useMemo(() => linePreviews(lines, rate.data), [lines, rate.data]);
  const total = previews.reduce<number>((sum, cents) => sum + (cents ?? 0), 0);
  const rejected = existing.data?.status === "rejected";

  if (editing && existing.isPending) {
    return (
      <View testID="claim-form-loading" style={{ padding: theme.space["4"] }}>
        <Card>
          <SkeletonList rows={4} />
        </Card>
      </View>
    );
  }
  if (editing && existing.isError && !existing.data) {
    return (
      <QueryErrorView
        error={existing.error}
        org={orgId}
        onRetry={() => void existing.refetch()}
        retrying={existing.isFetching}
      />
    );
  }

  const update = (index: number, patch: Partial<LineDraft>) =>
    setLines((rows) => rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  const add = (kind: LineDraft["kind"]) =>
    setLines((rows) => [...rows, newLine(kind, today, defaultTax)]);
  const remove = (index: number) => setLines((rows) => rows.filter((_, i) => i !== index));

  /** What blocks sending (null: ready). */
  const problem = (): string | null => {
    if (lines.length === 0) return t("needsLine");
    for (const line of lines) {
      if (line.kind === "mileage" && !kmTenths(line.km)) return t("needsKm");
      if (line.kind === "receipt" && !line.amount) return t("needsAmount");
    }
    return null;
  };
  const claimTitle = () =>
    title.trim() || t("defaultTitle", { date: f.date(today, { style: "medium" }) });
  const input = () => claimInput(claimTitle(), notes.trim(), lines);
  const done = (id: string | null) => {
    if (orgId) void queryClient.invalidateQueries({ queryKey: claimKeys.all(orgId) });
    if (id) router.replace(`/claims/${id}`);
    else if (router.canGoBack()) router.back();
    else router.replace("/requests");
  };

  const saveDraft = async () => {
    if (!orgId) return;
    const blocked = problem();
    if (blocked) {
      setError(blocked);
      return;
    }
    setError(null);
    setSaving(true);
    try {
      const outcome = await sendExpenseDraft(
        orgId,
        {
          claimId,
          claim: input(),
          receipts: pendingReceipts(lines.map((line) => line.receipt)),
        },
        t("queueDescription", { title: claimTitle() }),
      );
      if (outcome.kind === "refused") {
        setError(outcome.error.message ?? t("saveFailed"));
        return;
      }
      if (outcome.kind === "sent") {
        snackbar.show({ message: t("saved") });
        done(resultId(outcome.result));
      } else {
        snackbar.show({ message: t("queued") });
        done(null);
      }
    } finally {
      setSaving(false);
    }
  };

  const submit = async () => {
    if (!orgId) return;
    setConfirming(false);
    setError(null);
    setSaving(true);
    let id = claimId;
    try {
      const body = await withUploadedReceipts(
        api,
        orgId,
        input(),
        pendingReceipts(lines.map((line) => line.receipt)),
      );
      // the uploaded photos are kept on the lines: a retry doesn't upload them again
      setLines((rows) =>
        rows.map((row, i) =>
          row.receipt && !row.receipt.id && body.lines[i]?.receipt
            ? { ...row, receipt: { ...row.receipt, id: body.lines[i]?.receipt ?? null } }
            : row,
        ),
      );
      const saved = await saveClaim(api, orgId, id, body);
      id = saved.id;
      setClaimId(id);
      await submitClaim(api, orgId, id, rejected);
      snackbar.show({ message: rejected ? t("resubmitted") : t("submitted") });
      done(id);
    } catch (failure) {
      setError(failure instanceof ApiError && failure.message ? failure.message : t("saveFailed"));
    } finally {
      setSaving(false);
    }
  };

  const openConfirm = () => {
    const blocked = problem();
    if (blocked) {
      setError(blocked);
      return;
    }
    setError(null);
    setConfirming(true);
  };

  return (
    <ScrollView
      testID="claim-form"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      keyboardShouldPersistTaps="handled"
    >
      <Stack.Screen options={{ title: editing ? t("titleEdit") : t("titleNew") }} />
      {rejected && existing.data?.rejection_reason ? (
        <Card tone="subtle" testID="claim-form-rejected">
          <Text tone="danger" accessibilityRole="alert">
            {t("rejectedReason", { reason: existing.data.rejection_reason })}
          </Text>
        </Card>
      ) : null}
      <TextField
        label={t("claimTitle")}
        value={title}
        onChangeText={setTitle}
        placeholder={t("defaultTitle", { date: f.date(today, { style: "medium" }) })}
        maxLength={200}
        testID="claim-title"
      />
      {lines.map((line, index) => (
        <LineEditor
          key={line.key}
          line={line}
          index={index}
          number={lines.slice(0, index + 1).filter((l) => l.kind === line.kind).length}
          preview={previews[index] ?? null}
          rate={rate.data}
          rateError={rate.isError}
          canRemove={lines.length > 1}
          onChange={(patch) => update(index, patch)}
          onRemove={() => remove(index)}
        />
      ))}
      <View style={{ flexDirection: "row", gap: theme.space["2"] }}>
        <View style={{ flex: 1 }}>
          <Button
            label={t("addReceipt")}
            icon="plus"
            variant="secondary"
            onPress={() => add("receipt")}
            testID="claim-add-receipt"
          />
        </View>
        <View style={{ flex: 1 }}>
          <Button
            label={t("addTrip")}
            icon="plus"
            variant="secondary"
            onPress={() => add("mileage")}
            testID="claim-add-trip"
          />
        </View>
      </View>
      <TextField
        label={t("notes")}
        optional
        value={notes}
        onChangeText={setNotes}
        maxLength={2000}
        multiline
        testID="claim-notes"
      />
      <Card testID="claim-total">
        <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
          <Text variant="bodyStrong">{t("total")}</Text>
          <AmountText value={centsToDecimal(total)} testID="claim-total-preview" />
        </View>
        <Text variant="caption" tone="muted">
          {t("estimate")}
        </Text>
      </Card>
      {error ? (
        <Text tone="danger" accessibilityRole="alert" testID="claim-form-error">
          {error}
        </Text>
      ) : null}
      <Button
        label={t("saveDraft")}
        variant="secondary"
        onPress={() => void saveDraft()}
        loading={saving && !confirming}
        disabled={saving}
        testID="claim-save"
      />
      <Button
        label={rejected ? t("resubmit") : t("submit")}
        onPress={openConfirm}
        disabledReason={online.disabledReason}
        disabled={saving}
        testID="claim-submit"
      />
      <ConfirmSheet
        visible={confirming}
        title={rejected ? t("confirmResubmitTitle") : t("confirmTitle")}
        rows={[
          { label: t("confirmTitleRow"), value: claimTitle() },
          { label: t("confirmLines"), value: String(lines.length) },
          { label: t("total"), amount: centsToDecimal(total), strong: true },
        ]}
        message={t("confirmMessage")}
        confirmLabel={rejected ? t("resubmit") : t("submit")}
        onConfirm={online.guard(() => void submit())}
        onCancel={() => setConfirming(false)}
        loading={saving}
        confirmDisabledReason={online.disabledReason}
        testID="claim-confirm"
      />
    </ScrollView>
  );
}
