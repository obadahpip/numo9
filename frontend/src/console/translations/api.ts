/** Console › Translations — the translator workbench API (X-01-T23). */
import { apiRequest, type ApiResult } from "@/auth/client";

export type Surface = "frontend" | "backend";
export type TranslationStatus = "missing" | "needs_review" | "translated" | "approved";

export interface TranslationRow {
  surface: Surface;
  key: string;
  source: string;
  target: string;
  status: TranslationStatus;
  screenshot: string | null;
  hints: string[];
}

export interface TranslationPage {
  surface: Surface;
  counts: Record<TranslationStatus, number>;
  count: number;
  page: number;
  page_size: number;
  results: TranslationRow[];
}

export interface ApiErrorBody {
  code?: string;
  detail?: string;
}

const API = "/api/v1/platform/translations";

export function listTranslations(params: {
  surface: Surface;
  status?: TranslationStatus | "";
  q?: string;
  page?: number;
}): Promise<ApiResult<TranslationPage>> {
  const query = new URLSearchParams({ surface: params.surface, page: String(params.page ?? 1) });
  if (params.status) query.set("status", params.status);
  if (params.q) query.set("q", params.q);
  return apiRequest<TranslationPage>(`${API}?${query}`);
}

export function saveTranslation(
  row: Pick<TranslationRow, "surface" | "key">,
  body: { fr: string; status: "translated" | "approved" },
): Promise<ApiResult<TranslationRow & ApiErrorBody>> {
  return apiRequest<TranslationRow & ApiErrorBody>(
    `${API}/${row.surface}/${encodeURIComponent(row.key)}`,
    { method: "PATCH", body },
  );
}
