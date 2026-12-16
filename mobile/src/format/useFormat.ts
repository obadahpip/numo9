/**
 * useFormat (Y-01-T06): the formatters bound to the current language and the organisation's
 * time zone — `const f = useFormat(org.timeZone); f.money("1017.00")`.
 */
import { useMemo } from "react";

import { useLocale, type MobileLocale } from "@/i18n";

import {
  DEFAULT_TIME_ZONE,
  formatDate,
  formatDateTime,
  formatRelative,
  formatTime,
  type DateValue,
  type FormatDateOptions,
  type FormatTimeOptions,
  type RelativeOptions,
} from "./dates";
import { formatMoney, type FormatMoneyOptions, type MoneyValue } from "./money";
import { formatPercent, type FormatPercentOptions } from "./percent";
import { spokenMoney } from "./spoken";

export interface Formatters {
  locale: MobileLocale;
  timeZone: string;
  money: (value: MoneyValue, options?: FormatMoneyOptions) => string;
  spokenMoney: (
    value: MoneyValue,
    options?: { currency?: string; sign?: FormatMoneyOptions["sign"] },
  ) => string;
  date: (value: DateValue, options?: Omit<FormatDateOptions, "timeZone">) => string;
  time: (value: Date | string, options?: Omit<FormatTimeOptions, "timeZone">) => string;
  dateTime: (value: Date | string, options?: Omit<FormatTimeOptions, "timeZone">) => string;
  relative: (value: DateValue, options?: Omit<RelativeOptions, "timeZone">) => string;
  percent: (value: string | number, options?: FormatPercentOptions) => string;
}

export function makeFormatters(
  locale: MobileLocale,
  timeZone: string = DEFAULT_TIME_ZONE,
): Formatters {
  return {
    locale,
    timeZone,
    money: (value, options) => formatMoney(value, locale, options),
    spokenMoney: (value, options) => spokenMoney(value, locale, options),
    date: (value, options) => formatDate(value, locale, { ...options, timeZone }),
    time: (value, options) => formatTime(value, locale, { ...options, timeZone }),
    dateTime: (value, options) => formatDateTime(value, locale, { ...options, timeZone }),
    relative: (value, options) => formatRelative(value, locale, { ...options, timeZone }),
    percent: (value, options) => formatPercent(value, locale, options),
  };
}

export function useFormat(timeZone: string = DEFAULT_TIME_ZONE): Formatters {
  const locale = useLocale();
  return useMemo(() => makeFormatters(locale, timeZone), [locale, timeZone]);
}
