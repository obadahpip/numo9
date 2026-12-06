import { cookies, draftMode } from "next/headers";

import { fetchPreviewPage, fetchPublishedPage, isCmsLocale } from "./api";
import { CMS_PREVIEW_COOKIE } from "./preview";
import type { CmsPage } from "./types";

/** Published page, or — in draft mode with the editor's token — its latest revision (Q-03-T08). */
export async function loadCmsPage(locale: string, slug: string): Promise<CmsPage | null> {
  if (!isCmsLocale(locale)) return null;
  if ((await draftMode()).isEnabled) {
    const token = (await cookies()).get(CMS_PREVIEW_COOKIE)?.value;
    if (token) {
      const preview = await fetchPreviewPage(token);
      if (preview && preview.locale === locale.toLowerCase() && preview.slug === slug) {
        return preview;
      }
    }
  }
  return fetchPublishedPage(locale, slug);
}
