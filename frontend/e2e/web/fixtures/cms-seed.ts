import { readFileSync } from "node:fs";

/** The CMS initial page set the backend ships (what the mock public API serves). */
export interface SeedBlock {
  id: string;
  type: string;
  data: Record<string, unknown>;
}
export interface SeedLocale {
  locale: string;
  slug: string;
  title: string;
  published: boolean;
  blocks: SeedBlock[];
}
export interface SeedPage {
  key: string;
  kind: string;
  locales: SeedLocale[];
}

export const seed = JSON.parse(
  readFileSync(
    new URL("../../../../backend/numo9/website_cms/seed/initial_pages.json", import.meta.url),
    "utf8",
  ),
) as {
  pages: SeedPage[];
  blog: { locale: string; slug: string; title: string; status: string; excerpt: string }[];
};

/** The English locale of a seed page. */
export function seedPage(key: string): SeedLocale {
  const page = seed.pages.find((p) => p.key === key);
  const locale = page?.locales.find((l) => l.locale === "en-ca");
  if (!locale) throw new Error(`seed page ${key} not found`);
  return locale;
}

export function blockOf(page: SeedLocale, type: string): Record<string, unknown> {
  const block = page.blocks.find((b) => b.type === type);
  if (!block) throw new Error(`no ${type} block in ${page.slug}`);
  return block.data;
}
