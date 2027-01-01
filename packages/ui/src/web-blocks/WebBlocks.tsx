import type { ReactNode } from "react";

import { Rosette } from "../craft/Rosette";
import { cn } from "../primitives/cn";

/**
 * Website blocks (Q-03-T13): the presentational components of the public website's CMS block
 * types — hero, feature grid, product highlight, comparison, pricing embed, FAQ, call to action,
 * rich text and image. They take plain props (already-translated text, resolved image data) and
 * know nothing about the CMS; `frontend/src/website/cms/BlockRenderer.tsx` maps each block of a
 * page to one of them. Original Numo9 design: yellow is a surface with black text, never text on
 * white (A-10-T04 contrast rules).
 *
 * Z-03: the blocks take the tone of the page they stand on (`data-tone` above them: a product page
 * wears its product's colour). The editor's three tones read as: `light` = the page, `dark` = the
 * page's strong note, `brand` = the yellow band. Nothing is set on black any more.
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

const TONES: Record<WebTone, string> = {
  light: "bg-surface text-fg",
  dark: "bg-tone-note text-tone-ink",
  brand: "n9-sun-band",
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
      className={cn("relative overflow-clip", TONES[tone], className)}
    >
      {tone === "light" ? null : (
        <Rosette className="-end-40 -top-72 size-[60rem] max-md:size-[36rem]" />
      )}
      <div className="n9-site-in py-14 md:py-20 lg:py-24">{children}</div>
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
  return (
    <a
      href={link.href}
      className={cn(
        "n9-site-button",
        primary
          ? "bg-surface-inverse text-fg-inverse hover:bg-surface-inverse-hover"
          : "inset-ring-2 inset-ring-current",
        !primary && tone === "light" && "hover:bg-tone-note",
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
    <div className="mt-8 flex flex-wrap gap-3">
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
      className={cn("h-auto max-w-full rounded-2xl", className)}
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
  /** Stands beside the words when there is no image (the website's own picture of the product). */
  aside?: ReactNode;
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
  aside,
  tone = "light",
  level = 2,
}: HeroBlockProps) {
  const Heading = level === 1 ? "h1" : "h2";
  const headingId = id ? `${id}-heading` : undefined;
  const beside = image ? <Picture image={image} loading="eager" /> : aside;
  return (
    <section
      id={id}
      aria-labelledby={headingId}
      data-tone={tone}
      data-foot={beside ? "true" : undefined}
      className={cn("n9-site-hero overflow-clip text-fg", tone === "brand" && "n9-sun-band")}
    >
      {tone === "brand" ? <Rosette className="-end-40 -top-72 size-[60rem]" /> : null}
      <div
        className={cn(
          "n9-site-in relative grid items-end gap-x-16 gap-y-12 pt-10 md:pt-14",
          beside ? "pb-10 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:pb-0" : "pb-14 md:pb-20",
        )}
      >
        <div className={beside ? "lg:pt-6 lg:pb-44" : undefined}>
          {eyebrow ? <p className="text-lg font-semibold text-tone-ink">{eyebrow}</p> : null}
          <Heading
            id={headingId}
            className="site-title mt-2 max-w-[18ch] text-4xl leading-[1.05] md:text-5xl xl:text-6xl"
          >
            {heading}
          </Heading>
          {subheading ? (
            <p className="mt-6 max-w-[36rem] text-xl text-pretty">{subheading}</p>
          ) : null}
          <Actions primary={primary} secondary={secondary} tone={tone} />
        </div>
        {beside}
      </div>
    </section>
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

/** Heading of a block. */
const TITLE = "site-title max-w-[22ch] text-4xl leading-[1.06] md:text-5xl";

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
        <h2 id={headingId} className={TITLE}>
          {heading}
        </h2>
      ) : null}
      {intro ? <p className="mt-4 max-w-3xl text-xl text-fg-muted">{intro}</p> : null}
      <ul className={cn("mt-9 grid gap-4", COLUMNS[columns])}>
        {items.map((item) => (
          <li
            key={item.title}
            className="flex flex-col rounded-[1.25rem] bg-tone-tint p-6 text-tone-ink md:p-7"
          >
            <h3 className="site-title text-2xl leading-tight">{item.title}</h3>
            <p className="mt-2.5 text-lg leading-snug">{item.body}</p>
            {item.link ? (
              <a
                href={item.link.href}
                className="mt-auto inline-flex min-h-11 items-end pt-4 font-semibold underline"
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
      <div className={cn("grid items-center gap-x-16 gap-y-10", image && "md:grid-cols-2")}>
        <div className={cn(image && imageSide === "left" && "md:order-2")}>
          <p className="inline-block rounded-lg bg-tone-note px-3 py-1.5 font-semibold text-tone-ink">
            {productLabel}
          </p>
          <h2 id={headingId} className={cn(TITLE, "mt-4")}>
            {heading}
          </h2>
          {body ? <p className="mt-4 text-xl text-fg-muted">{body}</p> : null}
          {bullets && bullets.length > 0 ? (
            <ul className="mt-6 text-lg">
              {bullets.map((bullet) => (
                <li key={bullet} className="border-t border-border py-3">
                  {bullet}
                </li>
              ))}
            </ul>
          ) : null}
          {link ? (
            <a
              href={link.href}
              className="mt-4 inline-flex min-h-11 items-center font-semibold underline"
            >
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
        <table className="w-full border-separate border-spacing-0 text-start text-lg">
          {heading ? <caption className={cn(TITLE, "mb-7 text-start")}>{heading}</caption> : null}
          <thead>
            <tr>
              <th scope="col" className="rounded-ss-2xl bg-tone-tint p-4">
                <span className="sr-only">{labels.feature}</span>
              </th>
              {columns.map((column) => (
                <th
                  key={column.label}
                  scope="col"
                  data-highlight={column.highlight ? "true" : undefined}
                  className={cn(
                    "bg-tone-tint p-4 font-semibold last:rounded-se-2xl",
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
                <th scope="row" className="border-b border-border p-4 text-start font-normal">
                  {row.label}
                </th>
                {row.values.map((value, index) => (
                  <td key={index} className="border-b border-border p-4">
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
      {note ? <p className="mt-4 text-fg-muted">{note}</p> : null}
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
        <h2 id={headingId} className={TITLE}>
          {heading}
        </h2>
      ) : null}
      {intro ? <p className="mt-4 max-w-3xl text-xl text-fg-muted">{intro}</p> : null}
      <div className="mt-8" data-pricing-slot>
        {children ?? (
          <a
            href={fallback.href}
            className="n9-site-button bg-surface-inverse text-fg-inverse hover:bg-surface-inverse-hover"
          >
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
        <h2 id={headingId} className={TITLE}>
          {heading}
        </h2>
      ) : null}
      <div className="n9-faq mt-8 max-w-4xl divide-y divide-border border-y border-border">
        {items.map((item) => (
          <details key={item.question}>
            <summary className="flex min-h-18 cursor-pointer list-none items-center justify-between gap-5 rounded-md py-3 text-xl font-semibold [&::-webkit-details-marker]:hidden">
              {item.question}
              <span aria-hidden="true" className="n9-faq-sign" />
            </summary>
            <div className="n9-prose pb-6" dangerouslySetInnerHTML={{ __html: item.answerHtml }} />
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
    <Band tone={tone} id={id} labelledBy={headingId}>
      <div className="relative flex flex-col gap-x-12 md:flex-row md:items-end md:justify-between">
        <div>
          <h2 id={headingId} className={cn(TITLE, "max-w-[18ch] xl:text-6xl")}>
            {heading}
          </h2>
          {body ? <p className="mt-4 max-w-2xl text-xl">{body}</p> : null}
        </div>
        <div className="shrink-0">
          <Actions primary={primary} secondary={secondary} tone={tone} />
        </div>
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
      <div className="n9-prose" dangerouslySetInnerHTML={{ __html: html }} />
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
        {caption ? <figcaption className="mt-3 text-fg-muted">{caption}</figcaption> : null}
      </figure>
    </Band>
  );
}
