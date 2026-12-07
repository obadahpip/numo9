import type { ReactNode } from "react";

import { cn } from "../primitives/cn";

/**
 * Website blocks (Q-03-T13): the presentational components of the public website's CMS block
 * types — hero, feature grid, product highlight, comparison, pricing embed, FAQ, call to action,
 * rich text and image. They take plain props (already-translated text, resolved image data) and
 * know nothing about the CMS; `frontend/src/website/cms/BlockRenderer.tsx` maps each block of a
 * page to one of them. Original Numo9 design: yellow is a surface with black text, never text on
 * white (A-10-T04 contrast rules).
 */

export type WebTone = "light" | "dark" | "brand";
export interface WebLink {
  label: string;
  href: string;
}
export interface WebImage {
  src: string;
  alt: string;
  width: number;
  height: number;
  srcSet?: string;
  /** AVIF candidates (same widths); offered first through <picture> when present (Q-01-T22). */
  avifSrcSet?: string;
  sizes?: string;
}

/** Typography of sanitised rich text (headings, paragraphs, lists, links, tables). */
const RICH =
  "[&_h2]:mt-6 [&_h2]:text-2xl [&_h2]:font-bold [&_h3]:mt-5 [&_h3]:text-xl [&_h3]:font-semibold [&_p]:mt-3 [&_ul]:mt-3 [&_ul]:list-disc [&_ul]:ps-5 [&_ol]:mt-3 [&_ol]:list-decimal [&_ol]:ps-5 [&_a]:text-fg-link [&_a]:underline [&_blockquote]:border-s-4 [&_blockquote]:border-border-accent [&_blockquote]:ps-4 [&_table]:mt-4 [&_td]:border [&_td]:border-border [&_td]:p-2 [&_th]:border [&_th]:border-border [&_th]:p-2";

const TONES: Record<WebTone, string> = {
  light: "bg-surface text-fg",
  dark: "bg-surface-inverse text-fg-inverse",
  brand: "bg-surface-accent text-fg-on-accent",
};

function Band({
  tone = "light",
  id,
  className,
  children,
  labelledBy,
}: {
  tone?: WebTone;
  id?: string;
  className?: string;
  children: ReactNode;
  labelledBy?: string;
}) {
  return (
    <section
      id={id}
      aria-labelledby={labelledBy}
      data-tone={tone}
      className={cn(TONES[tone], "px-4 py-12 md:px-8 md:py-16", className)}
    >
      <div className="mx-auto max-w-6xl">{children}</div>
    </section>
  );
}

function ActionLink({
  link,
  primary,
  tone = "light",
}: {
  link: WebLink;
  primary: boolean;
  tone?: WebTone;
}) {
  const style = primary
    ? tone === "brand"
      ? "bg-surface-inverse text-fg-inverse"
      : "bg-surface-accent text-fg-on-accent"
    : tone === "light"
      ? "border border-border-strong text-fg"
      : "border border-current";
  return (
    <a
      href={link.href}
      className={cn(
        "inline-flex min-h-11 items-center rounded-md px-5 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2",
        style,
      )}
    >
      {link.label}
    </a>
  );
}

function Actions({
  primary,
  secondary,
  tone,
}: {
  primary?: WebLink;
  secondary?: WebLink;
  tone?: WebTone;
}) {
  if (!primary && !secondary) return null;
  return (
    <div className="mt-6 flex flex-wrap gap-3">
      {primary ? <ActionLink link={primary} primary tone={tone} /> : null}
      {secondary ? <ActionLink link={secondary} primary={false} tone={tone} /> : null}
    </div>
  );
}

function Picture({
  image,
  className,
  loading = "lazy",
}: {
  image: WebImage;
  className?: string;
  loading?: "lazy" | "eager";
}) {
  // width / height always set: the browser reserves the space, so nothing shifts when it loads
  const img = (
    <img
      src={image.src}
      srcSet={image.srcSet}
      sizes={image.sizes}
      alt={image.alt}
      width={image.width}
      height={image.height}
      loading={loading}
      decoding="async"
      className={cn("h-auto max-w-full rounded-lg", className)}
    />
  );
  if (!image.avifSrcSet) return img;
  return (
    <picture>
      <source type="image/avif" srcSet={image.avifSrcSet} sizes={image.sizes} />
      {img}
    </picture>
  );
}

// ---- hero -------------------------------------------------------------------------------------

export interface HeroBlockProps {
  id?: string;
  eyebrow?: string;
  heading: string;
  subheading?: string;
  primary: WebLink;
  secondary?: WebLink;
  image?: WebImage;
  tone?: WebTone;
  /** The first block of a page is its h1 (the page title stays for screen readers otherwise). */
  level?: 1 | 2;
}

