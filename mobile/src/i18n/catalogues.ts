/**
 * The bundled catalogues (Y-01-T10): mobile/locales/*.json, exported from frontend/messages by
 * scripts/i18n/export_mobile.py — never edited by hand.
 */
import enCA from "../../locales/en-CA.json";
import frCA from "../../locales/fr-CA.json";

import { i18nextResources, type Catalogue, type MobileLocale } from "./contract";

export const CATALOGUES: Record<MobileLocale, Catalogue> = {
  "en-CA": enCA as Catalogue,
  "fr-CA": frCA as Catalogue,
};

export const RESOURCES = i18nextResources(CATALOGUES);

/** A message by dotted key straight from a catalogue (no i18next), or undefined. */
export function catalogueMessage(locale: MobileLocale, key: string): string | undefined {
  let node: string | Catalogue | undefined = CATALOGUES[locale];
  for (const part of key.split(".")) {
    if (node === undefined || typeof node === "string") return undefined;
    node = node[part];
  }
  return typeof node === "string" ? node : undefined;
}
