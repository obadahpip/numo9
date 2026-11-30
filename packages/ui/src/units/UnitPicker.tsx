"use client";

import type { SelectHTMLAttributes } from "react";

import { cn } from "../primitives/cn";
import type { PickerUnit } from "./quantity";

export interface UnitPickerProps extends Omit<
  SelectHTMLAttributes<HTMLSelectElement>,
  "value" | "onChange"
> {
  units: readonly PickerUnit[];
  value: string | null;
  onChange: (unitId: string | null, unit: PickerUnit | null) => void;
  /**
   * A note per unit id shown in its option: the conversion for the line's item
   * ("1 box = 12 ea") or "base unit".
   */
  notes?: Readonly<Record<string, string>>;
  /** Units without a path to the item's base unit: listed, disabled, with `unavailableLabel`. */
  unavailable?: ReadonlySet<string>;
  unavailableLabel?: string;
  /** The empty choice ("—"): the item's default unit applies. */
  emptyLabel?: string;
}

/**
 * Unit picker (H-02-T13): the units a line can be entered in, next to the quantity. Each option
 * is the code and name, with the item's conversion when there is one; units with no conversion
 * to the item's base unit stay listed but disabled ("no conversion"), so the person sees why.
 */
export function UnitPicker({
  units,
  value,
  onChange,
  notes = {},
  unavailable,
  unavailableLabel = "",
  emptyLabel = "—",
  className,
  ...props
}: UnitPickerProps) {
  return (
    <select
      {...props}
      value={value ?? ""}
      onChange={(event) => {
        const unit = units.find((u) => u.id === event.target.value) ?? null;
        onChange(unit?.id ?? null, unit);
      }}
      className={cn(
        "min-h-10 w-full rounded-sm border border-transparent bg-transparent px-1 text-sm text-fg hover:border-border focus:border-border-strong focus:bg-surface aria-invalid:border-border-danger",
        className,
      )}
    >
      <option value="">{emptyLabel}</option>
      {units.map((unit) => {
        const off = unavailable?.has(unit.id) ?? false;
        const note = off ? unavailableLabel : notes[unit.id];
        return (
          <option key={unit.id} value={unit.id} disabled={off && unit.id !== value}>
            {note ? `${unit.code} — ${note}` : `${unit.code} — ${unit.name}`}
          </option>
        );
      })}
    </select>
  );
}
