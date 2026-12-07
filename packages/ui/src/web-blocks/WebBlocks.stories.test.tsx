import { readdirSync } from "node:fs";
import path from "node:path";

import { render, screen } from "@testing-library/react";

import { expectNoAxeViolations } from "../test/axe";

import * as stories from "./WebBlocks.stories";

/**
 * Q-03-T13: every CMS block type has a story (the types are the schema files of the backend's
 * block catalogue), each story renders, and has no serious accessibility problem.
 */
// vitest runs from packages/ui (its config root).
const SCHEMA_DIR = path.resolve(process.cwd(), "../../backend/numo9/website_cms/schemas");
const BLOCK_TYPES = readdirSync(SCHEMA_DIR)
  .filter((name) => name.endsWith(".schema.json") && name !== "common.schema.json")
  .map((name) => name.replace(".schema.json", ""))
  .sort();

const pascal = (type: string) =>
  type
    .split("_")
    .map((part) => part[0]!.toUpperCase() + part.slice(1))
    .join("");

type Renderable = { render: () => React.ReactElement };

describe("website block stories (Q-03-T13)", () => {
  it("reads the nine block types from the backend schemas", () => {
    expect(BLOCK_TYPES).toEqual([
      "comparison",
      "cta",
      "faq",
      "feature_grid",
      "hero",
      "image",
      "pricing_embed",
      "product_highlight",
      "rich_text",
    ]);
  });

  it.each(BLOCK_TYPES)(
    "%s has a story that renders without serious a11y problems",
    async (type) => {
      const story = (stories as Record<string, unknown>)[pascal(type)] as Renderable | undefined;
      expect(story, `story ${pascal(type)} for block type ${type}`).toBeDefined();
      const { container, unmount } = render(story!.render());
      expect(container.querySelector("section")).not.toBeNull();
      await expectNoAxeViolations(container);
      unmount();
    },
  );

  it("comparison cells speak yes / no, the highlighted column is marked", () => {
    render(stories.Comparison.render!({} as never, {} as never));
    expect(screen.getAllByText("Included")).toHaveLength(2);
    expect(screen.getByRole("columnheader", { name: "Numo9" })).toHaveAttribute(
      "data-highlight",
      "true",
    );
    expect(
      screen.getByRole("table", { name: "Numo9 compared with a spreadsheet" }),
    ).toBeInTheDocument();
  });

  it("the first hero is the page's h1 and links keep their labels", () => {
    render(stories.Hero.render!({} as never, {} as never));
    expect(
      screen.getByRole("heading", { level: 1, name: "Numbers build a brighter tomorrow" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Start free trial" })).toHaveAttribute(
      "href",
      "/signup",
    );
  });

  it("pricing embed falls back to a link until the live table is given", () => {
    render(stories.PricingEmbed.render!({} as never, {} as never));
    expect(screen.getByRole("link", { name: "See packages and pricing" })).toHaveAttribute(
      "href",
      "/pricing",
    );
  });
});
