"use client";

/** Barcode field of the item editor (H-01-T17): manual entry; the scanner arrives with T18. */
import { Input } from "@numo9/ui";

export interface BarcodeFieldProps {
  org: string;
  id: string;
  label: string;
  value: string;
  onChange: (barcode: string) => void;
  error?: string;
  /** The item being edited (left out of the duplicate check). */
  exclude?: string;
  /** Open the scanner on arrival. */
  autoScan?: boolean;
}

export function BarcodeField({ id, label, value, onChange, error }: Readonly<BarcodeFieldProps>) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-semibold text-fg">
        {label}
      </label>
      <Input
        id={id}
        value={value}
        inputMode="numeric"
        autoComplete="off"
        aria-invalid={error ? true : undefined}
        onChange={(event) => onChange(event.target.value.replace(/\s+/g, ""))}
      />
      {error ? (
        <p className="text-sm text-fg-danger" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
