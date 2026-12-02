"use client";

/**
 * CCA class picker (I-01-T18): a searchable list of the Schedule II classes **in force on the
 * asset's in-service date** — loaded with `GET cca-classes?on=<date>` and checked again here, so
 * a class that ended (Class 53 on 31 Dec 2025) is never offered for a later date, and a class
 * version changes with the date (Class 10.1's yearly cost limit). Each option shows the class
 * number and description with its rate as a badge ("Class 8 — furniture, fixtures, most
 * equipment" · 20 %) and the rule underneath ("20 % declining balance", with the cost limit when
 * the class has one). Typing a number ("8", "10") finds the class by number, words search the
 * description. The chosen class's full label shows under the field.
 */
import { Combobox, formatDate, formatMoney, type AppLocale, type ComboboxOption } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { assetsApi, type CCAClass } from "./api";
import { ccm } from "./formMessages";

export interface CCAClassPickerProps {
  org: string;
  label: string;
  /** The chosen class number ("8", "10.1"), "" for none. */
  value: string;
  /** The in-service date: only the versions in force then are offered (today when empty). */
  on?: string;
  onChange: (chosen: CCAClass | null) => void;
  error?: string;
  disabled?: boolean;
}

/** Is the class version in force on ``day`` (ISO dates compare as text)? */
export function inForce(cca: CCAClass, day: string): boolean {
  return cca.effective_from <= day && (cca.effective_to === null || day <= cca.effective_to);
}

const NUMBER = /^(class\s*)?([0-9]{1,2}(\.[0-9]{0,2})?)$/i;

/** "8" → Class 8 (not 18 or a description with an 8); "10" → 10 and 10.1; words → description. */
export function classFilter(option: ComboboxOption, query: string): boolean {
  const text = query.trim();
  if (!text) return true;
  const number = NUMBER.exec(text)?.[2];
  const classNo = option.keywords ?? "";
  if (number !== undefined)
    return number.includes(".")
      ? classNo.startsWith(number)
      : classNo === number || classNo.startsWith(`${number}.`);
  const haystack = option.label.toLowerCase();
  return text
    .toLowerCase()
    .split(/\s+/)
    .every((word) => haystack.includes(word));
}

export function CCAClassPicker({
  org,
  label,
  value,
  on,
  onChange,
  error,
  disabled,
}: CCAClassPickerProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const id = useId();
  const [classes, setClasses] = useState<CCAClass[]>([]);
  const [loading, setLoading] = useState(true);
  const day = on || new Date().toISOString().slice(0, 10);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    void assetsApi.ccaClasses(org, { on: day }).then((result) => {
      if (cancelled) return;
      setLoading(false);
      if (result.status === 200 && Array.isArray(result.body?.results))
        setClasses(result.body.results);
    });
    return () => {
      cancelled = true;
    };
  }, [org, day]);

  const offered = useMemo(() => classes.filter((c) => inForce(c, day)), [classes, day]);
  const options = useMemo<ComboboxOption[]>(
    () =>
      offered.map((c) => ({
        value: c.class_no,
        label: fm(ccm.option, { classNo: c.class_no, description: c.description }),
        description: c.cost_cap
          ? fm(ccm.costCap, {
              rateLabel: c.rate_label,
              cap: formatMoney(c.cost_cap, { locale }),
            })
          : c.rate_label,
        keywords: c.class_no,
        badge: {
          label: c.rate ? fm(ccm.rateBadge, { rate: Number(c.rate).toString() }) : fm(ccm.slBadge),
          tone: "info" as const,
        },
      })),
    [offered, fm, locale],
  );
  const chosen = offered.find((c) => c.class_no === value) ?? null;
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;

  return (
    <div className="flex flex-col gap-1 text-sm" data-cca-picker="">
      <label htmlFor={`${id}-input`} className="font-semibold text-fg">
        {label}
      </label>
      <Combobox
        id={`${id}-input`}
        options={options}
        value={value || null}
        onChange={(next) => onChange(offered.find((c) => c.class_no === next) ?? null)}
        filter={classFilter}
        emptyMessage={fm(ccm.empty)}
        loading={loading}
        loadingMessage={fm(ccm.loading)}
        placeholder={fm(ccm.placeholder)}
        invalid={Boolean(error)}
        disabled={disabled}
        aria-describedby={error ? `${hintId} ${errorId}` : hintId}
      />
      <span id={hintId} className="text-xs text-fg-muted">
        {chosen
          ? fm(ccm.chosen, { label: chosen.label })
          : fm(ccm.onDate, { date: formatDate(day, { locale }) })}
      </span>
      {error ? (
        <span id={errorId} className="text-xs text-fg-danger">
          {error}
        </span>
      ) : null}
    </div>
  );
}
