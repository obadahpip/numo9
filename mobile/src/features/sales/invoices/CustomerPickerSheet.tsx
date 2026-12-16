// Y-02-T16: the invoice editor's customer picker — search the organisation's customers (server
// search: name with or without accents, number, email, BN) or create one with the three fields
// an invoice needs: name, email (where the invoice is sent) and province (the place of supply,
// G-02: an Ontario customer is charged HST 13 %).
import { useState } from "react";
import { View } from "react-native";

import { ApiError, ValidationError } from "@/api";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { useApi } from "@/shell/api";
import {
  Button,
  ListRow,
  Picker,
  SearchField,
  Sheet,
  SkeletonList,
  Text,
  TextField,
  useTheme,
} from "@/ui";

import { createCustomer, toChoice, useCustomerSearch, type CustomerChoice } from "./editorApi";

export const PROVINCES = [
  "AB",
  "BC",
  "MB",
  "NB",
  "NL",
  "NS",
  "NT",
  "NU",
  "ON",
  "PE",
  "QC",
  "SK",
  "YT",
] as const;

export function CustomerPickerSheet({
  visible,
  orgId,
  onClose,
  onPick,
}: {
  visible: boolean;
  orgId: string | null;
  onClose: () => void;
  onPick: (customer: CustomerChoice) => void;
}) {
  const t = useT("mobileInvoices.customerPicker");
  const [creating, setCreating] = useState(false);
  const close = () => {
    setCreating(false);
    onClose();
  };
  return (
    <Sheet
      testID="customer-picker"
      visible={visible}
      onClose={close}
      title={creating ? t("newTitle") : t("title")}
    >
      {creating ? (
        <NewCustomerForm
          orgId={orgId}
          onCancel={() => setCreating(false)}
          onCreated={(customer) => {
            setCreating(false);
            onPick(customer);
          }}
        />
      ) : (
        <CustomerSearch orgId={orgId} onPick={onPick} onCreate={() => setCreating(true)} />
      )}
    </Sheet>
  );
}

function CustomerSearch({
  orgId,
  onPick,
  onCreate,
}: {
  orgId: string | null;
  onPick: (customer: CustomerChoice) => void;
  onCreate: () => void;
}) {
  const theme = useTheme();
  const t = useT("mobileInvoices.customerPicker");
  const tProvince = useT("mobileInvoices.province");
  const [query, setQuery] = useState("");
  const search = useCustomerSearch(orgId, query.trim());
  const rows = search.data ?? [];
  return (
    <View style={{ gap: theme.space["3"] }}>
      <SearchField
        testID="customer-search"
        label={t("search")}
        placeholder={t("search")}
        value={query}
        onChangeText={setQuery}
      />
      <Button
        testID="customer-new"
        variant="secondary"
        icon="plus"
        label={t("create")}
        onPress={onCreate}
      />
      {search.isPending ? (
        <SkeletonList rows={3} />
      ) : search.isError && rows.length === 0 ? (
        <Text tone="danger" testID="customer-search-error">
          {search.error instanceof ApiError ? search.error.message : t("failed")}
        </Text>
      ) : rows.length === 0 ? (
        <Text tone="muted" testID="customer-search-empty">
          {query.trim() ? t("noResults", { query: query.trim() }) : t("empty")}
        </Text>
      ) : (
        rows.map((row) => (
          <ListRow
            key={row.id}
            testID={`customer-option-${row.id}`}
            title={row.display_name}
            subtitle={[row.email, row.province ? tProvince("name", { code: row.province }) : ""]
              .filter(Boolean)
              .join(" · ")}
            accessibilityHint={t("pickHint")}
            onPress={() => onPick(toChoice(row))}
          />
        ))
      )}
    </View>
  );
}

function NewCustomerForm({
  orgId,
  onCancel,
  onCreated,
}: {
  orgId: string | null;
  onCancel: () => void;
  onCreated: (customer: CustomerChoice) => void;
}) {
  const theme = useTheme();
  const t = useT("mobileInvoices.customerPicker");
  const tProvince = useT("mobileInvoices.province");
  const api = useApi();
  const online = useOnlineAction();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [province, setProvince] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);

  const submit = online.guard(() => {
    const found: Record<string, string> = {};
    if (!name.trim()) found.name = t("nameRequired");
    if (email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()))
      found.email = t("emailInvalid");
    if (!province) found.province = t("provinceRequired");
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length || !orgId || !province) return;
    setSaving(true);
    void createCustomer(api, orgId, { name, email, province })
      .then((made) => onCreated({ ...toChoice(made), province: made.province || province }))
      .catch((error: unknown) => {
        if (error instanceof ValidationError) {
          const fields = error.fieldErrors;
          const next: Record<string, string> = {};
          const nameError = fields.display_name?.[0];
          if (nameError) next.name = nameError;
          const emailError = Object.entries(fields).find(([key]) => key.includes("email"))?.[1][0];
          if (emailError) next.email = emailError;
          setErrors(next);
          if (!Object.keys(next).length) setFormError(error.message);
        } else {
          setFormError(error instanceof ApiError ? error.message : t("failed"));
        }
      })
      .finally(() => setSaving(false));
  });

  return (
    <View style={{ gap: theme.space["3"] }} testID="customer-new-form">
      <TextField
        testID="customer-new-name"
        label={t("name")}
        value={name}
        onChangeText={setName}
        error={errors.name ?? null}
        autoCapitalize="words"
      />
      <TextField
        testID="customer-new-email"
        label={t("email")}
        hint={t("emailHint")}
        value={email}
        onChangeText={setEmail}
        error={errors.email ?? null}
        keyboardType="email-address"
        autoCapitalize="none"
        autoComplete="email"
        optional
      />
      <Picker
        testID="customer-new-province"
        label={t("province")}
        hint={t("provinceHint")}
        placeholder={t("provincePlaceholder")}
        options={PROVINCES.map((code) => ({
          value: code,
          label: tProvince("name", { code }),
          keywords: [code],
        }))}
        value={province}
        onChange={setProvince}
        error={errors.province ?? null}
      />
      {formError ? (
        <Text tone="danger" testID="customer-new-error" accessibilityRole="alert">
          {formError}
        </Text>
      ) : null}
      <Button
        testID="customer-new-save"
        label={t("save")}
        loading={saving}
        disabledReason={online.disabledReason}
        onPress={submit}
      />
      <Button variant="ghost" label={t("back")} onPress={onCancel} disabled={saving} />
    </View>
  );
}
