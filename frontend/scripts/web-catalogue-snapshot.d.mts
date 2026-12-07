/** Types for web-catalogue-snapshot.mjs (Q-01-T07). */
export const SNAPSHOT_FILE: string;
export function validCatalogue(body: unknown): boolean;
export function validSnapshot(file: unknown): boolean;
export function fetchSnapshot(
  base: string,
  fetcher?: typeof fetch,
  timeoutMs?: number,
): Promise<Record<string, unknown>>;
