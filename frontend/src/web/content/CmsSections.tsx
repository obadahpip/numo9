import type { ReactNode } from "react";

import type { FormatMessage } from "@/i18n";
import { BlockRenderer } from "@/website/cms/BlockRenderer";
import { cmsMessages } from "@/website/cms/messages";
import type { CmsPage } from "@/website/cms/types";

/**
 * A CMS page's blocks inside a website page (Q-01-T10/T19): the preview banner when the editor
 * opened the draft (Q-03-T08), then every block through the Q-03 renderer. The page supplies its
 * own `<main id="main">` (the header's skip link target) and, when the first block is not a hero,
 * its own h1. Callers pass a page in their own language only (no English blocks on /fr).
 */
export function CmsSections({
  page,
  fm,
  path,
  heroAside,
}: {
  page: CmsPage;
  fm: FormatMessage;
  path: string;
  /** Stands beside the first hero when the editor gave it no picture. */
  heroAside?: ReactNode;
}) {
  return (
    <div data-cms-page={page.key} data-cms-version={page.version}>
      {page.preview ? (
        <div
          role="status"
          data-testid="cms-preview-banner"
          className="flex flex-wrap items-center justify-center gap-3 bg-web-sun px-5 py-3 text-web-text-on-sun"
        >
          <span>{fm(cmsMessages.previewBanner, { version: page.version })}</span>
          <a
            href={`/api/cms/preview/exit?path=${encodeURIComponent(path)}`}
            className="font-semibold underline"
          >
            {fm(cmsMessages.previewExit)}
          </a>
        </div>
      ) : null}
      <BlockRenderer page={page} fm={fm} heroAside={heroAside} />
    </div>
  );
}
