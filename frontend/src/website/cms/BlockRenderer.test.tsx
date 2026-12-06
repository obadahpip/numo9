import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

import { screen } from "@testing-library/react";

import { renderWithIntl, testFormatMessage } from "@/test/intl";

import { BlockRenderer, RENDERERS, imageOf } from "./BlockRenderer";
import { cmsPageFixture } from "./fixtures";
import { BLOCK_TYPES, type Block } from "./types";

/**
 * Q-03-T13: every block type of the backend schemas has a renderer and a TypeScript type; each
 * schema example renders through the renderer with the page's media, FAQ topics and labels.
 */
const SCHEMA_DIR = path.resolve(process.cwd(), "../backend/numo9/website_cms/schemas");
const schemaTypes = readdirSync(SCHEMA_DIR)
  .filter((n) => n.endsWith(".schema.json") && n !== "common.schema.json")
  .map((n) => n.replace(".schema.json", ""))
  .sort();
const example = (type: string): Block =>
  JSON.parse(readFileSync(path.join(SCHEMA_DIR, `${type}.schema.json`), "utf8")).examples[0];

const MEDIA_ID = "00000000-0000-4000-8000-000000000001";
const page = cmsPageFixture({
  blocks: [
    ...schemaTypes.filter((t) => t !== "faq").map(example),
    { id: "faq-1", type: "faq", data: { heading: "Questions", source: "topic", topic: "pricing" } },
  ],
  media: {
    [MEDIA_ID]: {
      id: MEDIA_ID,
      alt: "The invoice editor",
      width: 2000,
      height: 1000,
      content_type: "image/png",
      url: `/api/public/v1/cms/media/${MEDIA_ID}/`,
      renditions: [{ width: 960, url: `/api/public/v1/cms/media/${MEDIA_ID}/?w=960` }],
    },
  },
  faq_topics: {
    pricing: [
      { topic: "pricing", question: "Do accountants pay?", answer: "<p>Never.</p>", position: 1 },
    ],
  },
});

describe("block renderer (Q-03-T13)", () => {
  it("covers every block type of the backend schemas", () => {
    expect([...BLOCK_TYPES].sort()).toEqual(schemaTypes);
    expect(Object.keys(RENDERERS).sort()).toEqual(schemaTypes);
  });

  it("renders every schema example with media, FAQ topic items and labels", () => {
    const { container } = renderWithIntl(<BlockRenderer page={page} fm={testFormatMessage()} />);
    const rendered = [...container.querySelectorAll("[data-block-type]")].map((n) =>
      n.getAttribute("data-block-type"),
    );
    expect(rendered).toEqual(page.blocks.map((b) => b.type));
    for (const wrapper of container.querySelectorAll("[data-block-type]")) {
      expect(
        wrapper.querySelector("section"),
        wrapper.getAttribute("data-block-type")!,
      ).not.toBeNull();
    }
    const image = screen.getByRole("img", { name: "The invoice editor" });
    expect(image).toHaveAttribute("srcset", expect.stringContaining("?w=960 960w"));
    expect(screen.getByText("The invoice editor", { selector: "figcaption" })).toBeInTheDocument();
    expect(screen.getByText("Do accountants pay?")).toBeInTheDocument();
    expect(screen.getAllByText("Included").length).toBeGreaterThan(0);
    expect(screen.getByText("Payroll", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See packages and pricing" })).toHaveAttribute(
      "href",
      "/pricing",
    );
  });

  it("hands the pricing embed to the website's live table and skips unknown blocks", () => {
    const withPricing = cmsPageFixture({
      blocks: [
        example("pricing_embed"),
        { id: "x-1", type: "carousel", data: {} } as unknown as Block,
      ],
    });
    const { container } = renderWithIntl(
      <BlockRenderer
        page={withPricing}
        fm={testFormatMessage()}
        renderPricing={(data) => <p>Live prices ({data.default_interval})</p>}
      />,
    );
    expect(screen.getByText("Live prices (annual)")).toBeInTheDocument();
    expect(container.querySelector('[data-block-type="carousel"]')?.childElementCount).toBe(0);
  });

  it("an image missing from the media map is not rendered", () => {
    expect(imageOf(cmsPageFixture(), "nope")).toBeUndefined();
    expect(imageOf(page, MEDIA_ID)?.srcSet).toContain(
      `/api/public/v1/cms/media/${MEDIA_ID}/ 2000w`,
    );
  });
});

describe("AVIF renditions (Q-01-T22)", () => {
  it("offers AVIF first through <picture> when every rendition has one, WebP otherwise", () => {
    const base = `/api/public/v1/cms/media/${MEDIA_ID}/`;
    const media = page.media[MEDIA_ID]!;
    const withAvif = cmsPageFixture({
      blocks: [{ id: "image-1", type: "image", data: { media: MEDIA_ID } }],
      media: {
        [MEDIA_ID]: {
          ...media,
          renditions: [
            { width: 480, url: `${base}?w=480`, avif_url: `${base}?w=480&type=avif` },
            { width: 960, url: `${base}?w=960`, avif_url: `${base}?w=960&type=avif` },
          ],
        },
      },
    });
    expect(imageOf(withAvif, MEDIA_ID)?.avifSrcSet).toBe(
      `${base}?w=480&type=avif 480w, ${base}?w=960&type=avif 960w`,
    );
    const { container } = renderWithIntl(
      <BlockRenderer page={withAvif} fm={testFormatMessage()} />,
    );
    const source = container.querySelector('picture source[type="image/avif"]');
    expect(source?.getAttribute("srcset")).toContain("type=avif 960w");
    const img = container.querySelector("picture img");
    expect(img?.getAttribute("srcset")).toContain(`${base}?w=960 960w`);
    expect(img?.getAttribute("width")).toBe("2000");
    expect(img?.getAttribute("height")).toBe("1000");
    // an older image without AVIF copies: a plain <img>, no <picture>
    expect(imageOf(page, MEDIA_ID)?.avifSrcSet).toBeUndefined();
  });
});
