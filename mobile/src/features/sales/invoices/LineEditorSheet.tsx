// Y-02-T16: the invoice line editor sheet — item search (the catalogue's sold items; picking one
// asks the price resolver for its description, revenue account and price — the customer's price
// first), description, quantity, unit price and a line discount (none / % / $). The amount and
// the tax are never computed here: the editor shows the server's preview (calculate).
import { useState } from "react";
import { View } from "react-native";

import { ApiError, GatedError } from "@/api";
import { useT } from "@/i18n";
import { useApi } from "@/shell/api";
import {
  Button,
  ListRow,
  SearchField,
  SegmentedFilter,
  Sheet,
  Text,
  TextField,
  useTheme,
} from "@/ui";

import {
  decimalText,
  resolveItem,
  useItemSearch,
  type DiscountType,
  type DraftLine,
} from "./editorApi";

export function LineEditorSheet({
  visible,
  orgId,
  line,
  isNew,
  customerId,
  date,
  currency,
  onClose,
  onSave,
  onRemove,
}: {
  visible: boolean;
  orgId: string | null;
  line: DraftLine | null;
  isNew: boolean;
  customerId: string | null;
  date: string;
  currency: string;
  onClose: () => void;
  onSave: (line: DraftLine) => void;
  onRemove: () => void;
}) {
  const t = useT("mobileInvoices.line");
  return (
    <Sheet
      testID="line-editor"
      visible={visible && !!line}
      onClose={onClose}
      title={isNew ? t("addTitle") : t("editTitle")}
    >
      {line ? (
        <LineForm
          key={line.key}
          orgId={orgId}
          initial={line}
          isNew={isNew}
          customerId={customerId}
          date={date}
          currency={currency}
          onSave={onSave}
          onRemove={onRemove}
        />
      ) : null}
    </Sheet>
  );
}

function LineForm({
  orgId,
  initial,
  isNew,
  customerId,
  date,
  currency,
  onSave,
  onRemove,
}: {
  orgId: string | null;
  initial: DraftLine;
  isNew: boolean;
  customerId: string | null;
  date: string;
  currency: string;
  onSave: (line: DraftLine) => void;
  onRemove: () => void;
}) {
  const theme = useTheme();
  const t = useT("mobileInvoices.line");
  const api = useApi();
  const [line, setLine] = useState<DraftLine>(initial);
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [picking, setPicking] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const items = useItemSearch(orgId, query.trim(), searching);
  const set = (patch: Partial<DraftLine>) => setLine((current) => ({ ...current, ...patch }));

  const pick = (id: string, name: string) => {
    if (!orgId) return;
    setPicking(id);
    void resolveItem(api, orgId, { item: id, contact: customerId, date })
      .then((answer) => {
        setLine((current) => ({
          ...current,
          item: { id, name: answer.item?.name ?? name },
          description: answer.description || current.description || name,
          account: answer.account?.id ?? current.account,
          unitPrice:
            answer.price?.price !== null && answer.price?.price !== undefined
              ? answer.price.price
              : current.unitPrice,
          // The tax follows the item through the resolver (G-02) again.
          taxCode: null,
          taxOverridden: false,
        }));
        setSearching(false);
        setQuery("");
      })
      .catch(() => {
        set({ item: { id, name }, description: line.description || name });
        setSearching(false);
      })
      .finally(() => setPicking(null));
  };

  const save = () => {
    const found: Record<string, string> = {};
    if (!line.description.trim() && !line.item) found.description = t("descriptionRequired");
    const quantity = decimalText(line.quantity);
    if (!quantity || Number(quantity) <= 0) found.quantity = t("quantityInvalid");
    if (!decimalText(line.unitPrice)) found.unitPrice = t("priceInvalid");
    if (line.discountType !== "none" && !decimalText(line.discountValue))
      found.discount = t("discountInvalid");
    setErrors(found);
    if (Object.keys(found).length) return;
    onSave({
      ...line,
      quantity,
      unitPrice: decimalText(line.unitPrice),
      discountValue: line.discountType === "none" ? "0" : decimalText(line.discountValue),
    });
  };

  const itemRows = items.data ?? [];
  const gated = items.error instanceof GatedError;
  return (
    <View style={{ gap: theme.space["3"] }} testID="line-form">
      {searching ? (
        <View style={{ gap: theme.space["2"] }}>
          <SearchField
            testID="line-item-search"
            label={t("itemSearch")}
            placeholder={t("itemSearch")}
            value={query}
            onChangeText={setQuery}
          />
          {items.isPending ? (
            <Text tone="muted">{t("itemsLoading")}</Text>
          ) : items.isError ? (
            <Text tone="muted" testID="line-items-error">
              {gated
                ? t("itemsGated")
                : items.error instanceof ApiError
                  ? items.error.message
                  : t("itemsFailed")}
            </Text>
          ) : itemRows.length === 0 ? (
            <Text tone="muted" testID="line-items-empty">
              {t("itemsEmpty")}
            </Text>
          ) : (
            itemRows.map((item) => (
              <ListRow
                key={item.id}
                testID={`line-item-${item.id}`}
                title={item.name}
                subtitle={item.code}
                disabled={picking !== null}
                onPress={() => pick(item.id, item.name)}
              />
            ))
          )}
          <Button variant="ghost" label={t("itemCancel")} onPress={() => setSearching(false)} />
        </View>
      ) : (
        <ListRow
          testID="line-item"
          title={line.item?.name ?? t("noItem")}
          subtitle={t("itemHint")}
          leadingIcon="search"
          accessibilityHint={t("itemHint")}
          onPress={() => setSearching(true)}
        />
      )}
      <TextField
        testID="line-description"
        label={t("description")}
        value={line.description}
        onChangeText={(description) => set({ description })}
        error={errors.description ?? null}
      />
      <View style={{ flexDirection: theme.largeText ? "column" : "row", gap: theme.space["3"] }}>
        <View style={{ flex: 1 }}>
          <TextField
            testID="line-quantity"
            label={t("quantity")}
            value={line.quantity}
            onChangeText={(quantity) => set({ quantity })}
            keyboardType="decimal-pad"
            error={errors.quantity ?? null}
          />
        </View>
        <View style={{ flex: 1 }}>
          <TextField
            testID="line-price"
            label={t("unitPrice", { currency })}
            value={line.unitPrice}
            onChangeText={(unitPrice) => set({ unitPrice })}
            keyboardType="decimal-pad"
            error={errors.unitPrice ?? null}
          />
        </View>
      </View>
      <View style={{ gap: theme.space["2"] }}>
        <Text variant="label">{t("discount")}</Text>
        <SegmentedFilter<DiscountType>
          testID="line-discount-type"
          accessibilityLabel={t("discount")}
          options={[
            { value: "none", label: t("discountType", { type: "none" }) },
            { value: "percent", label: t("discountType", { type: "percent" }) },
            { value: "amount", label: t("discountType", { type: "amount" }) },
          ]}
          value={line.discountType}
          onChange={(discountType) => set({ discountType })}
        />
        {line.discountType !== "none" ? (
          <TextField
            testID="line-discount"
            label={t("discountValue", { type: line.discountType })}
            value={line.discountValue === "0" ? "" : line.discountValue}
            onChangeText={(discountValue) => set({ discountValue })}
            keyboardType="decimal-pad"
            error={errors.discount ?? null}
          />
        ) : null}
      </View>
      <Button testID="line-save" label={isNew ? t("add") : t("save")} onPress={save} />
      {!isNew ? (
        <Button testID="line-remove" variant="destructive" label={t("remove")} onPress={onRemove} />
      ) : null}
    </View>
  );
}
