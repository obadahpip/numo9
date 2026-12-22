"use client";

/**
 * Console › Companion apps › one app (W-02-T23): the app's product link, founding flag and price;
 * its status (available / planned / retired); the platform kill switch with its reason; every
 * version with its scopes and approval — the Platform Owner approves a draft here — and a
 * per-version switch; a new version from the manifest editor (prefilled with the latest
 * manifest); the installations per organisation.
 */
import { Badge, Button, ErrorState, Input, Select, SkeletonText, Switch } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  approveVersion,
  getRegistryApp,
  isDetail,
  killApp,
  killVersion,
  listInstallations,
  setStatus,
  type RegistryDetail,
  type RegistryInstallation,
} from "./api";
import { ManifestEditor } from "./ManifestEditor";
import { c } from "./messages";
import { STATUS_TONE } from "./RegistryScreen";

export function AppEditorScreen({ appKey }: Readonly<{ appKey: string }>) {
  const fm = useFormatMessage();
  const locale = String(useLocale());
  const [app, setApp] = useState<RegistryDetail | null>(null);
  const [installs, setInstalls] = useState<RegistryInstallation[]>([]);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    let cancelled = false;
    void Promise.all([getRegistryApp(appKey), listInstallations(appKey)]).then(([one, rows]) => {
      if (cancelled) return;
      if (one.status === 200 && isDetail(one.body)) {
        setApp(one.body);
        setFailed(false);
      } else setFailed(true);
      if (rows.status === 200) setInstalls(rows.body.installations);
    });
    return () => {
      cancelled = true;
    };
  }, [appKey, attempt]);

  if (failed) {
    return (
      <ErrorState
        title={fm(c.loadFailed)}
        retryLabel={fm(c.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
        headingLevel={2}
      />
    );
  }
  if (!app) return <SkeletonText lines={6} />;

  const apply = async (call: Promise<{ status: number; body: unknown }>) => {
    const result = await call;
    if (result.status === 200 && isDetail(result.body)) {
      setApp(result.body);
      setMessage(fm(c.saved));
    } else {
      const body = result.body as { detail?: string };
      setMessage(body?.detail ?? fm(c.loadFailed));
    }
  };
  const date = (value: string | null) =>
    value ? new Intl.DateTimeFormat(locale, { dateStyle: "medium" }).format(new Date(value)) : "";
  const statusName = (value: string) => fm(c[value as keyof typeof c] ?? c.draft);
  const latest = app.versions.find((v) => v.status === "approved") ?? app.versions[0];

  return (
    <div className="flex flex-col gap-6" data-console-app={app.key}>
      <Link href="/console/companion-apps" className="text-sm text-fg-accent-strong underline">
        {fm(c.back)}
      </Link>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{app.name.en}</h1>
        <Badge tone={STATUS_TONE[app.status] ?? "neutral"}>{statusName(app.status)}</Badge>
        {app.disabled ? <Badge tone="danger">{fm(c.switchedOff)}</Badge> : null}
      </div>
      <p className="text-sm text-fg-muted">
        {fm(c.product, {
          code: app.product,
          founding: fm(app.included_in_founding ? c.yes : c.no),
          price:
            app.price_monthly === null ? fm(c.notSold) : fm(c.price, { price: app.price_monthly }),
        })}
      </p>
      <p role="status" className="text-sm text-fg">
        {message}
      </p>

      <div className="flex flex-wrap items-end gap-6">
        <div className="flex w-56 flex-col gap-1">
          <span id="app-status-label" className="text-sm font-medium text-fg">
            {fm(c.changeStatus)}
          </span>
          <Select
            aria-labelledby="app-status-label"
            value={app.status === "draft" ? undefined : app.status}
            onValueChange={(value) => void apply(setStatus(app.key, value))}
            options={["available", "planned", "retired"].map((value) => ({
              value,
              label: statusName(value),
            }))}
          />
        </div>
        <div className="flex flex-col gap-2">
          <label htmlFor="kill-reason" className="text-sm font-medium text-fg">
            {fm(c.killReason)}
          </label>
          <Input
            id="kill-reason"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
          <Switch
            label={fm(c.killSwitch)}
            checked={app.disabled}
            onCheckedChange={(off) => void apply(killApp(app.key, !off, reason))}
          />
        </div>
      </div>

      <section aria-labelledby="app-versions" className="flex flex-col gap-3">
        <h2 id="app-versions" className="text-lg font-semibold text-fg">
          {fm(c.versions)}
        </h2>
        <ul className="flex flex-col gap-3">
          {app.versions.map((version) => (
            <li
              key={version.id}
              className="rounded-lg border border-border p-3"
              data-version={version.version}
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-sm font-semibold">{version.version}</span>
                <Badge tone={STATUS_TONE[version.status] ?? "neutral"}>
                  {statusName(version.status)}
                </Badge>
                {version.approved_by ? (
                  <span className="text-xs text-fg-muted">
                    {fm(c.approvedBy, {
                      name: version.approved_by.name,
                      date: date(version.approved_at),
                    })}
                  </span>
                ) : null}
              </div>
              <p className="mt-1 font-mono text-xs text-fg-muted">
                {version.scopes.map((s) => s.name).join(" · ")}
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-4">
                {version.status === "draft" ? (
                  <Button
                    size="sm"
                    onClick={() => void apply(approveVersion(app.key, version.version))}
                  >
                    {fm(c.approve)}
                  </Button>
                ) : null}
                {version.status !== "draft" ? (
                  <Switch
                    label={fm(c.versionOff)}
                    checked={version.disabled}
                    onCheckedChange={(off) =>
                      void apply(killVersion(app.key, version.version, !off))
                    }
                  />
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="new-version" className="flex flex-col gap-3">
        <h2 id="new-version" className="text-lg font-semibold text-fg">
          {fm(c.newVersion)}
        </h2>
        <ManifestEditor
          key={latest?.id ?? "none"}
          initial={JSON.stringify(latest?.manifest ?? {}, null, 2)}
          onRegistered={(next, version) => {
            setApp(next);
            setMessage(fm(c.registered, { name: next.name.en, version }));
          }}
        />
      </section>

      <section aria-labelledby="app-installations" className="flex flex-col gap-3">
        <h2 id="app-installations" className="text-lg font-semibold text-fg">
          {fm(c.installations)}
        </h2>
        {installs.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(c.noInstallations)}</p>
        ) : (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" data-installations="">
              <thead>
                <tr className="text-fg-muted">
                  <th scope="col" className="py-1 text-start font-medium">
                    {fm(c.organisation)}
                  </th>
                  <th scope="col" className="py-1 text-start font-medium">
                    {fm(c.status)}
                  </th>
                  <th scope="col" className="py-1 text-start font-medium">
                    {fm(c.version)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {installs.map((row) => (
                  <tr key={row.id} className="border-t border-border">
                    <td className="py-1">
                      <span className="me-2">{row.organisation.name}</span>
                      {row.sandbox ? <Badge>{fm(c.sandbox)}</Badge> : null}
                    </td>
                    <td className="py-1">{row.status}</td>
                    <td className="py-1 font-mono text-xs">{row.version}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
