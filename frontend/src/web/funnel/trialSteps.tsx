"use client";

import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";
import { money } from "@/packages/money";

import type { CataloguePackage } from "../catalogue/types";
import { SelectInput, TextInput } from "./fields";
import { funnelMessages as m } from "./messages";
import { PROVINCES } from "./provinces";
import {
  accountStep,
  SignupFunnel,
  type FunnelConfig,
  type FunnelValues,
  type StepProps,
} from "./SignupFunnel";
import { savePendingSubscription } from "./subscribeIntent";
import { trialMessages as t } from "./trialMessages";

/** Client-side BN check (the server decides): nine digits, Luhn-style check digit, RT0001 suffix ok. */
export function bnLooksValid(value: string): boolean {
  const compact = value.replace(/[\s.-]/g, "").toUpperCase();
  const match = /^(\d{9})(?:R[A-Z]\d{4})?$/.exec(compact);
  if (!match) return false;
  const digits = match[1]!.split("").map(Number);
  const sum = digits.reduce((total, digit, i) => {
    if (i % 2 === 0) return total + digit;
    const doubled = digit * 2;
    return total + (doubled > 9 ? doubled - 9 : doubled);
  }, 0);
  return sum % 10 === 0;
}

function BusinessFields({ values, set, errors }: StepProps) {
  const fm = useFormatMessage();
  return (
    <>
      <TextInput
        id="organisationName"
        label={fm(t.businessName)}
        hint={fm(t.businessHint)}
        value={values.organisationName}
        onChange={(v) => set("organisationName", v)}
        error={errors.organisationName}
        autoComplete="organization"
      />
      <SelectInput
        id="province"
        label={fm(m.province)}
        placeholder={fm(m.provincePlaceholder)}
        value={values.province}
        onChange={(v) => set("province", v)}
        error={errors.province}
        options={PROVINCES.map((p) => ({ value: p.code, label: fm(p.name) }))}
      />
      <TextInput
        id="businessNumber"
        label={fm(t.bn)}
        hint={fm(t.bnHint)}
        optional
        inputMode="numeric"
        value={values.businessNumber}
        onChange={(v) => set("businessNumber", v)}
        error={errors.businessNumber}
      />
    </>
  );
}

function PackageFields({
  values,
  set,
  errors,
  packages,
  locale,
}: StepProps & { packages: CataloguePackage[]; locale: AppLocale }) {
  const fm = useFormatMessage();
  if (packages.length === 0) return <p>{fm(t.noPackages)}</p>;
  const hasYear = packages.some((p) => p.prices.year);
  const hasMonth = packages.some((p) => p.prices.month);
  const option = (checked: boolean) =>
    `n9-press flex min-h-13 cursor-pointer gap-3 rounded-2xl border-2 p-4 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-web-focus ${checked ? "border-web-text bg-tone-tint" : "border-web-rule hover:border-tone-deep"}`;
  return (
    <>
      {hasYear && hasMonth ? (
        <fieldset>
          <legend className="font-semibold">{fm(t.interval)}</legend>
          <div className="mt-2 flex gap-2">
            {(["month", "year"] as const).map((interval) => (
              <label
                key={interval}
                className={`${option(values.interval === interval)} flex-1 items-center justify-center`}
              >
                <input
                  type="radio"
                  name="interval"
                  className="sr-only"
                  checked={values.interval === interval}
                  onChange={() => set("interval", interval)}
                />
                {fm(interval === "month" ? t.monthly : t.yearly)}
              </label>
            ))}
          </div>
        </fieldset>
      ) : null}
      <fieldset aria-describedby={errors.package ? "package-error" : undefined}>
        <legend className="font-semibold">{fm(t.packageLegend)}</legend>
        <div className="mt-2 grid gap-2" id="package">
          {packages.map((pkg) => {
            const price = pkg.prices[values.interval] ?? pkg.prices.month ?? pkg.prices.year;
            const unit = pkg.prices[values.interval]
              ? values.interval
              : pkg.prices.month
                ? "month"
                : "year";
            return (
              <label key={pkg.code} className={option(values.package === pkg.code)}>
                <input
                  type="radio"
                  name="package"
                  value={pkg.code}
                  checked={values.package === pkg.code}
                  onChange={() => set("package", pkg.code)}
                  className="mt-1 size-4 accent-[var(--n9-web-color-ink)]"
                />
                <span>
                  <span className="block font-bold">{pkg.name}</span>
                  {price ? (
                    <span className="block text-sm text-web-text-muted">
                      {fm(unit === "month" ? t.perMonth : t.perYear, {
                        price: money(price.amount_cents, locale),
                      })}
                    </span>
                  ) : null}
                  <span className="block text-sm text-web-text-muted">
                    {pkg.products.map((p) => p.name).join(" · ")}
                  </span>
                </span>
              </label>
            );
          })}
          <label className={option(values.package === "")}>
            <input
              type="radio"
              name="package"
              value=""
              checked={values.package === ""}
              onChange={() => set("package", "")}
              className="mt-1 size-4 accent-[var(--n9-web-color-ink)]"
            />
            <span>
              <span className="block font-bold">{fm(t.packageLater)}</span>
              <span className="block text-sm text-web-text-muted">{fm(t.packageLaterBody)}</span>
            </span>
          </label>
        </div>
        {errors.package ? (
          <p id="package-error" className="mt-1 text-sm font-semibold text-fg-danger">
            {errors.package}
          </p>
        ) : null}
      </fieldset>
    </>
  );
}