export function HeroBlock({
  id,
  eyebrow,
  heading,
  subheading,
  primary,
  secondary,
  image,
  tone = "light",
  level = 2,
}: HeroBlockProps) {
  const Heading = level === 1 ? "h1" : "h2";
  const headingId = id ? `${id}-heading` : undefined;
  return (
    <Band tone={tone} id={id} labelledBy={headingId}>
      <div className={cn("grid items-center gap-8", image && "md:grid-cols-2")}>
        <div>
          {eyebrow ? (
            <p className="text-sm font-semibold uppercase tracking-wide">{eyebrow}</p>
          ) : null}
          <Heading id={headingId} className="mt-2 text-4xl font-bold md:text-5xl">
            {heading}
          </Heading>
          {subheading ? <p className="mt-4 max-w-2xl text-lg">{subheading}</p> : null}
          <Actions primary={primary} secondary={secondary} tone={tone} />
        </div>
        {image ? <Picture image={image} loading="eager" /> : null}
      </div>
    </Band>
  );
}

// ---- feature grid -----------------------------------------------------------------------------

export interface FeatureItem {
  title: string;
  body: string;
  icon?: string;
  link?: WebLink;
}
export interface FeatureGridBlockProps {
  id?: string;
  heading?: string;
  intro?: string;
  columns?: 2 | 3 | 4;
  items: FeatureItem[];
}

const COLUMNS = {
  2: "md:grid-cols-2",
  3: "md:grid-cols-3",
  4: "md:grid-cols-2 lg:grid-cols-4",
} as const;

export function FeatureGridBlock({
  id,
  heading,
  intro,
  columns = 3,
  items,
}: FeatureGridBlockProps) {
  const headingId = heading && id ? `${id}-heading` : undefined;
  return (
    <Band id={id} labelledBy={headingId}>
      {heading ? (
        <h2 id={headingId} className="text-3xl font-bold">
          {heading}
        </h2>
      ) : null}
      {intro ? <p className="mt-3 max-w-3xl text-fg-muted">{intro}</p> : null}
      <ul className={cn("mt-8 grid gap-6", COLUMNS[columns])}>
        {items.map((item) => (
          <li key={item.title} className="rounded-lg border border-border p-5">
            {item.icon ? (
              <span
                aria-hidden="true"
                data-icon={item.icon}
                className="mb-3 inline-block size-8 rounded-md bg-surface-accent"
              />
            ) : null}
            <h3 className="text-lg font-semibold">{item.title}</h3>
            <p className="mt-2 text-fg-muted">{item.body}</p>
            {item.link ? (
              <a
                href={item.link.href}
                className="mt-3 inline-block font-semibold text-fg-link underline"
              >
                {item.link.label}
              </a>
            ) : null}
          </li>
        ))}
      </ul>
    </Band>
  );
}

// ---- product highlight ------------------------------------------------------------------------

export interface ProductHighlightBlockProps {
  id?: string;
  productLabel: string;
  heading: string;
  body?: string;
  bullets?: string[];
  link?: WebLink;
  image?: WebImage;
  imageSide?: "left" | "right";
}

export function ProductHighlightBlock({
  id,
  productLabel,
  heading,
  body,
  bullets,
  link,
  image,
  imageSide = "right",
}: ProductHighlightBlockProps) {
  const headingId = id ? `${id}-heading` : undefined;
  return (
    <Band id={id} labelledBy={headingId}>
      <div className={cn("grid items-center gap-8", image && "md:grid-cols-2")}>
        <div className={cn(image && imageSide === "left" && "md:order-2")}>
          <p className="inline-block rounded-sm bg-surface-accent px-2 py-1 text-sm font-semibold text-fg-on-accent">
            {productLabel}
          </p>
          <h2 id={headingId} className="mt-3 text-3xl font-bold">
            {heading}
          </h2>
          {body ? <p className="mt-3 text-fg-muted">{body}</p> : null}
          {bullets && bullets.length > 0 ? (
            <ul className="mt-4 list-disc space-y-1 ps-5">
              {bullets.map((bullet) => (
                <li key={bullet}>{bullet}</li>
              ))}
            </ul>
          ) : null}
          {link ? (
            <a href={link.href} className="mt-5 inline-block font-semibold text-fg-link underline">
              {link.label}
            </a>
          ) : null}
        </div>
        {image ? <Picture image={image} /> : null}
      </div>
    </Band>
  );
}

// ---- comparison -------------------------------------------------------------------------------

export interface ComparisonBlockProps {
  id?: string;
  heading?: string;
  columns: { label: string; highlight?: boolean }[];
  rows: { label: string; values: (boolean | string)[] }[];
  note?: string;
  /** Words screen readers hear for a yes / no cell. */
  labels: { yes: string; no: string; feature: string };
}

