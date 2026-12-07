"use client";

import { forwardRef, useEffect, useState } from "react";

import type { AppLocale } from "../format/locale";
import { parseAmount, type AmountReadings } from "../format/parse";
import { Input, type InputProps } from "../primitives/Input";

export interface CurrencyInputProps extends Omit<
  InputProps,
  "value" | "onChange" | "defaultValue" | "prefix" | "suffix" | "numeric"
> {
  /** Decimal string ("1234.50") or null when empty. */
  value: string | null;
  onChange: (value: string | null) => void;
  locale: AppLocale;
  /** ISO code shown after the amount; default CAD. */
  currency?: string;
  /** Shown under the input when the text isn't an amount. */
  unreadableMessage: string;
  /**
   * Hint for an amount that reads two ways (`1,234` in French: 1 234 or 1,234 — X-01-T08), given
   * both readings formatted for the locale (`decimal` is null when it has too many decimals).
   * Without it the field shows `unreadableMessage`. Nothing is ever guessed.
   */
  ambiguousMessage?: (readings: { thousands: string; decimal: string | null }) => string;
  fractionDigits?: number;
}

function readings(found: AmountReadings, locale: AppLocale, fractionDigits: number) {
  const decimals = found.decimal?.split(".")[1]?.replace(/0+$/, "").length ?? 0;
  return {
    thousands: display(found.thousands, locale, fractionDigits),
    decimal: found.decimal === null ? null : display(found.decimal, locale, Math.max(decimals, 1)),
  };
}

function display(value: string | null, locale: AppLocale, fractionDigits: number): string {
  if (value === null) return "";
  return new Intl.NumberFormat(locale === "fr-CA" ? "fr-CA" : "en-CA", {
    minimumFractionDigits: fractionDigits,
    maximumFractionDigits: fractionDigits,
  }).format(value as unknown as number);
}

/**
 * Money input (A-10-T09) — the design system's AmountInput: accepts forgiving amounts in both
 * conventions (`1 234,56`, `1234,56`, `1,234.56`, `1234.56`, `$1 234,50`, `(12)`), shows them
 * formatted for the locale after leaving the field, right-aligned with the currency code. The
 * value is a decimal string — never a float. An input that reads two ways (`1,234` in French) is
 * not accepted: the field shows both readings (X-01-T08, `parseAmount`).
 */
export const CurrencyInput = forwardRef<HTMLInputElement, CurrencyInputProps>(
  function CurrencyInput(
    {
      value,
      onChange,
      locale,
      currency = "CAD",
      unreadableMessage,
      ambiguousMessage,
      fractionDigits = 2,
      id,
      onBlur,
      ...props
    },
    ref,
  ) {
    const [text, setText] = useState(() => display(value, locale, fractionDigits));
    const [unreadable, setUnreadable] = useState(false);
    const [hint, setHint] = useState<string | null>(null);

    useEffect(() => {
      setText(display(value, locale, fractionDigits));
      setUnreadable(false);
      setHint(null);
    }, [value, locale, fractionDigits]);

    const commit = () => {
      setHint(null);
      if (!text.trim()) {
        setUnreadable(false);
        if (value !== null) onChange(null);
        return;
      }
      const { value: parsed, ambiguous } = parseAmount(text, { locale, fractionDigits });
      if (parsed === null) {
        setUnreadable(true);
        if (ambiguous && ambiguousMessage) {
          setHint(ambiguousMessage(readings(ambiguous, locale, fractionDigits)));
        }
        return;
      }
      setUnreadable(false);
      if (parsed === value) setText(display(value, locale, fractionDigits));
      else onChange(parsed);
    };

    const messageId = id ? `${id}-unreadable` : undefined;
    return (
      <div className="grid gap-1">
        <Input
          ref={ref}
          id={id}
          {...props}
          numeric
          inputMode="decimal"
          autoComplete="off"
          suffix={currency}
          value={text}
          invalid={props.invalid || unreadable}
          aria-describedby={
            [props["aria-describedby"], unreadable ? messageId : null].filter(Boolean).join(" ") ||
            undefined
          }
          onChange={(event) => setText(event.target.value)}
          onBlur={(event) => {
            commit();
            onBlur?.(event);
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter") commit();
            props.onKeyDown?.(event);
          }}
        />
        {unreadable ? (
          <p
            id={messageId}
            role={hint ? "status" : undefined}
            className="text-sm font-medium text-fg-danger"
          >
            {hint ?? unreadableMessage}
          </p>
        ) : null}
      </div>
    );
  },
);

/** The design system's amount field (X-01-T08): CurrencyInput under its plan name. */
export const AmountInput = CurrencyInput;
export type AmountInputProps = CurrencyInputProps;
