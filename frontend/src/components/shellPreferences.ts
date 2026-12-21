"use client";

import { useCallback, useEffect, useState } from "react";

/**
 * Shell preferences (Z-02-T02), kept in this browser only.
 *
 * - Sidebar fold state: one value for the person (`numo9.shell.v1.sidebar`).
 * - Favourites and recently visited pages: **per organisation** (`numo9.shell.v1.org.<slug>`), so
 *   one client's pages never show in another client's sidebar. Only sidebar item ids are stored —
 *   no record data, names or amounts — and an id that no longer exists is dropped when read.
 *
 * Storage can be unavailable (private windows, blocked storage): every read falls back to the
 * default and every write is best-effort.
 */

const SIDEBAR_KEY = "numo9.shell.v1.sidebar";
const orgKey = (org: string) => `numo9.shell.v1.org.${org}`;

/** At most this many recently visited pages are kept. */
export const RECENT_LIMIT = 5;
/** At most this many favourites (the sidebar stays scannable). */
export const FAVOURITES_LIMIT = 12;

interface OrgPrefs {
  favourites: string[];
  recent: string[];
}

function read(key: string): unknown {
  try {
    const raw = window.localStorage.getItem(key);
    return raw === null ? null : (JSON.parse(raw) as unknown);
  } catch {
    return null;
  }
}

function write(key: string, value: unknown) {
  cacheIfOrg(key, value);
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Storage full or blocked: the preference simply isn't remembered.
  }
}

/*
 * Pages mount their own shell, so a page change remounts it: the last values read are cached for
 * the session so the sidebar does not flicker (unfold, then fold) on every navigation. The first
 * render after a full load still uses the defaults, matching the server-rendered HTML.
 */
let cachedCollapsed: boolean | undefined;
const cachedOrgPrefs = new Map<string, OrgPrefs>();

function cacheIfOrg(key: string, value: unknown) {
  const prefix = "numo9.shell.v1.org.";
  if (key.startsWith(prefix)) cachedOrgPrefs.set(key.slice(prefix.length), value as OrgPrefs);
}

const ids = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : [];

function readOrg(org: string): OrgPrefs {
  const raw = read(orgKey(org));
  const obj = raw && typeof raw === "object" ? (raw as Record<string, unknown>) : {};
  const prefs = { favourites: ids(obj.favourites), recent: ids(obj.recent) };
  cachedOrgPrefs.set(org, prefs);
  return prefs;
}

/** Put `id` first in `list`, without duplicates, capped at `limit`. */
export function pushRecent(list: readonly string[], id: string, limit = RECENT_LIMIT): string[] {
  return [id, ...list.filter((other) => other !== id)].slice(0, limit);
}

/** Add or remove `id`, keeping the order the person starred them in. */
export function toggleFavourite(
  list: readonly string[],
  id: string,
  limit = FAVOURITES_LIMIT,
): string[] {
  return list.includes(id) ? list.filter((other) => other !== id) : [...list, id].slice(-limit);
}

/** Sidebar fold state, remembered across pages and visits. */
export function useSidebarCollapsed(): [boolean, (value: boolean) => void] {
  const [collapsed, setCollapsed] = useState(() => cachedCollapsed ?? false);
  useEffect(() => {
    cachedCollapsed = read(SIDEBAR_KEY) === true;
    setCollapsed(cachedCollapsed);
  }, []);
  const update = useCallback((value: boolean) => {
    cachedCollapsed = value;
    setCollapsed(value);
    write(SIDEBAR_KEY, value);
  }, []);
  return [collapsed, update];
}

/**
 * Favourites and recent pages of one organisation. `currentId` (the sidebar item of the page) is
 * recorded as visited. `known` filters out ids that are no longer sidebar items.
 */
export function useOrgPages(
  org: string | undefined,
  currentId: string | undefined,
  known: (id: string) => boolean,
) {
  const [prefs, setPrefs] = useState<OrgPrefs>(
    () => (org && cachedOrgPrefs.get(org)) || { favourites: [], recent: [] },
  );

  // Load when the organisation changes: never reuse the previous organisation's lists.
  useEffect(() => {
    setPrefs(org ? readOrg(org) : { favourites: [], recent: [] });
  }, [org]);

  useEffect(() => {
    if (!org || !currentId) return;
    const stored = readOrg(org);
    const next = { ...stored, recent: pushRecent(stored.recent, currentId) };
    write(orgKey(org), next);
    setPrefs(next);
  }, [org, currentId]);

  const toggle = useCallback(
    (id: string) => {
      if (!org) return;
      const stored = readOrg(org);
      const next = { ...stored, favourites: toggleFavourite(stored.favourites, id) };
      write(orgKey(org), next);
      setPrefs(next);
    },
    [org],
  );

  return {
    favourites: prefs.favourites.filter(known),
    // The page being viewed is not repeated in its own "recently visited" list.
    recent: prefs.recent.filter((id) => id !== currentId && known(id)),
    isFavourite: (id: string) => prefs.favourites.includes(id),
    toggleFavourite: toggle,
  };
}
