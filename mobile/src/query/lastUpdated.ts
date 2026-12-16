// Y-01-T22: "Updated 10:42" — when the data of a query was last fetched from the server (also
// after a restart: the time is restored with the persisted cache).
import { useQueryClient, type QueryKey } from "@tanstack/react-query";
import { useCallback, useSyncExternalStore } from "react";

import { formatTime } from "@/format";
import { useLocale, useT } from "@/i18n";

export interface LastUpdated {
  /** Epoch ms of the last successful fetch, or null (never fetched). */
  updatedAt: number | null;
  /** "Updated 10:42" / "Mis à jour à 10 h 42", or null. */
  label: string | null;
}

/** The phone's time zone ("Updated" is the user's clock, not the organisation's). */
export function deviceTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "America/Toronto";
}

export function useLastUpdated(
  queryKey: QueryKey | null,
  { timeZone }: { timeZone?: string } = {},
): LastUpdated {
  const client = useQueryClient();
  const locale = useLocale();
  const t = useT("mobileData.cache");
  const subscribe = useCallback(
    (onChange: () => void) => client.getQueryCache().subscribe(onChange),
    [client],
  );
  const read = () => (queryKey ? (client.getQueryState(queryKey)?.dataUpdatedAt ?? 0) : 0);
  const updatedAt = useSyncExternalStore(subscribe, read, read);
  if (!updatedAt) return { updatedAt: null, label: null };
  const time = formatTime(new Date(updatedAt), locale, { timeZone: timeZone ?? deviceTimeZone() });
  return { updatedAt, label: t("updated", { time }) };
}
