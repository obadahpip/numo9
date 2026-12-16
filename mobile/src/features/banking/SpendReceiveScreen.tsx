// Y-02-T10 / Y-02-T11: Spend money / Receive money (routes /spend-money and /receive-money; the
// Capture hub opens them too) — record a payment from (or into) any bank or cash account with no
// feed (gap-27): amount on the keypad, date chips, bank account, contact (optional), account
// (expense accounts for spend, revenue accounts for receive), tax code defaulted by the server
// (G-02: GET bank-transactions/tax-default — the account's default, then the supplier's province /
// the place of supply) among the codes of that side in effect on the date (expired rates are not
// offered), description, reference, receipt photos.
//
// Submit (T11) is online-only ("Needs connection" offline, nothing queued) and goes through a
// confirm sheet with the amount, accounts and tax. The amount entered is the total that moved
// (tax inclusive): the server computes the net and tax. F-07: at entry the app already warns when
// the spend takes an asset account below zero (preview); on submit the server decides — a WARN
// (422) asks for a reason and sends again with it, a BLOCK (409) explains why and offers no way
// past it. One Idempotency-Key per request body: a double tap (or a retry after a dropped
// connection) posts one transaction.
import { useQueryClient } from "@tanstack/react-query";
import * as Crypto from "expo-crypto";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useMemo, useRef, useState } from "react";
import { Linking, ScrollView, View } from "react-native";

import { ApiError, IDEMPOTENCY_HEADER, unwrap, ValidationError } from "@/api";
import { useWriteGuard } from "@/entitlements";
import { useShell } from "@/features/shell/ShellProvider";
import { centsToDecimal, todayIn, toCents, useFormat } from "@/format";
import { useT } from "@/i18n";
import { isOnline } from "@/net";
import { orgKey } from "@/query";
import { useApi } from "@/shell/api";
import {
  AmountKeypadField,
  Button,
  Card,
  ConfirmSheet,
  DateChips,
  ErrorState,
  IconButton,
  Picker,
  StatusChip,
  Text,
  TextField,
  useSnackbar,
  useTheme,
  type ConfirmSummaryRow,
  type PickerOption,
} from "@/ui";

import {
  AttachmentPermissionError,
  pickPhoto,
  uploadAttachment,
  type PickedFile,
} from "./attachments";
import { bankingWebUrl, displayBalance } from "./BankAccountsScreen";
import { negativeCashOf, projectedNegative, type NegativeCash } from "./negativeCash";
import {
  bankingKey,
  useBankAccounts,
  useContacts,
  useLedgerAccounts,
  useTaxCodes,
  useTaxDefault,
} from "./queries";
import { asType, type BankTransactionDetail, type TransactionKind } from "./types";

export type SpendReceiveMode = TransactionKind;

/** "No tax" in the tax picker (an empty code: the line has no tax). */
export const NO_TAX = "__none__";

interface Attachment {
  key: string;
  file: PickedFile;
  status: "uploading" | "done" | "failed";
  documentId?: string;
}

export interface SpendReceiveScreenProps {
  mode: SpendReceiveMode;
  /** Pre-selected bank account (e.g. from an account's screen). */
  bankAccountId?: string;
  /** Injected picker (tests); default the camera / photo library. */
  pickFile?: (source: "camera" | "library") => Promise<PickedFile | null>;
  /** Injected uploader (tests); default the upload sessions. */
  upload?: typeof uploadAttachment;
}

/** The request body (kept stable so the same form sends the same JSON). */
export function transactionBody(input: {
  kind: SpendReceiveMode;
  bankAccount: string;
  date: string;
  contact: string | null;
  reference: string;
  account: string;
  amountCents: number;
  description: string;
  taxCode: string;
  attachments: string[];
  overrideReason?: string;
}) {
  return {
    kind: input.kind,
    bank_account: input.bankAccount,
    date: input.date,
    contact: input.contact,
    reference: input.reference.trim(),
    tax_mode: "inclusive" as const,
    lines: [
      {
        account: input.account,
        amount: centsToDecimal(input.amountCents),
        description: input.description.trim(),
        tax_code: input.taxCode,
      },
    ],
    attachments: input.attachments,
    override_reason: input.overrideReason?.trim() ?? "",
  };
}

