/**
 * Types of the website CMS content (Q-03), mirroring the block schemas in
 * `backend/numo9/website_cms/schemas/*.schema.json` and the public content API
 * (`/api/public/v1/cms/…`). `blockTypes.test.ts` fails when a schema type has no type here.
 */

export type CmsLocale = "en-ca" | "fr-ca";
export const CMS_LOCALES: readonly CmsLocale[] = ["en-ca", "fr-ca"];

export interface CmsLink {
  label: string;
  href: string;
}

export type Tone = "light" | "dark" | "brand";
export type ProductCode =
  "accounting" | "tax" | "payroll" | "inventory" | "finance" | "practice" | "portal";
export type IconName =
  | "ledger"
  | "receipt"
  | "bank"
  | "tax"
  | "payroll"
  | "inventory"
  | "finance"
  | "people"
  | "shield"
  | "chart"
  | "clock"
  | "sparkle"
  | "globe"
  | "document"
  | "check";

export interface HeroData {
  eyebrow?: string;
  heading: string;
  subheading?: string;
  primary_cta: CmsLink;
  secondary_cta?: CmsLink;
  image?: string;
  tone?: Tone;
}

export interface FeatureGridData {
  heading?: string;
  intro?: string;
  columns?: 2 | 3 | 4;
  items: { title: string; body: string; icon?: IconName; link?: CmsLink }[];
}

export interface ProductHighlightData {
  product: ProductCode;
  heading: string;
  body?: string;
  bullets?: string[];
  link?: CmsLink;
  image?: string;
  image_side?: "left" | "right";
}

export interface ComparisonData {
  heading?: string;
  columns: { label: string; highlight?: boolean }[];
  rows: { label: string; values: (boolean | string)[] }[];
  note?: string;
}

export interface PricingEmbedData {
  heading?: string;
  intro?: string;
  default_interval?: "monthly" | "annual";
  show_toggle?: boolean;
  show_matrix?: boolean;
  highlight_package?: string;
}

export interface FaqData {
  heading?: string;
  source: "inline" | "topic";
  topic?: string;
  items?: { question: string; answer: string }[];
}

export interface CtaData {
  heading: string;
  body?: string;
  primary_cta: CmsLink;
  secondary_cta?: CmsLink;
  tone?: Tone;
}

export interface RichTextData {
  /** Sanitised on save by the backend allow-list (nh3). */
  html: string;
}

export interface ImageData {
  media: string;
  caption?: string;
  width?: "content" | "wide" | "full";
}

export interface BlockDataByType {
  hero: HeroData;
  feature_grid: FeatureGridData;
  product_highlight: ProductHighlightData;
  comparison: ComparisonData;
  pricing_embed: PricingEmbedData;
  faq: FaqData;
  cta: CtaData;
  rich_text: RichTextData;
  image: ImageData;
}

export type BlockType = keyof BlockDataByType;

export const BLOCK_TYPES: readonly BlockType[] = [
  "hero",
  "feature_grid",
  "product_highlight",
  "comparison",
  "pricing_embed",
  "faq",
  "cta",
  "rich_text",
  "image",
];

export type Block = {
  [T in BlockType]: { id: string; type: T; data: BlockDataByType[T] };
}[BlockType];

export interface CmsMedia {
  id: string;
  alt: string;
  width: number;
  height: number;
  content_type: string;
  /** Present once the media endpoint is wired (Q-03-T10). */
  url?: string;
  /** WebP renditions; `avif_url` for images uploaded since Q-01-T22 (AVIF, smaller again). */
  renditions?: { width: number; url: string; avif_url?: string }[];
}

export interface CmsFaqItem {
  topic: string;
  question: string;
  answer: string;
  position: number;
}

export interface CmsPage {
  key: string;
  kind: string;
  locale: CmsLocale;
  slug: string;
  title: string;
  meta_title: string;
  meta_description: string;
  blocks: Block[];
  version: number;
  published_at: string | null;
  alternates: { locale: CmsLocale; slug: string }[];
  media: Record<string, CmsMedia>;
  faq_topics: Record<string, CmsFaqItem[]>;
  /** Preview answers only (Q-03-T08). */
  preview?: boolean;
  status?: string;
}

/** A published blog article in a list (`GET /api/public/v1/cms/blog/<locale>/`). */
export interface CmsPostSummary {
  slug: string;
  title: string;
  excerpt: string;
  author_name: string;
  topic: string;
  published_at: string | null;
  cover: CmsMedia | null;
}

/** One page of the blog list: 12 articles, newest first. */
export interface CmsPostList {
  count: number;
  page: number;
  pages: number;
  results: CmsPostSummary[];
}

/** One published article (`GET /api/public/v1/cms/blog/<locale>/<slug>/`); body sanitised on save. */
export interface CmsPost extends CmsPostSummary {
  locale: CmsLocale;
  body: string;
  meta_description: string;
  alternates: { locale: CmsLocale; slug: string }[];
}
