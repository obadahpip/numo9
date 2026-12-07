/**
 * Issued document language and renditions (X-02-T24): GET …/renditions, POST …/regenerate,
 * GET …/renditions/<n>/pdf. Rendition 1 is the issue language (every re-print uses it);
 * 2, 3… are "Regenerate in other language" copies kept beside it.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type DocumentSide = "sales" | "purchases";
export type IssuedKind = "invoice" | "quote" | "credit_note" | "purchase_order" | "statement";
export type RegenerateLanguage = "en-ca" | "fr-ca" | "bilingual";

export interface Rendition {
  rendition: number;
  revision: number;
  language: "en-ca" | "fr-ca";
  secondary_language: "" | "en-ca" | "fr-ca";
  bilingual: boolean;
  source: string;
  original: boolean;
  created_at: string;
}

export interface DocumentRef {
  org: string;
  side: DocumentSide;
  kind: IssuedKind;
  id: string;
  revision?: number;
}

const base = ({ org, side, kind, id }: DocumentRef) =>
  `/api/v1/o/${encodeURIComponent(org)}/documents/${side}/${kind}/${encodeURIComponent(id)}`;

const revisionQuery = (ref: DocumentRef) =>
  ref.revision ? `?revision=${encodeURIComponent(String(ref.revision))}` : "";

export const renditionsApi = {
  list: (ref: DocumentRef): Promise<ApiResult<{ results: Rendition[] }>> =>
    apiRequest(`${base(ref)}/renditions${revisionQuery(ref)}`),
  regenerate: (
    ref: DocumentRef,
    language: RegenerateLanguage,
  ): Promise<ApiResult<Rendition | { code?: string; detail?: string }>> =>
    apiRequest(`${base(ref)}/regenerate`, {
      method: "POST",
      body: { language, revision: ref.revision ?? 0 },
    }),
  pdfUrl: (ref: DocumentRef, rendition: number): string =>
    `${base(ref)}/renditions/${rendition}/pdf${revisionQuery(ref)}`,
};

/** The languages a regeneration may offer: the ones the original was not issued in, + bilingual. */
export function regenerateChoices(original: Rendition | undefined): RegenerateLanguage[] {
  if (!original) return [];
  const other: RegenerateLanguage = original.language === "fr-ca" ? "en-ca" : "fr-ca";
  return original.bilingual ? [other] : [other, "bilingual"];
}
