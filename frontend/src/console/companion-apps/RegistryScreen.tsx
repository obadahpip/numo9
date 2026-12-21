"use client";

/**
 * Console › Companion apps (W-02-T23): the registry — every Numo9-owned app with its status,
 * latest approved version, live installations (demo sandboxes not counted) and kill-switch
 * state — and the manifest editor to register a new app.
 */
import { Badge, ErrorState, SkeletonText, type BadgeTone } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { listRegistry, type RegistryApp } from "./api";
import { ManifestEditor } from "./ManifestEditor";
import { c } from "./messages";

const DASH = "\u2014";

export const STATUS_TONE: Record<string, BadgeTone> = {
  draft: "neutral",
  available: "success",
  planned: "info",
  retired: "warning",
  approved: "success",
};

export const TEMPLATE = JSON.stringify(
  {
    schema_version: 1,
    key: "",
    version: "1.0.0",
    name: { en: "", fr: "" },
    description: { en: "", fr: "" },
    publisher: "numo9",
    scopes: [],
    webhooks: [],
    product_key: "app.",
    feature_keys: [],
    redirect_uris: [],
    icon: "app",
    status: "draft",
    included_in_founding: true,
    addon_price_monthly: "0.00",
  },
  null,
  2,
);

export function RegistryScreen() {
  const fm = useFormatMessage();
  const [apps, setApps] = useState<RegistryApp[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [status, setStatus] = useState("");

  useEffect(() => {
    let cancelled = false;
    void listRegistry().then((result) => {
      if (cancelled) return;
      if (result.status === 200) {
        setApps(result.body.apps);
        setFailed(false);
      } else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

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
  const statusName = (value: string) => fm(c[value as keyof typeof c] ?? c.draft);

  return (
    <div className="flex flex-col gap-6" data-console-companion-apps="">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(c.title)}</h1>
        <p className="max-w-prose text-sm text-fg-muted">{fm(c.intro)}</p>
      </div>
      {apps === null ? (
        <SkeletonText lines={4} />
      ) : apps.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(c.empty)}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-registry="">
            <thead>
              <tr className="text-fg-muted">
                <th scope="col" className="py-2 text-start font-medium">
                  {fm(c.app)}
                </th>
                <th scope="col" className="py-2 text-start font-medium">
                  {fm(c.status)}
                </th>
                <th scope="col" className="py-2 text-start font-medium">
                  {fm(c.version)}
                </th>
                <th scope="col" className="py-2 text-end font-medium">
                  {fm(c.installs)}
                </th>
              </tr>
            </thead>
            <tbody>
              {apps.map((app) => (
                <tr key={app.key} className="border-t border-border" data-registry-row={app.key}>
                  <td className="py-2">
                    <Link
                      href={`/console/companion-apps/${encodeURIComponent(app.key)}`}
                      className="font-medium text-fg-accent-strong underline"
                      aria-label={fm(c.open, { name: app.name.en })}
                    >
                      {app.name.en}
                    </Link>
                    <span className="ms-2 font-mono text-xs text-fg-muted">{app.product}</span>
                  </td>
                  <td className="py-2">
                    <span className="flex flex-wrap gap-1">
                      <Badge tone={STATUS_TONE[app.status] ?? "neutral"}>
                        {statusName(app.status)}
                      </Badge>
                      {app.disabled ? <Badge tone="danger">{fm(c.switchedOff)}</Badge> : null}
                    </span>
                  </td>
                  <td className="py-2 font-mono text-xs">{app.latest_version ?? DASH}</td>
                  <td className="py-2 text-end tabular-nums">{app.installations}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <section aria-labelledby="register-app" className="flex flex-col gap-3">
        <h2 id="register-app" className="text-lg font-semibold text-fg">
          {fm(c.register)}
        </h2>
        <ManifestEditor
          initial={TEMPLATE}
          onRegistered={(app, version) => {
            setStatus(fm(c.registered, { name: app.name.en, version }));
            setAttempt((n) => n + 1);
          }}
        />
        <p role="status" className="text-sm text-fg">
          {status}
        </p>
      </section>
    </div>
  );
}