export function ComparisonBlock({
  id,
  heading,
  columns,
  rows,
  note,
  labels,
}: ComparisonBlockProps) {
  return (
    <Band id={id}>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-start">
          {heading ? (
            <caption className="mb-4 text-start text-3xl font-bold">{heading}</caption>
          ) : null}
          <thead>
            <tr>
              <th scope="col" className="border-b border-border-strong p-3">
                <span className="sr-only">{labels.feature}</span>
              </th>
              {columns.map((column) => (
                <th
                  key={column.label}
                  scope="col"
                  data-highlight={column.highlight ? "true" : undefined}
                  className={cn(
                    "border-b border-border-strong p-3",
                    column.highlight && "bg-surface-accent text-fg-on-accent",
                  )}
                >
                  {column.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label}>
                <th scope="row" className="border-b border-border p-3 font-medium">
                  {row.label}
                </th>
                {row.values.map((value, index) => (
                  <td key={index} className="border-b border-border p-3">
                    {typeof value === "boolean" ? (
                      <>
                        <span aria-hidden="true">{value ? "✓" : "—"}</span>
                        <span className="sr-only">{value ? labels.yes : labels.no}</span>
                      </>
                    ) : (
                      value
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {note ? <p className="mt-3 text-sm text-fg-muted">{note}</p> : null}
    </Band>
  );
}

// ---- pricing embed ----------------------------------------------------------------------------

export interface PricingEmbedBlockProps {
  id?: string;
  heading?: string;
  intro?: string;
  /** The live pricing table (U-02 prices; the website's own component). */
  children?: ReactNode;
  /** Shown when no live table is given: a link to the pricing page. */
  fallback: WebLink;
}

export function PricingEmbedBlock({
  id,
  heading,
  intro,
  children,
  fallback,
}: PricingEmbedBlockProps) {
  const headingId = heading && id ? `${id}-heading` : undefined;
  return (
    <Band id={id} labelledBy={headingId}>
      {heading ? (
        <h2 id={headingId} className="text-3xl font-bold">
          {heading}
        </h2>
      ) : null}
      {intro ? <p className="mt-3 text-fg-muted">{intro}</p> : null}
      <div className="mt-8" data-pricing-slot>
        {children ?? (
          <a href={fallback.href} className="font-semibold text-fg-link underline">
            {fallback.label}
          </a>
        )}
      </div>
    </Band>
  );
}

// ---- FAQ --------------------------------------------------------------------------------------

export interface FaqBlockProps {
  id?: string;
  heading?: string;
  /** Answers are sanitised HTML (the CMS's allow-list, applied on save). */
  items: { question: string; answerHtml: string }[];
}

export function FaqBlock({ id, heading, items }: FaqBlockProps) {
  const headingId = heading && id ? `${id}-heading` : undefined;
  if (items.length === 0) return null;
  return (
    <Band id={id} labelledBy={headingId}>
      {heading ? (
        <h2 id={headingId} className="text-3xl font-bold">
          {heading}
        </h2>
      ) : null}
      <div className="mt-6 divide-y divide-border border-y border-border">
        {items.map((item) => (
          <details key={item.question} className="group py-4">
            <summary className="cursor-pointer list-none text-lg font-semibold focus-visible:outline-2">
              {item.question}
            </summary>
            <div
              className={cn(RICH, "mt-3 text-fg-muted")}
              dangerouslySetInnerHTML={{ __html: item.answerHtml }}
            />
          </details>
        ))}
      </div>
    </Band>
  );
}

// ---- call to action ---------------------------------------------------------------------------

export interface CtaBlockProps {
  id?: string;
  heading: string;
  body?: string;
  primary: WebLink;
  secondary?: WebLink;
  tone?: WebTone;
}

export function CtaBlock({ id, heading, body, primary, secondary, tone = "brand" }: CtaBlockProps) {
  const headingId = id ? `${id}-heading` : undefined;
  return (
    <Band tone={tone} id={id} labelledBy={headingId} className="text-center">
      <h2 id={headingId} className="text-3xl font-bold">
        {heading}
      </h2>
      {body ? <p className="mx-auto mt-3 max-w-2xl text-lg">{body}</p> : null}
      <div className="flex justify-center">
        <Actions primary={primary} secondary={secondary} tone={tone} />
      </div>
    </Band>
  );
}

// ---- rich text --------------------------------------------------------------------------------

export interface RichTextBlockProps {
  id?: string;
  /** Sanitised HTML (the CMS's allow-list, applied on save) — never raw user input. */
  html: string;
}

export function RichTextBlock({ id, html }: RichTextBlockProps) {
  return (
    <Band id={id}>
      <div className={cn(RICH, "max-w-3xl")} dangerouslySetInnerHTML={{ __html: html }} />
    </Band>
  );
}

// ---- image ------------------------------------------------------------------------------------

export interface ImageBlockProps {
  id?: string;
  image: WebImage;
  caption?: string;
  width?: "content" | "wide" | "full";
}

const WIDTHS = { content: "max-w-3xl", wide: "max-w-6xl", full: "max-w-none" } as const;

export function ImageBlock({ id, image, caption, width = "content" }: ImageBlockProps) {
  return (
    <Band id={id}>
      <figure className={cn("mx-auto", WIDTHS[width])}>
        <Picture image={image} className="w-full" />
        {caption ? <figcaption className="mt-2 text-sm text-fg-muted">{caption}</figcaption> : null}
      </figure>
    </Band>
  );
}
