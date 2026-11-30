"use client";

import { forwardRef } from "react";

import { Combobox, type ComboboxOption, type ComboboxProps } from "../primitives/Combobox";

/** A catalog item as the pickers take it (H-01-T20). */
export interface PickerItem {
  id: string;
  code: string;
  name: string;
  type: "tracked" | "untracked" | "service";
  sku?: string | null;
  barcode?: string | null;
}

export interface ItemPickerProps extends Omit<
  ComboboxProps,
  "options" | "value" | "onChange" | "filter"
> {
  items: readonly PickerItem[];
  value: string | null;
  onChange: (itemId: string | null, item: PickerItem | null) => void;
  /** Type badges (i18n): { tracked: "Tracked", untracked: "Goods", service: "Service" }. */
  typeLabels: Record<PickerItem["type"], string>;
}

/**
 * Item picker of the document lines (H-01-T20): searchable by code, name, SKU or barcode
 * ("CH-100", "chair", a scanned EAN), each option with its type badge.
 */
export const ItemPicker = forwardRef<HTMLInputElement, ItemPickerProps>(function ItemPicker(
  { items, value, onChange, typeLabels, ...props },
  ref,
) {
  const options: ComboboxOption[] = items.map((item) => ({
    value: item.id,
    label: `${item.code} ${item.name}`,
    keywords: [item.sku, item.barcode].filter(Boolean).join(" "),
    badge: { label: typeLabels[item.type], tone: item.type === "tracked" ? "info" : "neutral" },
  }));
  return (
    <Combobox
      ref={ref}
      {...props}
      options={options}
      value={value}
      onChange={(id) => onChange(id, items.find((item) => item.id === id) ?? null)}
    />
  );
});