export function SpendReceiveScreen({
  mode,
  bankAccountId,
  pickFile = pickPhoto,
  upload = uploadAttachment,
}: SpendReceiveScreenProps) {
  const theme = useTheme();
  const t = useT("mobileBanking.form");
  const api = useApi();
  const router = useRouter();
  const queryClient = useQueryClient();
  const snackbar = useSnackbar();
  // Y-02-T45: online + not read-only + Banking in the package.
  const online = useWriteGuard("accounting.banking.write");
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const f = useFormat(activeOrg?.time_zone);
  const today = todayIn(f.timeZone);

  const [amountCents, setAmountCents] = useState<number | null>(null);
  const [date, setDate] = useState(today);
  const [pickedBank, setBankAccount] = useState<string | null>(bankAccountId ?? null);
  const [contact, setContact] = useState<string | null>(null);
  const [account, setAccount] = useState<string | null>(null);
  // The code the person picked, for the account / contact / date it was picked for: a new
  // default (any of them changed) replaces a code the person picked for other inputs.
  const [taxPick, setTaxPick] = useState<{ for: string; code: string } | null>(null);
  const [description, setDescription] = useState("");
  const [reference, setReference] = useState("");
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [showErrors, setShowErrors] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [refusal, setRefusal] = useState<NegativeCash | null>(null);
  const [overrideReason, setOverrideReason] = useState("");
  const [submitError, setSubmitError] = useState<ApiError | null>(null);
  const [sending, setSending] = useState(false);
  const sendingRef = useRef(false);
  const keyRef = useRef<{ body: string; key: string } | null>(null);

  const banks = useBankAccounts(orgId);
  const contacts = useContacts(orgId);
  const ledger = useLedgerAccounts(orgId, mode);
  const codes = useTaxCodes(orgId, mode, date);
  const amount = amountCents ? centsToDecimal(amountCents) : null;
  const taxDefault = useTaxDefault(orgId, { kind: mode, date, account, contact, amount });

  const bankRows = useMemo(
    () => (banks.data ?? []).filter((b) => b.archived_at == null),
    [banks.data],
  );
  // The only account is chosen for the person.
  const bankAccount = pickedBank ?? (bankRows.length === 1 ? (bankRows[0]?.id ?? null) : null);
  const bank = bankRows.find((b) => b.id === bankAccount) ?? null;
  const ledgerAccount = (ledger.data ?? []).find((a) => a.id === account) ?? null;
  const taxInputs = `${account}|${contact}|${date}`;
  const taxChoice = taxPick?.for === taxInputs ? taxPick.code : null;
  const setTaxChoice = (code: string) => setTaxPick({ for: taxInputs, code });
  const defaultCode = taxDefault.data?.code ?? "";
  const taxCode = taxChoice ?? defaultCode;
  const codeRow = (codes.data ?? []).find((c) => c.code === taxCode) ?? null;
  const taxLabel = taxCode ? (codeRow ? `${codeRow.code} · ${codeRow.name}` : taxCode) : t("noTax");
  const taxPreview =
    taxCode === defaultCode && amount
      ? (taxDefault.data?.taxes ?? []).reduce((sum, p) => sum + Math.abs(toCents(p.amount)), 0)
      : null;
  const negativeAfter = projectedNegative(bank?.ledger_balance, amountCents, {
    isLiability: bank?.is_liability ?? false,
    kind: mode,
  });

  const errors = {
    amount: !amountCents ? t("errors.amount") : null,
    bankAccount: !bankAccount ? t("errors.bankAccount") : null,
    account: !account ? t("errors.account") : null,
  };
  const uploading = attachments.some((a) => a.status === "uploading");
  const valid = !errors.amount && !errors.bankAccount && !errors.account;

  const bankOptions: PickerOption[] = bankRows.map((b) => {
    const shown = displayBalance(b);
    return {
      value: b.id,
      label: b.display_name,
      description: `${b.type_label} · ${f.money(shown.value, { currency: shown.currency })}`,
    };
  });
  const contactOptions: PickerOption[] = (contacts.data ?? []).map((c) => ({
    value: c.id,
    label: c.display_name,
  }));
  const accountOptions: PickerOption[] = (ledger.data ?? []).map((a) => ({
    value: a.id,
    label: `${a.code} · ${a.name}`,
    description: a.subtype_label,
    keywords: [a.code],
  }));
  const taxOptions: PickerOption[] = [
    { value: NO_TAX, label: t("noTax") },
    ...(codes.data ?? []).map((c) => ({
      value: c.code,
      label: `${c.code} · ${c.name}`,
      description:
        c.code === defaultCode
          ? t("taxDefault", { rate: f.percent(c.rate, { points: true }) })
          : f.percent(c.rate, { points: true }),
    })),
  ];

  const addAttachment = async (source: "camera" | "library") => {
    let file: PickedFile | null;
    try {
      file = await pickFile(source);
    } catch (error) {
      if (error instanceof AttachmentPermissionError) {
        snackbar.show({
          message: source === "camera" ? t("attach.cameraDenied") : t("attach.libraryDenied"),
          actionLabel: t("attach.settings"),
          onUndo: () => void Linking.openSettings(),
        });
      }
      return;
    }
    if (!file || !orgId) return;
    const key = Crypto.randomUUID();
    const picked = file;
    setAttachments((list) => [...list, { key, file: picked, status: "uploading" }]);
    try {
      const document = await upload(api, orgId, picked);
      setAttachments((list) =>
        list.map((a) => (a.key === key ? { ...a, status: "done", documentId: document.id } : a)),
      );
    } catch {
      setAttachments((list) => list.map((a) => (a.key === key ? { ...a, status: "failed" } : a)));
    }
  };

  const retryAttachment = async (item: Attachment) => {
    if (!orgId) return;
    setAttachments((list) =>
      list.map((a) => (a.key === item.key ? { ...a, status: "uploading" } : a)),
    );
    try {
      const document = await upload(api, orgId, item.file);
      setAttachments((list) =>
        list.map((a) =>
          a.key === item.key ? { ...a, status: "done", documentId: document.id } : a,
        ),
      );
    } catch {
      setAttachments((list) =>
        list.map((a) => (a.key === item.key ? { ...a, status: "failed" } : a)),
      );
    }
  };

  const review = () => {
    setShowErrors(true);
    if (!valid || uploading) return;
    setRefusal(null);
    setSubmitError(null);
    setOverrideReason("");
    setConfirming(true);
  };

  const submit = async () => {
    // One request at a time: a second tap while sending does nothing.
    if (sendingRef.current || !orgId || !bankAccount || !account || !amountCents) return;
    if (refusal?.kind === "block") return;
    const body = transactionBody({
      kind: mode,
      bankAccount,
      date,
      contact,
      reference,
      account,
      amountCents,
      description,
      taxCode,
      attachments: attachments.flatMap((a) => (a.documentId ? [a.documentId] : [])),
      overrideReason: refusal?.kind === "warn" ? overrideReason : "",
    });
    // The same body keeps its key (a retry is replayed, never posted twice); another body
    // (e.g. with the reason after a warning) gets a new one.
    const fingerprint = JSON.stringify(body);
    if (keyRef.current?.body !== fingerprint) {
      keyRef.current = { body: fingerprint, key: Crypto.randomUUID() };
    }
    sendingRef.current = true;
    setSending(true);
    setSubmitError(null);
    try {
      const created = asType<BankTransactionDetail>(
        await unwrap(
          api.POST("/api/v1/o/{org}/bank-transactions", {
            params: {
              path: { org: orgId },
              header: { [IDEMPOTENCY_HEADER]: keyRef.current.key },
            },
            body,
          }),
        ),
      );
      setConfirming(false);
      void queryClient.invalidateQueries({ queryKey: bankingKey(orgId) });
      void queryClient.invalidateQueries({ queryKey: orgKey(orgId, "mobile") });
      snackbar.show({
        message: mode === "spend" ? t("done.spend") : t("done.receive"),
      });
      router.replace(`/bank-transactions/${created.id}`);
    } catch (error) {
      const refused = negativeCashOf(error);
      if (refused) {
        setRefusal(refused);
      } else if (error instanceof ApiError) {
        setSubmitError(error);
      } else {
        throw error;
      }
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  };

  const rows: ConfirmSummaryRow[] = [
    ...(amountCents
      ? [{ label: t("amount"), amount: centsToDecimal(amountCents), strong: true }]
      : []),
    { label: mode === "spend" ? t("paidFrom") : t("paidInto"), value: bank?.display_name ?? "" },
    {
      label: t("account"),
      value: ledgerAccount ? `${ledgerAccount.code} · ${ledgerAccount.name}` : "",
    },
    { label: t("tax"), value: taxLabel },
    ...(taxPreview != null && taxPreview > 0
      ? [{ label: t("taxIncluded"), amount: centsToDecimal(taxPreview) }]
      : []),
    { label: t("date"), value: f.date(date) },
    ...(contact
      ? [
          {
            label: mode === "spend" ? t("paidTo") : t("receivedFrom"),
            value: contactOptions.find((c) => c.value === contact)?.label ?? "",
          },
        ]
      : []),
  ];

  const fieldError = (name: string) =>
    submitError instanceof ValidationError ? (submitError.fieldErrors[name]?.[0] ?? null) : null;

  const confirmDisabledReason =
    online.disabledReason ??
    (refusal?.kind === "block"
      ? t("negative.blockedReason")
      : refusal?.kind === "warn" && overrideReason.trim().length === 0
        ? t("negative.reasonNeeded")
        : undefined);

  if (banks.isSuccess && bankRows.length === 0) {
    return (
      <View style={{ flex: 1, justifyContent: "center", padding: theme.space["4"] }}>
        <Card testID="spend-no-bank">
          <Text variant="subheading">{t("noBankTitle")}</Text>
          <Text tone="muted">{t("noBankBody")}</Text>
          <Button
            label={t("setUpOnWeb")}
            icon="external"
            onPress={() => (orgId ? void Linking.openURL(bankingWebUrl(orgId)) : undefined)}
          />
        </Card>
      </View>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}>
      <ScrollView
        testID={`${mode}-money-form`}
        contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
        keyboardShouldPersistTaps="handled"
      >
        <AmountKeypadField
          testID="form-amount"
          label={t("amount")}
          value={amountCents}
          onChange={setAmountCents}
          hint={t("amountHint")}
          error={showErrors ? errors.amount : null}
        />
        {negativeAfter != null && bank ? (
          <Card testID="form-negative-preview" tone="subtle">
            <View style={{ flexDirection: "row", gap: theme.space["2"], alignItems: "center" }}>
              <StatusChip tone="warning" label={t("negative.chip")} />
            </View>
            <Text>
              {t("negative.preview", {
                name: bank.display_name,
                amount: f.money(centsToDecimal(negativeAfter)),
              })}
            </Text>
            <Text tone="muted">
              {bank.type === "cash" ? t("negative.cashHint") : t("negative.bankHint")}
            </Text>
          </Card>
        ) : null}
        <DateChips
          testID="form-date"
          label={t("date")}
          value={date}
          onChange={setDate}
          timeZone={f.timeZone}
          max={today}
        />
        <Picker
          testID="form-bank"
          label={mode === "spend" ? t("paidFrom") : t("paidInto")}
          options={bankOptions}
          value={bankAccount}
          onChange={setBankAccount}
          placeholder={t("chooseBank")}
          error={showErrors ? errors.bankAccount : null}
        />
        <Picker
          testID="form-contact"
          label={mode === "spend" ? t("paidTo") : t("receivedFrom")}
          options={contactOptions}
          value={contact}
          onChange={setContact}
          placeholder={t("optional")}
          searchable
        />
        <Picker
          testID="form-account"
          label={t("account")}
          options={accountOptions}
          value={account}
          onChange={setAccount}
          placeholder={mode === "spend" ? t("chooseExpense") : t("chooseRevenue")}
          searchable
          error={showErrors ? (errors.account ?? fieldError("lines.0.account")) : null}
        />
        <Picker
          testID="form-tax"
          label={t("tax")}
          options={taxOptions}
          value={taxCode ? taxCode : NO_TAX}
          onChange={(value) => setTaxChoice(value === NO_TAX ? "" : value)}
          hint={
            taxChoice === null && taxDefault.data?.code
              ? t("taxDefaultHint", { code: taxDefault.data.code })
              : undefined
          }
          error={fieldError("lines.0.tax_code")}
          disabled={!account}
        />
        <TextField
          testID="form-description"
          label={t("description")}
          value={description}
          onChangeText={setDescription}
          optional
        />
        <TextField
          testID="form-reference"
          label={t("reference")}
          value={reference}
          onChangeText={setReference}
          optional
        />
        <AttachmentStrip
          items={attachments}
          onAdd={(source) => void addAttachment(source)}
          onRetry={(item) => void retryAttachment(item)}
          onRemove={(item) => setAttachments((list) => list.filter((a) => a.key !== item.key))}
        />
        <Button
          testID="form-review"
          label={t("review")}
          onPress={online.guard(review)}
          disabledReason={online.disabledReason ?? (uploading ? t("attach.waiting") : undefined)}
        />
      </ScrollView>
      <ConfirmSheet
        testID="spend-confirm"
        visible={confirming}
        title={mode === "spend" ? t("confirm.spendTitle") : t("confirm.receiveTitle")}
        rows={rows}
        message={t("confirm.message")}
        confirmLabel={refusal?.kind === "warn" ? t("confirm.recordAnyway") : t("confirm.record")}
        loading={sending}
        confirmDisabledReason={confirmDisabledReason}
        onCancel={() => {
          if (!sending) setConfirming(false);
        }}
        onConfirm={() => {
          if (isOnline()) void submit();
        }}
      >
        {refusal ? (
          <Refusal refusal={refusal} reason={overrideReason} onReason={setOverrideReason} />
        ) : null}
        {submitError ? (
          <ErrorState
            compact
            testID="spend-submit-error"
            body={submitError.message}
            reference={submitError.reference ?? submitError.code ?? "—"}
          />
        ) : null}
      </ConfirmSheet>
    </View>
  );
}

function Refusal({
  refusal,
  reason,
  onReason,
}: {
  refusal: NegativeCash;
  reason: string;
  onReason: (value: string) => void;
}) {
  const theme = useTheme();
  const t = useT("mobileBanking.form.negative");
  return (
    <View
      testID={refusal.kind === "warn" ? "spend-negative-warning" : "spend-negative-blocked"}
      accessibilityLiveRegion="assertive"
      style={{ gap: theme.space["2"] }}
    >
      <StatusChip
        tone={refusal.kind === "warn" ? "warning" : "danger"}
        label={refusal.kind === "warn" ? t("warnChip") : t("blockChip")}
      />
      {refusal.shortfalls.length > 0 ? (
        refusal.shortfalls.map((s) => (
          <Text key={s.account.id} testID="spend-negative-message">
            {s.message}
          </Text>
        ))
      ) : (
        <Text testID="spend-negative-message">{refusal.detail}</Text>
      )}
      {refusal.kind === "warn" ? (
        <TextField
          testID="spend-override-reason"
          label={t("reason")}
          hint={t("reasonHint")}
          value={reason}
          onChangeText={onReason}
        />
      ) : (
        <Text tone="muted" testID="spend-negative-fix">
          {t("blockedBody")}
        </Text>
      )}
    </View>
  );
}

function AttachmentStrip({
  items,
  onAdd,
  onRetry,
  onRemove,
}: {
  items: Attachment[];
  onAdd: (source: "camera" | "library") => void;
  onRetry: (item: Attachment) => void;
  onRemove: (item: Attachment) => void;
}) {
  const theme = useTheme();
  const t = useT("mobileBanking.form.attach");
  return (
    <View style={{ gap: theme.space["2"] }} testID="attachment-strip">
      <Text variant="label">{t("title")}</Text>
      {items.map((item) => (
        <View
          key={item.key}
          testID={`attachment-${item.status}`}
          style={{
            flexDirection: "row",
            alignItems: "center",
            gap: theme.space["2"],
            padding: theme.space["2"],
            borderRadius: theme.radius.lg,
            borderWidth: 1,
            borderColor: theme.colors.border.default,
            backgroundColor: theme.colors.surface.default,
          }}
        >
          <Text style={{ flex: 1 }} numberOfLines={1}>
            {item.file.name}
          </Text>
          <StatusChip
            tone={item.status === "done" ? "success" : item.status === "failed" ? "danger" : "info"}
            label={t(`status.${item.status}`)}
          />
          {item.status === "failed" ? (
            <IconButton
              icon="refresh"
              accessibilityLabel={t("retry", { name: item.file.name })}
              onPress={() => onRetry(item)}
            />
          ) : null}
          <IconButton
            icon="close"
            accessibilityLabel={t("remove", { name: item.file.name })}
            onPress={() => onRemove(item)}
          />
        </View>
      ))}
      <View style={{ flexDirection: "row", gap: theme.space["2"] }}>
        <Button
          testID="attach-camera"
          variant="secondary"
          icon="camera"
          label={t("camera")}
          onPress={() => onAdd("camera")}
          style={{ flex: 1 }}
        />
        <Button
          testID="attach-library"
          variant="secondary"
          icon="document"
          label={t("library")}
          onPress={() => onAdd("library")}
          style={{ flex: 1 }}
        />
      </View>
    </View>
  );
}

/** Route /spend-money (?account=<bank account id>). */
export function SpendMoneyScreen() {
  const { account } = useLocalSearchParams<{ account?: string }>();
  return <SpendReceiveScreen mode="spend" bankAccountId={account} />;
}

/** Route /receive-money (?account=<bank account id>). */
export function ReceiveMoneyScreen() {
  const { account } = useLocalSearchParams<{ account?: string }>();
  return <SpendReceiveScreen mode="receive" bankAccountId={account} />;
}