/**
 * Organisation trial funnel (Q-01-T16): (1) your account → (2) your business: name, province, BN
 * (optional, one trial per BN, U-05) → (3) package (live catalogue, pre-selected from the pricing
 * page) — sends the sign-up (path "organisation": a trial organisation) → check your email.
 * With `subscribe` (pricing "Subscribe now", Q-01-T17) the chosen package is remembered for
 * Stripe Checkout after the first sign-in.
 */
export function trialFunnel(
  packages: CataloguePackage[],
  locale: AppLocale,
  subscribe: boolean,
): FunnelConfig {
  return {
    path: "organisation",
    steps: [
      accountStep(m.accountTitleTrial),
      {
        id: "business",
        label: m.stepBusiness,
        title: t.businessTitle,
        fields: ["organisationName", "province", "businessNumber"],
        validate: (values, fm) => ({
          ...(values.organisationName.trim() ? {} : { organisationName: fm(t.businessRequired) }),
          ...(values.province ? {} : { province: fm(m.provinceRequired) }),
          ...(values.businessNumber.trim() && !bnLooksValid(values.businessNumber)
            ? { businessNumber: fm(t.bnInvalid) }
            : {}),
        }),
        render: (props) => <BusinessFields {...props} />,
      },
      {
        id: "package",
        label: m.stepPackage,
        title: t.packageTitle,
        fields: ["package", "interval"],
        validate: () => ({}),
        render: (props) => <PackageFields {...props} packages={packages} locale={locale} />,
        submit: subscribe ? t.subscribeSubmit : t.startTrial,
        note: t.packageNote,
      },
    ],
    sentNext: subscribe ? t.sentNextSubscribe : m.sentNextTrial,
    body: (values: FunnelValues) => ({
      organisation_name: values.organisationName.trim(),
      province: values.province,
      ...(values.businessNumber.trim() ? { business_number: values.businessNumber.trim() } : {}),
      ...(values.package ? { package: values.package, interval: values.interval } : {}),
    }),
    params: {
      name: "name",
      email: "email",
      password: "password",
      password1: "password",
      organisation_name: "organisationName",
      province: "province",
      business_number: "businessNumber",
      package: "package",
      interval: "interval",
    },
  };
}

/** Client entry of the trial funnel page. */
export function TrialFunnel({
  packages,
  locale,
  initialPackage,
  initialInterval,
  subscribe,
}: {
  packages: CataloguePackage[];
  locale: AppLocale;
  initialPackage: string;
  initialInterval: "month" | "year";
  subscribe: boolean;
}) {
  const known = packages.some((p) => p.code === initialPackage) ? initialPackage : "";
  return (
    <SignupFunnel
      config={trialFunnel(packages, locale, subscribe)}
      locale={locale}
      initial={{ package: known, interval: initialInterval }}
      onSent={(values) => {
        if (subscribe && values.package) savePendingSubscription(values.package, values.interval);
      }}
    />
  );
}
