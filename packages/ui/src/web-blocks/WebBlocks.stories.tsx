import type { Meta, StoryObj } from "@storybook/react";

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
} from "./WebBlocks";

/**
 * Website blocks (Q-03-T13): one story per CMS block type (export name = the block type in
 * PascalCase; `WebBlocks.stories.test.tsx` checks every type in
 * `backend/numo9/website_cms/schemas/` has one). Sample copy is original Numo9 placeholder text.
 */
const meta: Meta = { title: "Website/Blocks", parameters: { layout: "fullscreen" } };
export default meta;
type Story = StoryObj;

const sampleImage: WebImage = {
  src: "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='1200' height='630'%3E%3Crect width='1200' height='630' fill='%23facc15'/%3E%3C/svg%3E",
  alt: "The invoice editor showing a revised invoice",
  width: 1200,
  height: 630,
};

export const Hero: Story = {
  render: () => (
    <HeroBlock
      id="hero-1"
      level={1}
      eyebrow="Canadian accounting, built with accountants"
      heading="Numbers build a brighter tomorrow"
      subheading="Books, GST/HST, payroll and inventory in one place. Accountants use Numo9 free."
      primary={{ label: "Start free trial", href: "/signup" }}
      secondary={{ label: "Try the demo", href: "/demo" }}
      tone="dark"
    />
  ),
};

export const HeroWithImage: Story = {
  render: () => (
    <HeroBlock
      heading="Payroll that knows Canada"
      primary={{ label: "Start free trial", href: "/signup" }}
      image={sampleImage}
    />
  ),
};

export const FeatureGrid: Story = {
  render: () => (
    <FeatureGridBlock
      id="feature-grid-1"
      heading="Made for how Canadian businesses work"
      columns={3}
      items={[
        {
          title: "Revisions, not voids",
          body: "Change an approved invoice and keep every version.",
          icon: "document",
        },
        {
          title: "Bank accounts without feeds",
          body: "Import a statement and keep working.",
          icon: "bank",
        },
        {
          title: "Two books",
          body: "Accounting and tax books from one set of entries.",
          icon: "ledger",
          link: { label: "How it works", href: "/two-books" },
        },
      ]}
    />
  ),
};

export const ProductHighlight: Story = {
  render: () => (
    <ProductHighlightBlock
      id="product-highlight-1"
      productLabel="Payroll"
      heading="Payroll that knows Canada"
      body="CPP, EI and income tax for every province."
      bullets={["Pay stubs by email", "Direct-deposit file (CPA 005)", "T4, T4A and RL-1 slips"]}
      link={{ label: "See Payroll", href: "/products/payroll" }}
      image={sampleImage}
      imageSide="left"
    />
  ),
};

export const Comparison: Story = {
  render: () => (
    <ComparisonBlock
      id="comparison-1"
      heading="Numo9 compared with a spreadsheet"
      columns={[{ label: "Numo9", highlight: true }, { label: "Spreadsheet" }]}
      rows={[
        { label: "GST/HST return prepared from your books", values: [true, false] },
        { label: "Invoice revisions with history", values: [true, false] },
        { label: "Price", values: ["See packages", "Free"] },
      ]}
      note="Comparison for illustration."
      labels={{ yes: "Included", no: "Not included", feature: "Feature" }}
    />
  ),
};

export const PricingEmbed: Story = {
  render: () => (
    <PricingEmbedBlock
      id="pricing-embed-1"
      heading="Packages and pricing"
      intro="Prices exclude GST/HST."
      fallback={{ label: "See packages and pricing", href: "/pricing" }}
    />
  ),
};

export const Faq: Story = {
  render: () => (
    <FaqBlock
      id="faq-1"
      heading="Questions about pricing"
      items={[
        {
          question: "Do accountants pay for Numo9?",
          answerHtml: "<p>No. Accountants and practices use Numo9 free.</p>",
        },
        {
          question: "Do prices include GST/HST?",
          answerHtml: "<p>No. GST/HST is added for your province.</p>",
        },
      ]}
    />
  ),
};

export const Cta: Story = {
  render: () => (
    <CtaBlock
      id="cta-1"
      heading="Start with your own books"
      body="Try every product free for 30 days."
      primary={{ label: "Start free trial", href: "/signup" }}
      secondary={{ label: "Try the demo", href: "/demo" }}
      tone="brand"
    />
  ),
};

export const RichText: Story = {
  render: () => (
    <RichTextBlock
      id="rich-text-1"
      html="<h2>Terms of service</h2><p>Placeholder text for client review.</p><ul><li>One</li><li>Two</li></ul>"
    />
  ),
};

export const Image: Story = {
  render: () => (
    <ImageBlock id="image-1" image={sampleImage} caption="The invoice editor" width="wide" />
  ),
};
