import { CmsBlocks } from "./CmsBlocks";
import type { CmsPage } from "./types";
import type { FormatMessage } from "@/i18n";

import { cmsMessages } from "./messages";

export interface CmsPageViewProps {
  page: CmsPage;
  fm: FormatMessage;
  /** Where "Leave preview" returns (the page's own path). */
  path: string;
}

/**
 * A CMS page (Q-03): the preview banner when opened from the editor (draft mode), the page title
 * and its blocks. Q-01 website pages reuse this view (or `CmsBlocks`) inside their own layout.
 */
export function CmsPageView({ page, fm, path }: CmsPageViewProps) {
  return (
    <main lang={page.locale === "fr-ca" ? "fr-CA" : "en-CA"}>
      {page.preview ? (
        <div role="status" data-testid="cms-preview-banner" className="flex flex-wrap gap-2">
          <span>{fm(cmsMessages.previewBanner, { version: page.version })}</span>
          <a href={`/api/cms/preview/exit?path=${encodeURIComponent(path)}`}>
            {fm(cmsMessages.previewExit)}
          </a>
        </div>
      ) : null}
      <h1 className="sr-only">{page.title}</h1>
      <CmsBlocks page={page} />
    </main>
  );
}
