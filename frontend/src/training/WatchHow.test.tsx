import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { screen } from "@testing-library/react";

import { renderWithIntl } from "@/test/intl";

import { WATCH_HOW, WatchHow, watchHowHref } from "./WatchHow";

/** T-03-T15 — contextual "Watch how" links point at real chapters of the catalogue. */
const catalogue = JSON.parse(
  readFileSync(resolve(process.cwd(), "../backend/numo9/training/catalogue.json"), "utf8"),
) as { id: string; chapters: { title: string; start: number }[] }[];

it("every Watch how target is a chapter of the training catalogue", () => {
  for (const target of Object.values(WATCH_HOW)) {
    const session = catalogue.find((s) => s.id === target.session);
    expect(session?.chapters).toContainEqual({ title: target.chapter, start: target.start });
  }
});

it("links to the player at the chapter's start", () => {
  renderWithIntl(<WatchHow topic="revision" />);
  const link = screen.getByRole("link", {
    name: "Watch how: Sales and the invoice revision 101 → 101-1",
  });
  expect(link).toHaveAttribute("href", "/help/training/S04?t=840");
  expect(watchHowHref("migration")).toBe("/help/training/S03");
});
