import type { ReactNode } from "react";

import {
  ComparisonBlock,
  CtaBlock,
  FaqBlock,
  FeatureGridBlock,
  HeroBlock,
  ImageBlock,
  PricingEmbedBlock,
  ProductHighlightBlock,
  RichTextBlock,
  type WebImage,
} from "@numo9/ui/server-safe";

import type { FormatMessage } from "@/i18n";

import { cmsMessages } from "./messages";
import type { Block, BlockType, CmsMedia, CmsPage, PricingEmbedData, ProductCode } from "./types";

/**
 * Block renderer (Q-03-T13): each CMS block of a page → its `@numo9/ui` website component.
 * Images come from the page's `media` map (alt text in the page's language, renditions as
 * `srcSet`), FAQ blocks reading a topic from `faq_topics`, the pricing embed from the website's
 * live pricing table (`renderPricing`, Q-01's component; a link to the pricing page until then).
 * A block of an unknown type (a newer CMS than this website) is skipped, never an error.
 */
export interface BlockRendererOptions {
  fm: FormatMessage;
  /** The live packages and prices (U-02) for a pricing embed block. */
  renderPricing?: (data: PricingEmbedData) => ReactNode;
  /** Stands beside the page's first hero when it has no image (the product's paper). */
  heroAside?: ReactNode;
}

const PRODUCT_LABELS: Record<ProductCode, keyof typeof cmsMessages> = {
  accounting: "productAccounting",
  tax: "productTax",
  payroll: "productPayroll",
  inventory: "productInventory",
  finance: "productFinance",
  practice: "productPractice",
  portal: "productPortal",
};

export function imageOf(page: CmsPage, id: string | undefined): WebImage | undefined {
  if (!id) return undefined;
  const media: CmsMedia | undefined = page.media[id];
  if (!media?.url) return undefined;
  const renditions = media.renditions ?? [];
  return {
    src: media.url,
    alt: media.alt,
    width: media.width,
    height: media.height,
    srcSet: renditions.length
      ? [...renditions.map((r) => `${r.url} ${r.width}w`), `${media.url} ${media.width}w`].join(
          ", ",
        )
      : undefined,
    // AVIF first where the browser takes it (Q-01-T22) — only when every rendition has one
    avifSrcSet:
      renditions.length && renditions.every((r) => r.avif_url)
        ? renditions.map((r) => `${r.avif_url} ${r.width}w`).join(", ")
        : undefined,
    sizes: renditions.length ? "(min-width: 768px) 50vw, 100vw" : undefined,
  };
}

type Renderers = {
  [T in BlockType]: (
    block: Extract<Block, { type: T }>,
    page: CmsPage,
    options: BlockRendererOptions,
    position: number,
  ) => ReactNode;
};

export const RENDERERS: Renderers = {
  hero: ({ id, data }, page, { heroAside }, position) => (
    <HeroBlock
      id={id}
      level={position === 0 ? 1 : 2}
      eyebrow={data.eyebrow}
      heading={data.heading}
      subheading={data.subheading}
      primary={data.primary_cta}
      secondary={data.secondary_cta}
      image={imageOf(page, data.image)}
      aside={position === 0 ? heroAside : undefined}
      tone={data.tone}
    />
  ),
  feature_grid: ({ id, data }) => (
    <FeatureGridBlock
      id={id}
      heading={data.heading}
      intro={data.intro}
      columns={data.columns}
      items={data.items}
    />
  ),
  product_highlight: ({ id, data }, page, { fm }) => (
    <ProductHighlightBlock
      id={id}
      productLabel={fm(cmsMessages[PRODUCT_LABELS[data.product]])}
      heading={data.heading}
      body={data.body}
      bullets={data.bullets}
      link={data.link}
      image={imageOf(page, data.image)}
      imageSide={data.image_side}
    />
  ),
  comparison: ({ id, data }, _page, { fm }) => (
    <ComparisonBlock
      id={id}
      heading={data.heading}
      columns={data.columns}
      rows={data.rows}
      note={data.note}
      labels={{
        yes: fm(cmsMessages.comparisonYes),
        no: fm(cmsMessages.comparisonNo),
        feature: fm(cmsMessages.comparisonFeature),
      }}
    />
  ),
  pricing_embed: ({ id, data }, _page, { fm, renderPricing }) => (
    <PricingEmbedBlock
      id={id}
      heading={data.heading}
      intro={data.intro}
      fallback={{ label: fm(cmsMessages.pricingFallback), href: "/pricing" }}
    >
      {renderPricing?.(data)}
    </PricingEmbedBlock>
  ),
  faq: ({ id, data }, page) => {
    const items =
      data.source === "topic"
        ? (page.faq_topics[data.topic ?? ""] ?? []).map((f) => ({
            question: f.question,
            answerHtml: f.answer,
          }))
        : (data.items ?? []).map((f) => ({ question: f.question, answerHtml: f.answer }));
    return <FaqBlock id={id} heading={data.heading} items={items} />;
  },
  cta: ({ id, data }) => (
    <CtaBlock
      id={id}
      heading={data.heading}
      body={data.body}
      primary={data.primary_cta}
      secondary={data.secondary_cta}
      tone={data.tone}
    />
  ),
  rich_text: ({ id, data }) => <RichTextBlock id={id} html={data.html} />,
  image: ({ id, data }, page) => {
    const image = imageOf(page, data.media);
    return image ? (
      <ImageBlock id={id} image={image} caption={data.caption} width={data.width} />
    ) : null;
  },
};

export function renderBlock(
  block: Block,
  page: CmsPage,
  options: BlockRendererOptions,
  position: number,
): ReactNode {
  const render = RENDERERS[block.type] as
    ((b: Block, p: CmsPage, o: BlockRendererOptions, n: number) => ReactNode) | undefined;
  return render ? render(block, page, options, position) : null;
}

/** Every block of the page, in order. */
export function BlockRenderer({ page, ...options }: { page: CmsPage } & BlockRendererOptions) {
  return (
    <>
      {page.blocks.map((block, position) => (
        <div key={block.id} data-block-type={block.type}>
          {renderBlock(block, page, options, position)}
        </div>
      ))}
    </>
  );
}
