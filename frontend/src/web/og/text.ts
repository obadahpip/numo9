/**
 * Texts of the Open Graph images (Q-01-T21), read straight from the message catalogues so the
 * images speak the page's language (`{name}` arguments only; no ICU plural or select here).
 */
import { loadMessages } from "@/i18n/messages";

import { WEB_LOCALES, type WebSegment } from "../locale";

type Catalogue = Record<string, unknown>;

export function lookup(
  catalogue: Catalogue,
  id: string,
  values: Record<string, string> = {},
): string {
  let node: unknown = catalogue;
  for (const part of id.split(".")) {
    node = typeof node === "object" && node !== null ? (node as Catalogue)[part] : undefined;
  }
  const text = typeof node === "string" ? node : id;
  return text.replace(/\{(\w+)\}/g, (match, key: string) => values[key] ?? match);
}

export async function ogTexts(segment: WebSegment, ids: string[]): Promise<string[]> {
  const catalogue = (await loadMessages(WEB_LOCALES[segment])) as Catalogue;
  return ids.map((id) => lookup(catalogue, id));
}
