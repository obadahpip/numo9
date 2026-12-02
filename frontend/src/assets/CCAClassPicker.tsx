"use client";

/**
 * CCA class picker (I-01-T17 first version): the Schedule II classes in force on the asset's
 * in-service date (`GET cca-classes?on=`), each shown as its label ("Class 8 — furniture,
 * fixtures, most equipment · 20 % declining balance").
 */
import { useEffect, useId, useState } from "react";

import { assetsApi, type CCAClass } from "./api";

export interface CCAClassPickerProps {
  org: string;
  label: string;
  /** The chosen class number ("8", "10.1"), "" for none. */
  value: string;
  /** The in-service date: only the versions in force then are offered. */
  on?: string;
  onChange: (chosen: CCAClass | null) => void;
  error?: string;
}

export function CCAClassPicker({ org, label, value, on, onChange, error }: CCAClassPickerProps) {
  const id = useId();
  const [classes, setClasses] = useState<CCAClass[]>([]);
  useEffect(() => {
    let cancelled = false;
    void assetsApi.ccaClasses(org, { on }).then((result) => {
      if (!cancelled && result.status === 200 && Array.isArray(result.body?.results))
        setClasses(result.body.results);
    });
    return () => {
      cancelled = true;
    };
  }, [org, on]);
  return (
    <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
      {label}
      <select
        className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm font-normal"
        value={value}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(event) =>
          onChange(classes.find((c) => c.class_no === event.target.value) ?? null)
        }
      >
        <option value="" />
        {classes.map((c) => (
          <option key={c.id} value={c.class_no}>
            {c.label}
          </option>
        ))}
      </select>
      {error ? (
        <span id={`${id}-error`} className="text-xs font-normal text-fg-danger">
          {error}
        </span>
      ) : null}
    </label>
  );
}
