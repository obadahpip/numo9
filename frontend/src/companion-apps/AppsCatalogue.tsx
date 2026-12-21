"use client";

/**
 * Settings › Numo9 apps (W-02-T19): the catalogue of Numo9's own companion apps — a calm grid of
 * first-party tiles, never a marketplace (no ratings, no other publishers, no ads). Each tile says
 * its state explicitly: Installed, Included in your package, Add-on with its price, Coming soon
 * (planned apps such as Numo9 Commerce, not installable) or Not available with the reason.
 * Arrow keys move between tiles; Enter opens one.
 */
import { EmptyState, ErrorState, SkeletonText } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { listApps, type AppTile } from "./api";
import { m } from "./messages";
import { AppIcon, StateBadge } from "./tiles";

type Filter = "all" | "installed" | "available";
const FILTERS: Filter[] = ["all", "installed", "available"];

export const FEEDBACK_URL = "/contact?topic=numo9-apps";

export function appUrl(org: string, key: string): string {
  return `/o/${org}/settings/apps/${encodeURIComponent(key)}`;
}

export function AppsCatalogue({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const [apps, setApps] = useState<AppTile[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [filter, setFilter] = useState<Filter>("all");
  const grid = useRef<HTMLUListElement>(null);

  useEffect(() => {
    let cancelled = false;
    void listApps(org).then((result) => {
      if (cancelled) return;
      if (result.status === 200) {
        setApps(result.body.apps);
        setFailed(false);
      } else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [org, attempt]);

  if (failed) {
    return (
      <ErrorState
        title={fm(m.loadFailed)}
        retryLabel={fm(m.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
        headingLevel={2}
      />
    );
  }

  const shown = (apps ?? []).filter((tile) =>
    filter === "installed"
      ? tile.state === "installed"
      : filter === "available"
        ? tile.state !== "installed"
        : true,
  );

  const move = (event: KeyboardEvent<HTMLUListElement>) => {
    const keys: Record<string, number> = {
      ArrowRight: 1,
      ArrowDown: 1,
      ArrowLeft: -1,
      ArrowUp: -1,
    };
    const step = keys[event.key];
    if (!step || !grid.current) return;
    const links = Array.from(grid.current.querySelectorAll<HTMLAnchorElement>("a[data-app-tile]"));
    const index = links.indexOf(document.activeElement as HTMLAnchorElement);
    if (index < 0) return;
    event.preventDefault();
    links[(index + step + links.length) % links.length]?.focus();
  };

  const filterNames = {
    all: m.filterAll,
    installed: m.filterInstalled,
    available: m.filterAvailable,
  } as const;

  return (
    <div className="flex flex-col gap-6" data-numo9-apps="">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(m.title)}</h1>
        <p className="max-w-prose text-sm text-fg-muted">{fm(m.intro)}</p>
      </div>
      {apps === null ? (
        <SkeletonText lines={4} />
      ) : apps.length === 0 ? (
        <EmptyState title={fm(m.empty)} body={fm(m.emptyBody)} headingLevel={2} />
      ) : (
        <>
          <div role="group" aria-label={fm(m.filterLabel)} className="flex flex-wrap gap-2">
            {FILTERS.map((name) => (
              <button
                key={name}
                type="button"
                aria-pressed={filter === name}
                onClick={() => setFilter(name)}
                className={
                  filter === name
                    ? "min-h-touch-target rounded-full bg-surface-inverse px-4 text-sm text-fg-inverse"
                    : "min-h-touch-target rounded-full border border-border px-4 text-sm text-fg hover:bg-surface-muted"
                }
              >
                {fm(filterNames[name])}
              </button>
            ))}
          </div>
          {shown.length === 0 ? (
            <p className="text-sm text-fg-muted">{fm(m.noneInFilter)}</p>
          ) : (
            <ul
              ref={grid}
              aria-label={fm(m.listLabel)}
              onKeyDown={move}
              className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3"
            >
              {shown.map((tile) => (
                <li key={tile.key}>
                  <Tile org={org} tile={tile} />
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}

function Tile({ org, tile }: Readonly<{ org: string; tile: AppTile }>) {
  const fm = useFormatMessage();
  return (
    <article
      className="flex h-full flex-col gap-3 rounded-lg border border-border bg-surface p-4"
      data-app={tile.key}
    >
      <div className="flex items-start gap-3">
        <AppIcon icon={tile.icon} />
        <div className="min-w-0">
          <h2 className="text-base font-semibold text-fg">
            <Link
              href={appUrl(org, tile.key)}
              data-app-tile=""
              aria-label={fm(m.open, { name: tile.name })}
              className="rounded-sm hover:underline focus-visible:outline-2"
            >
              {tile.name}
            </Link>
          </h2>
          <p className="text-xs text-fg-muted">{fm(m.byNumo9)}</p>
        </div>
      </div>
      <p className="text-sm text-fg-muted">{tile.summary}</p>
      <div className="mt-auto flex flex-wrap items-center gap-2">
        <StateBadge tile={tile} />
        {tile.installation?.pending_consent ? (
          <span className="text-xs font-medium text-fg-warning">{fm(m.pendingConsent)}</span>
        ) : null}
      </div>
      {tile.state === "unavailable" && tile.reason_text ? (
        <p className="text-xs text-fg-muted" data-app-reason="">
          {tile.reason_text}
        </p>
      ) : null}
      {tile.state === "coming_soon" ? (
        <a href={FEEDBACK_URL} className="text-sm text-fg-accent-strong underline">
          {fm(m.comingSoonNote, { name: tile.name })}
        </a>
      ) : null}
    </article>
  );
}
