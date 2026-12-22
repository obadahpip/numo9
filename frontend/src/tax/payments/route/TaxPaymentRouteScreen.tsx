"use client";

/**
 * Settings ▸ Tax payment route (P-06-T15, ADR-0017): radio cards for the route — a payment
 * provider, a bank bill-payment file or assisted only —, the provider (sandbox ones say so),
 * the bank file's format and EFT service, the default bank account payments leave from, and
 * "Test connection", which shows the provider's health in a live region. The assisted route is
 * always available whatever is chosen (said on the page). People without
 * `tax.payment_route.manage` see the settings read-only.
 */
import { Button, cn, ErrorState, INPUT_BASE, RadioGroup, SkeletonText } from "@numo9/ui";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import {
  firstError,
  taxPaymentRouteApi,
  type BankFileFormat,
  type ConnectionTest,
  type Route,
  type RouteSettings,
} from "./api";
import { rm } from "./messages";

interface Option {
  value: string;
  label: string;
}

/** A native select (keyboard and screen readers get the platform's own list). */
function NativeSelect({
  id,
  value,
  onChange,
  options,
  placeholder,
  disabled,
  describedBy,
}: Readonly<{
  id: string;
  value: string;
  onChange: (value: string) => void;
  options: Option[];
  placeholder?: string;
  disabled?: boolean;
  describedBy?: string;
}>) {
  return (
    <select
      id={id}
      value={value}
      disabled={disabled}
      aria-describedby={describedBy}
      onChange={(event) => onChange(event.target.value)}
      className={cn(INPUT_BASE, "max-w-md")}
    >
      {placeholder !== undefined ? (
        <option value="" disabled>
          {placeholder}
        </option>
      ) : null}
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}
const HELP: Record<Route, MessageDescriptor> = {
  provider: rm.providerHelp,
  bank_file: rm.bankFileHelp,
  assisted_only: rm.assistedHelp,
};

export interface TaxPaymentRouteScreenProps {
  org: string;
}

export function TaxPaymentRouteScreen({ org }: Readonly<TaxPaymentRouteScreenProps>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [settings, setSettings] = useState<RouteSettings | null>(null);
  const [failed, setFailed] = useState(false);
  const [route, setRoute] = useState<Route>("assisted_only");
  const [provider, setProvider] = useState("");
  const [format, setFormat] = useState<BankFileFormat>("cpa005");
  const [originator, setOriginator] = useState("");
  const [account, setAccount] = useState("");
  const [busy, setBusy] = useState(false);
  const [testing, setTesting] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState<ConnectionTest | null>(null);

  const adopt = useCallback((body: RouteSettings) => {
    setSettings(body);
    setRoute(body.route);
    setProvider(body.provider_key);
    setFormat(body.bank_file_format);
    setOriginator(body.bank_file_originator?.id ?? "");
    setAccount(body.source_account?.id ?? "");
  }, []);

  const load = useCallback(async () => {
    setFailed(false);
    const answer = await taxPaymentRouteApi.get(org);
    if (answer.status === 200 && answer.body) adopt(answer.body);
    else setFailed(true);
  }, [org, adopt]);
  useEffect(() => {
    void load();
  }, [load]);

  const header = (
    <header className="max-w-3xl">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(rm.title)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(rm.intro)}</p>
    </header>
  );
  if (failed || !settings) {
    return (
      <div className="flex flex-col gap-6" data-tax-payment-route="">
        {header}
        {failed ? (
          <ErrorState
            title={fm(rm.loadFailed)}
            retryLabel={fm(rm.retry)}
            onRetry={() => void load()}
          />
        ) : (
          <SkeletonText lines={5} />
        )}
      </div>
    );
  }

  const canManage = settings.can.manage;

  async function save() {
    setBusy(true);
    setError("");
    setStatus("");
    const answer = await taxPaymentRouteApi.save(org, {
      route,
      provider_key: route === "provider" ? provider : "",
      bank_file_format: format,
      bank_file_originator:
        route === "bank_file" && format === "cpa005" ? originator || null : null,
      source_account: account || null,
    });
    setBusy(false);
    if (answer.status === 200 && "route" in answer.body) {
      adopt(answer.body as RouteSettings);
      setStatus(fm(rm.saved));
    } else setError(firstError(answer.body) ?? fm(rm.saveFailed));
  }

  async function test() {
    setTesting(true);
    setResult(null);
    setStatus(fm(rm.testing));
    const answer = await taxPaymentRouteApi.test(org, {
      route,
      ...(route === "provider" && provider ? { provider_key: provider } : {}),
    });
    setTesting(false);
    if (answer.status === 200) {
      setResult(answer.body);
      setStatus("");
    } else setStatus(fm(rm.saveFailed));
  }

  function resultText(test: ConnectionTest): string {
    if (test.ok) {
      return test.latency_ms === null
        ? fm(rm.testOk, { message: test.message })
        : fm(rm.testOkLatency, { ms: test.latency_ms, message: test.message });
    }
    if (!test.configured) return fm(rm.testNotConfigured, { message: test.message });
    return fm(rm.testFailed, { message: test.message });
  }

  const providerOptions = settings.providers.map((p) => ({
    value: p.key,
    label: p.sandbox ? fm(rm.sandbox, { label: p.label }) : p.label,
  }));

  return (
    <div className="flex flex-col gap-6" data-tax-payment-route="">
      {header}
      {canManage ? null : (
        <p className="text-sm text-fg-muted" data-read-only="">
          {fm(rm.readOnly)}
        </p>
      )}
      <section className="flex flex-col gap-4 rounded-lg border border-border p-4">
        <RadioGroup
          aria-label={fm(rm.routeLabel)}
          value={route}
          disabled={!canManage}
          onValueChange={(value) => {
            setRoute(value as Route);
            setResult(null);
          }}
          options={settings.routes.map((choice) => ({
            value: choice.value,
            label: choice.label,
            description: fm(HELP[choice.value]),
          }))}
        />
        {route === "provider" ? (
          <label htmlFor={`${ids}-provider`} className="flex flex-col gap-1 text-sm font-medium">
            {fm(rm.providerLabel)}
            <NativeSelect
              id={`${ids}-provider`}
              value={provider}
              placeholder={fm(rm.providerPlaceholder)}
              disabled={!canManage}
              onChange={(value) => {
                setProvider(value);
                setResult(null);
              }}
              options={providerOptions}
            />
          </label>
        ) : null}
        {route === "bank_file" ? (
          <div className="flex flex-col gap-3 md:flex-row">
            <label htmlFor={`${ids}-format`} className="flex flex-col gap-1 text-sm font-medium">
              {fm(rm.formatLabel)}
              <NativeSelect
                id={`${ids}-format`}
                value={format}
                disabled={!canManage}
                onChange={(value) => setFormat(value as BankFileFormat)}
                options={settings.formats.map((choice) => ({
                  value: choice.value,
                  label: choice.label,
                }))}
              />
            </label>
            {format === "cpa005" ? (
              <label
                htmlFor={`${ids}-originator`}
                className="flex flex-col gap-1 text-sm font-medium"
              >
                {fm(rm.originatorLabel)}
                <NativeSelect
                  id={`${ids}-originator`}
                  value={originator}
                  placeholder={fm(rm.originatorPlaceholder)}
                  disabled={!canManage}
                  onChange={setOriginator}
                  options={settings.originators.map((row) => ({
                    value: row.id,
                    label: row.last4 ? `${row.name} ••${row.last4}` : row.name,
                  }))}
                />
              </label>
            ) : null}
          </div>
        ) : null}
        <label htmlFor={`${ids}-account`} className="flex flex-col gap-1 text-sm font-medium">
          {fm(rm.accountLabel)}
          <NativeSelect
            id={`${ids}-account`}
            value={account}
            disabled={!canManage}
            describedBy={`${ids}-account-help`}
            onChange={setAccount}
            options={[
              { value: "", label: fm(rm.accountNone) },
              ...settings.bank_accounts.map((bank) => ({ value: bank.id, label: bank.name })),
            ]}
          />
          <span id={`${ids}-account-help`} className="text-xs font-normal text-fg-muted">
            {fm(rm.accountHelp)}
          </span>
        </label>
        <p className="text-sm text-fg-muted" data-assisted-always="">
          {fm(rm.assistedAlways)}
        </p>
        {error ? (
          <p role="alert" className="text-sm text-fg-danger">
            {error}
          </p>
        ) : null}
        <div className="flex flex-wrap gap-2">
          {canManage ? (
            <Button variant="primary" loading={busy} onClick={() => void save()}>
              {fm(rm.save)}
            </Button>
          ) : null}
          <Button variant="secondary" loading={testing} onClick={() => void test()}>
            {fm(rm.test)}
          </Button>
        </div>
      </section>
      <div role="status" aria-live="polite" className="text-sm" data-route-status="">
        {status}
        {result ? (
          <p
            data-connection={result.ok ? "ok" : result.configured ? "down" : "not-configured"}
            className={result.ok ? "text-fg-success" : "text-fg-warning"}
          >
            {resultText(result)}
          </p>
        ) : null}
      </div>
    </div>
  );
}
