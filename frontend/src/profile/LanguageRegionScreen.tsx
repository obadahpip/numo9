"use client";

/**
 * Profile › Language and region (X-01-T12): the interface language and the time format, with a
 * live preview of how amounts, dates and times look — the preview follows the choice at once,
 * before saving. Saving stores the choice on the profile (`PATCH /api/v1/me`): it follows the
 * person on every device and session, and emails, PDFs and API messages use it too.
 */
import * as fmt from "@numo9/i18n-format";
import { Button, ErrorState, LoadingRegion, RadioGroup, SkeletonText } from "@numo9/ui";
import { useRouter } from "next/navigation";
import { useEffect, useId, useState, useTransition } from "react";

import { apiRequest } from "@/auth/client";
import { defineMessages, useFormatMessage } from "@/i18n";
import { LANGUAGE_NAMES, ME_URL, writeLocaleCookie } from "@/i18n/LanguageSwitch";

const m = defineMessages({
  title: {
    id: "profile.language.title",
    defaultMessage: "Language and region",
    description: "Page heading (Profile › Language and region)",
  },
  intro: {
    id: "profile.language.intro",
    defaultMessage:
      "Choose the language of Numo9 and how times are shown. Your choice follows you on every device. Documents you send use each customer's or supplier's own language.",
    description: "Text under the heading",
  },
  language: {
    id: "profile.language.language",
    defaultMessage: "Language",
    description: "Radio group label: interface language",
  },
  timeFormat: {
    id: "profile.language.timeFormat",
    defaultMessage: "Time format",
    description: "Radio group label: 12-hour or 24-hour clock",
  },
  h12: {
    id: "profile.language.h12",
    defaultMessage: "12-hour (4:33 p.m.)",
    description: "Time format option",
  },
  h24: {
    id: "profile.language.h24",
    defaultMessage: "24-hour (16:33)",
    description: "Time format option",
  },
  preview: {
    id: "profile.language.preview",
    defaultMessage: "Preview",
    description: "Heading of the live format preview card",
  },
  previewAmount: {
    id: "profile.language.previewAmount",
    defaultMessage: "Amount",
    description: "Preview row label",
  },
  previewNegative: {
    id: "profile.language.previewNegative",
    defaultMessage: "Negative amount on reports",
    description: "Preview row label (accounting style in parentheses)",
  },
  previewDate: {
    id: "profile.language.previewDate",
    defaultMessage: "Date",
    description: "Preview row label",
  },
  previewLongDate: {
    id: "profile.language.previewLongDate",
    defaultMessage: "Date in letters and emails",
    description: "Preview row label",
  },
  previewTime: {
    id: "profile.language.previewTime",
    defaultMessage: "Time",
    description: "Preview row label",
  },
  previewPercent: {
    id: "profile.language.previewPercent",
    defaultMessage: "Rate",
    description: "Preview row label (a percentage, e.g. QST 9.975 %)",
  },
  save: { id: "profile.language.save", defaultMessage: "Save", description: "Save button" },
  saving: {
    id: "profile.language.saving",
    defaultMessage: "Saving…",
    description: "Save button while busy",
  },
  saved: {
    id: "profile.language.saved",
    defaultMessage: "Saved. Numo9 now uses your choice everywhere you sign in.",
    description: "Status after a successful save",
  },
  failed: {
    id: "profile.language.failed",
    defaultMessage: "Your choice couldn't be saved. Verify your connection and try again.",
    description: "Error after a failed save",
  },
  loadFailed: {
    id: "profile.language.loadFailed",
    defaultMessage: "Your language settings couldn't be loaded.",
    description: "Error state title",
  },
  retry: { id: "profile.language.retry", defaultMessage: "Try again", description: "Retry button" },
  loading: {
    id: "profile.language.loading",
    defaultMessage: "Loading your language settings",
    description: "Accessible name of the loading region",
  },
});

type Locale = "en-CA" | "fr-CA";
type TimeFormat = "12h" | "24h";

interface Me {
  locale: string;
  time_format: TimeFormat;
}

/** Fixed sample values: the same instant for everyone (21:33 UTC = 16:33 in Toronto). */
const SAMPLE_INSTANT = new Date(Date.UTC(2026, 10, 7, 21, 33));

export function previewRows(locale: Locale, timeFormat: TimeFormat) {
  return {
    amount: fmt.money("1234.56", locale),
    negative: fmt.money("-1234.56", locale, { accounting: true }),
    date: fmt.date("2026-11-07", locale),
    longDate: fmt.date("2026-11-07", locale, { style: "long" }),
    time: fmt.time(SAMPLE_INSTANT, locale, { timeFormat, timeZone: "America/Toronto" }),
    percent: fmt.percent("0.09975", locale, { maxFractionDigits: 3 }),
  };
}

function apiLocale(locale: string): Locale {
  return locale.toLowerCase().startsWith("fr") ? "fr-CA" : "en-CA";
}

