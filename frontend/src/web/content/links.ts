/**
 * Links written in the CMS (Q-03) are site-relative and language-free (`/pricing`, `/demo`,
 * `/signup`) so one block works in both languages. On the website (Q-01) they are rewritten into
 * the page's language tree: `/pricing` → `/fr/pricing`; the CMS's "start a trial" spellings
 * (`/signup`, `/trial`, `/free-trial`) → the trial funnel `/…/start/trial`. App addresses
 * (`/login`, `/o/…`), external links, `mailto:` and `#anchors` are left alone.
 */
import type { Block, CmsLink, CmsPage } from "@/website/cms/types";

import { FR_SECTION_SLUGS, segmentOfPath, webPath, type WebSegment } from "../locale";

/** First path segments that belong to the website's locale tree (sitemap Q-01-T01). */
const WEB_SECTIONS = new Set([
  ...Object.values(FR_SECTION_SLUGS), // French spellings in French content (X-03-T02)
  "products",
  "pricing",
  "accountants",
  "demo",
  "resources",
  "about",
  "contact",
  "legal",
  "start",
]);

const TRIAL_ALIASES = new Set(["/signup", "/trial", "/free-trial"]);

export function localizeHref(href: string, segment: WebSegment): string {
  if (!href.startsWith("/") || href.startsWith("//")) return href;
  const cut = href.search(/[?#]/);
  const path = cut === -1 ? href : href.slice(0, cut);
  const rest = cut === -1 ? "" : href.slice(cut);
  if (segmentOfPath(path) !== null) return href;
  const clean = path.length > 1 ? path.replace(/\/+$/, "") : path;
  if (clean === "/") return webPath(segment) + rest;
  if (TRIAL_ALIASES.has(clean)) return webPath(segment, "/start/trial") + rest;
  const first = clean.split("/")[1] ?? "";
  return WEB_SECTIONS.has(first) ? webPath(segment, clean) + rest : href;
}

const link = (l: CmsLink | undefined, segment: WebSegment): CmsLink | undefined =>
  l ? { ...l, href: localizeHref(l.href, segment) } : undefined;

/** `href="/…"` inside sanitised rich text (double-quoted, as the sanitiser writes it). */
export function localizeHtml(html: string, segment: WebSegment): string {
  return html.replace(
    /href="(\/[^"]*)"/g,
    (_match, href: string) => `href="${localizeHref(href, segment)}"`,
  );
}

function localizeBlock(block: Block, segment: WebSegment): Block {
  switch (block.type) {
    case "hero":
    case "cta":
      return {
        ...block,
        data: {
          ...block.data,
          primary_cta: {
            ...block.data.primary_cta,
            href: localizeHref(block.data.primary_cta.href, segment),
          },
          secondary_cta: link(block.data.secondary_cta, segment),
        },
      } as Block;
    case "feature_grid":
      return {
        ...block,
        data: {
          ...block.data,
          items: block.data.items.map((i) => ({ ...i, link: link(i.link, segment) })),
        },
      };
    case "product_highlight":
      return { ...block, data: { ...block.data, link: link(block.data.link, segment) } };
    case "rich_text":
      return { ...block, data: { html: localizeHtml(block.data.html, segment) } };
    case "faq":
      return {
        ...block,
        data: {
          ...block.data,
          items: block.data.items?.map((i) => ({
            ...i,
            answer: localizeHtml(i.answer, segment),
          })),
        },
      };
    default:
      return block;
  }
}

/** The page with every link of its blocks in the website's language tree. */
export function localizePage(page: CmsPage, segment: WebSegment): CmsPage {
  return { ...page, blocks: page.blocks.map((b) => localizeBlock(b, segment)) };
}
