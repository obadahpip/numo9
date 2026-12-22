"use client";

/**
 * Settings › Numo9 apps › one app (W-02-T20): what the app is and exactly what it can read and
 * change (ScopeList), the billing line, and the install consent dialog — every scope listed, a
 * consent box, the billing change, confirm with the button or Ctrl+Enter; the consent is stored
 * with the person and the time. Installed apps show who installed them, a re-consent banner
 * when a new version asks for more ("Numo9 Bank needs one new permission"), and the switch to
 * turn the app off for this organisation. Shortcut: `I` installs.
 */
import {
  Badge,
  Button,
  Checkbox,
  Dialog,
  ErrorState,
  SkeletonText,
  ToastProvider,
  useToast,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import {
  acceptUpgrade,
  getApp,
  installApp,
  isError,
  resumeApp,
  suspendApp,
  type AppDetail,
} from "./api";
import { m } from "./messages";
import { d } from "./detailMessages";
import { ScopeList } from "./ScopeList";
import { AppIcon, StateBadge } from "./tiles";
import { FEEDBACK_URL } from "./AppsCatalogue";

export interface DetailExtras {
  /** T21: the uninstall button and dialog of an installed app. */
  uninstall?: (app: AppDetail, onDone: (next: AppDetail) => void) => ReactNode;
  /** T22: the activity tab of an installed app. */
  activity?: (app: AppDetail) => ReactNode;
}

export function AppDetailScreen(props: Readonly<{ org: string; appKey: string } & DetailExtras>) {
  const fm = useFormatMessage();
  return (
    <ToastProvider labels={{ region: fm(d.toastRegion, { hotkey: "F8" }), close: fm(d.close) }}>
      <Detail {...props} />
    </ToastProvider>
  );
}

function isTyping(target: EventTarget | null): boolean {
  const element = target as HTMLElement | null;
  if (!element) return false;
  return (
    element.isContentEditable ||
    ["INPUT", "TEXTAREA", "SELECT"].includes(element.tagName) ||
    element.getAttribute("role") === "checkbox"
  );
}

/** A single-letter shortcut (I install, U uninstall) while no field has focus. */
export function useShortcut(letter: string, run: (() => void) | null) {
  useEffect(() => {
    if (!run) return;
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.ctrlKey || event.metaKey || event.altKey || isTyping(event.target)) return;
      if (document.querySelector('[role="dialog"]')) return;
      if (event.key.toLowerCase() === letter) {
        event.preventDefault();
        run();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [letter, run]);
}

function Detail({
  org,
  appKey,
  uninstall,
  activity,
}: Readonly<{ org: string; appKey: string } & DetailExtras>) {
  const fm = useFormatMessage();
  const locale = String(useLocale());
  const { toast } = useToast();
  const [app, setApp] = useState<AppDetail | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [installing, setInstalling] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    let cancelled = false;
    void getApp(org, appKey).then((result) => {
      if (cancelled) return;
      if (result.status === 200 && !isError(result.body)) {
        setApp(result.body);
        setFailed(null);
      } else setFailed(result.status === 404 ? fm(d.notFound) : fm(m.loadFailed));
    });
    return () => {
      cancelled = true;
    };
  }, [org, appKey, attempt, fm]);

  const openInstall = useCallback(() => setInstalling(true), []);
  useShortcut("i", app?.installable ? openInstall : null);

  if (failed) {
    return (
      <ErrorState
        title={failed}
        retryLabel={fm(m.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
        headingLevel={2}
      />
    );
  }
  if (!app) return <SkeletonText lines={6} />;

  const date = (value: string | null) =>
    value ? new Intl.DateTimeFormat(locale, { dateStyle: "long" }).format(new Date(value)) : "";
  const current = app.current;
  const upgrade = current?.pending_upgrade ?? null;

  const toggle = async () => {
    if (!current) return;
    setBusy(true);
    const suspended = current.status === "suspended";
    const result = suspended ? await resumeApp(org, app.key) : await suspendApp(org, app.key);
    setBusy(false);
    if (result.status === 200 && !isError(result.body)) {
      setApp(result.body);
      toast({
        title: fm(suspended ? d.resumedToast : d.suspendedToast, { name: app.name }),
        tone: "success",
      });
    } else {
      setProblem(
        isError(result.body) && result.body.detail ? result.body.detail : fm(m.loadFailed),
      );
    }
  };

  return (
    <div className="flex flex-col gap-6" data-app-detail={app.key}>
      <Link href={`/o/${org}/settings/apps`} className="text-sm text-fg-accent-strong underline">
        {fm(d.back)}
      </Link>
      <div className="flex flex-wrap items-start gap-4">
        <AppIcon icon={app.icon} />
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{app.name}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(m.byNumo9)}</p>
          {current ? (
            <p className="text-sm text-fg-muted">
              {fm(d.installedSince, {
                person: current.consent_by?.name ?? "—",
                date: date(current.consent_at),
                version: current.version,
              })}
            </p>
          ) : null}
        </div>
        <StateBadge tile={app} />
      </div>

      {upgrade ? (
        <div
          role="status"
          className="flex flex-wrap items-center gap-3 rounded-lg border border-border-warning bg-surface-warning-subtle p-4"
          data-upgrade-banner=""
        >
          <div className="flex-1 text-sm">
            <p className="font-semibold text-fg">
              {fm(d.upgradeBanner, { name: app.name, count: upgrade.added_scopes.length })}
            </p>
            {upgrade.deadline ? (
              <p className="text-fg-muted">
                {fm(d.upgradeDeadline, { date: date(upgrade.deadline) })}
              </p>
            ) : null}
          </div>
          <Button variant="secondary" onClick={() => setReviewing(true)}>
            {fm(d.review)}
          </Button>
        </div>
      ) : null}
      {current?.status === "suspended" ? (
        <p role="status" className="rounded-lg bg-surface-warning-subtle p-4 text-sm text-fg">
          {current.suspended_reason === "version_retired" && current.pending_upgrade
            ? fm(d.upgradeBanner, {
                name: app.name,
                count: current.pending_upgrade.added_scopes.length,
              })
            : fm(d.suspendedNote, { name: app.name })}
        </p>
      ) : null}
      {current?.sandbox ? (
        <p className="rounded-lg bg-surface-info-subtle p-4 text-sm text-fg">{fm(d.sandboxNote)}</p>
      ) : null}

      <p className="max-w-prose text-sm text-fg">{app.description}</p>

      <section aria-labelledby="app-scopes" className="flex flex-col gap-3">
        <h2 id="app-scopes" className="text-lg font-semibold text-fg">
          {fm(d.canDo, { name: app.name })}
        </h2>
        <ScopeList scopes={app.scopes} />
      </section>

      {app.billing_summary ? (
        <section aria-labelledby="app-billing" className="flex flex-col gap-1">
          <h2 id="app-billing" className="text-lg font-semibold text-fg">
            {fm(d.billing)}
          </h2>
          <p className="text-sm text-fg" data-billing-summary="">
            {app.billing_summary}
          </p>
        </section>
      ) : null}

      {app.state === "coming_soon" ? (
        <p className="flex flex-wrap gap-x-1 text-sm text-fg">
          <span>{fm(d.comingSoon, { name: app.name })}</span>
          <a href={FEEDBACK_URL} className="text-fg-accent-strong underline">
            {fm(m.comingSoonNote, { name: app.name })}
          </a>
        </p>
      ) : null}
      {app.state === "unavailable" && app.reason_text ? (
        <p className="rounded-lg bg-surface-warning-subtle p-4 text-sm text-fg" data-app-reason="">
          {app.reason_text}
        </p>
      ) : null}
      {problem ? (
        <p role="alert" className="text-sm text-fg-danger">
          {problem}
        </p>
      ) : null}

      <div className="flex flex-wrap items-center gap-3">
        {app.installable ? (
          <>
            <Button onClick={openInstall} aria-keyshortcuts="I">
              {fm(d.install)}
            </Button>
            <span className="text-xs text-fg-muted">{fm(d.installShortcut)}</span>
          </>
        ) : null}
        {current ? (
          <Button variant="secondary" onClick={() => void toggle()} disabled={busy}>
            {fm(current.status === "suspended" ? d.resume : d.suspend)}
          </Button>
        ) : null}
        {current && uninstall ? uninstall(app, setApp) : null}
      </div>

      {current && activity ? activity(app) : null}

      <InstallDialog
        org={org}
        app={app}
        open={installing}
        onOpenChange={setInstalling}
        onInstalled={(next) => {
          setApp(next);
          setInstalling(false);
          toast({ title: fm(d.installed, { name: app.name }), tone: "success" });
        }}
      />
      {upgrade ? (
        <ConsentDialog
          open={reviewing}
          onOpenChange={setReviewing}
          title={fm(d.upgradeTitle, { name: app.name })}
          confirmLabel={fm(d.approve)}
          name={app.name}
          send={() =>
            acceptUpgrade(
              org,
              app.key,
              upgrade.scopes.map((s) => s.name),
            )
          }
          onDone={(next) => {
            setApp(next);
            setReviewing(false);
            toast({
              title: fm(d.approved, { name: app.name, version: upgrade.version }),
              tone: "success",
            });
          }}
        >
          <p className="mb-2">{fm(d.upgradeIntro, { version: upgrade.version })}</p>
          <ScopeList scopes={upgrade.added_scopes} />
          <p className="mt-4 mb-2">{fm(d.upgradeAll, { name: app.name })}</p>
          <ScopeList scopes={upgrade.scopes} />
        </ConsentDialog>
      ) : null}
    </div>
  );
}

function InstallDialog({
  org,
  app,
  open,
  onOpenChange,
  onInstalled,
}: Readonly<{
  org: string;
  app: AppDetail;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onInstalled: (next: AppDetail) => void;
}>) {
  const fm = useFormatMessage();
  return (
    <ConsentDialog
      open={open}
      onOpenChange={onOpenChange}
      title={fm(d.consentTitle, { name: app.name })}
      confirmLabel={fm(d.confirm)}
      name={app.name}
      send={() =>
        installApp(
          org,
          app.key,
          app.scopes.map((s) => s.name),
        )
      }
      onDone={onInstalled}
    >
      <p className="mb-3">
        {fm(d.consentIntro, { name: app.name, organisation: fm(m.thisOrganisation) })}
      </p>
      <ScopeList scopes={app.scopes} />
      {app.billing_summary ? (
        <p
          className="mt-4 flex flex-wrap items-center gap-2 rounded-md bg-surface-muted p-3"
          data-billing-summary=""
        >
          <Badge tone={app.state === "addon" ? "accent" : "info"}>{fm(d.billing)}</Badge>
          <span>{app.billing_summary}</span>
        </p>
      ) : null}
    </ConsentDialog>
  );
}

/** Consent: the box must be ticked; the button or Ctrl+Enter confirms; errors say cause + fix. */
function ConsentDialog({
  open,
  onOpenChange,
  title,
  confirmLabel,
  name,
  send,
  onDone,
  children,
}: Readonly<{
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  confirmLabel: string;
  name: string;
  send: () => Promise<{ status: number; body: unknown }>;
  onDone: (next: AppDetail) => void;
  children: ReactNode;
}>) {
  const fm = useFormatMessage();
  const [agreed, setAgreed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) {
      setAgreed(false);
      setError("");
    }
  }, [open]);

  const confirm = async () => {
    if (!agreed || saving) return;
    setSaving(true);
    setError("");
    const result = await send();
    setSaving(false);
    if ((result.status === 200 || result.status === 201) && !isError(result.body)) {
      onDone(result.body as AppDetail);
    } else {
      const body = result.body as { detail?: string } | null;
      setError(body?.detail || fm(d.failed, { name }));
    }
  };

  useEffect(() => {
    if (!open) return;
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        document.querySelector<HTMLButtonElement>("[data-consent-confirm]")?.click();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={title}
      closeLabel={fm(d.close)}
      size="md"
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {fm(d.cancel)}
          </Button>
          <Button
            onClick={() => void confirm()}
            disabled={!agreed || saving}
            aria-keyshortcuts="Control+Enter"
            data-consent-confirm=""
          >
            {saving ? fm(d.installing) : confirmLabel}
          </Button>
        </>
      }
    >
      <div data-consent-dialog="">
        {children}
        <div className="mt-4">
          <Checkbox
            label={fm(d.consentCheck, { name })}
            checked={agreed}
            onCheckedChange={(value) => setAgreed(value === true)}
          />
        </div>
        <p className="mt-2 text-xs text-fg-muted">{fm(d.confirmHint)}</p>
        {error ? (
          <p role="alert" className="mt-3 text-sm text-fg-danger" data-consent-error="">
            {error}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