export function LanguageRegionScreen() {
  const fm = useFormatMessage();
  const router = useRouter();
  const headingId = useId();
  const [, startTransition] = useTransition();
  const [state, setState] = useState<"loading" | "error" | "ready">("loading");
  const [saved, setSaved] = useState<Me | null>(null);
  const [locale, setLocale] = useState<Locale>("en-CA");
  const [timeFormat, setTimeFormat] = useState<TimeFormat>("12h");
  const [status, setStatus] = useState<"idle" | "saving" | "saved" | "failed">("idle");

  const load = async () => {
    setState("loading");
    const result = await apiRequest<Me>(ME_URL);
    if (result.status !== 200) {
      setState("error");
      return;
    }
    setSaved(result.body);
    setLocale(apiLocale(result.body.locale));
    setTimeFormat(result.body.time_format);
    setState("ready");
  };

  useEffect(() => {
    void load();
  }, []);

  const save = async () => {
    setStatus("saving");
    const result = await apiRequest<Me>(ME_URL, {
      method: "PATCH",
      body: { locale: locale.toLowerCase(), time_format: timeFormat },
    });
    if (result.status !== 200) {
      setStatus("failed");
      return;
    }
    setSaved(result.body);
    setStatus("saved");
    writeLocaleCookie(locale);
    startTransition(() => router.refresh());
  };

  const dirty =
    saved !== null && (apiLocale(saved.locale) !== locale || saved.time_format !== timeFormat);
  const rows = previewRows(locale, timeFormat);
  const preview: [string, string][] = [
    [fm(m.previewAmount), rows.amount],
    [fm(m.previewNegative), rows.negative],
    [fm(m.previewDate), rows.date],
    [fm(m.previewLongDate), rows.longDate],
    [fm(m.previewTime), rows.time],
    [fm(m.previewPercent), rows.percent],
  ];

  return (
    <main className="mx-auto grid max-w-3xl gap-6 p-6">
      <header className="grid gap-2">
        <h1 id={headingId} className="text-2xl font-semibold tracking-tight text-fg">
          {fm(m.title)}
        </h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro)}</p>
      </header>

      {state === "loading" ? (
        <LoadingRegion label={fm(m.loading)}>
          <SkeletonText lines={4} />
        </LoadingRegion>
      ) : state === "error" ? (
        <ErrorState title={fm(m.loadFailed)} retryLabel={fm(m.retry)} onRetry={() => void load()} />
      ) : (
        <div className="grid gap-6 md:grid-cols-2">
          <form
            className="grid content-start gap-5"
            aria-labelledby={headingId}
            onSubmit={(event) => {
              event.preventDefault();
              void save();
            }}
          >
            <fieldset className="grid gap-2">
              <legend className="font-medium">{fm(m.language)}</legend>
              <RadioGroup
                aria-label={fm(m.language)}
                value={locale}
                onValueChange={(value) => {
                  setLocale(value as Locale);
                  setStatus("idle");
                }}
                options={[
                  { value: "en-CA", label: <span lang="en-CA">{LANGUAGE_NAMES["en-CA"]}</span> },
                  { value: "fr-CA", label: <span lang="fr-CA">{LANGUAGE_NAMES["fr-CA"]}</span> },
                ]}
              />
            </fieldset>
            <fieldset className="grid gap-2">
              <legend className="font-medium">{fm(m.timeFormat)}</legend>
              <RadioGroup
                aria-label={fm(m.timeFormat)}
                value={timeFormat}
                onValueChange={(value) => {
                  setTimeFormat(value as TimeFormat);
                  setStatus("idle");
                }}
                options={[
                  { value: "12h", label: fm(m.h12) },
                  { value: "24h", label: fm(m.h24) },
                ]}
              />
            </fieldset>
            <div className="flex items-center gap-3">
              <Button type="submit" disabled={!dirty || status === "saving"}>
                {status === "saving" ? fm(m.saving) : fm(m.save)}
              </Button>
            </div>
            <p role="status" className="text-sm">
              {status === "saved" ? fm(m.saved) : null}
            </p>
            {status === "failed" ? (
              <p role="alert" className="text-sm font-medium text-fg-danger">
                {fm(m.failed)}
              </p>
            ) : null}
          </form>

          <section
            aria-labelledby={`${headingId}-preview`}
            className="grid content-start gap-3 rounded-lg border border-border p-4"
          >
            <h2 id={`${headingId}-preview`} className="font-semibold">
              {fm(m.preview)}
            </h2>
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
              {preview.map(([label, value]) => (
                <div key={label} className="contents">
                  <dt className="text-fg-muted">{label}</dt>
                  <dd lang={locale} className="text-end font-medium tabular-nums">
                    {value}
                  </dd>
                </div>
              ))}
            </dl>
          </section>
        </div>
      )}
    </main>
  );
}
