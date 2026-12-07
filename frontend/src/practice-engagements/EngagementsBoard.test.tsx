import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { forwardMove } from "./api";
import { dropTarget } from "./EngagementsBoard";
import { EngagementsScreen } from "./EngagementsScreen";
import { ENGAGEMENTS, engagement, json, PRACTICE } from "./fixtures";

/**
 * O-02-T12 — engagements board (wireframe o02-610). Acceptance: dragging to a disallowed column is
 * impossible (only the card's allowed moves accept the drop); the keyboard advance works (→ moves
 * the focused card to its next allowed status; j / k move between cards). WIP counts per column;
 * a move needing a reason asks for it; axe clean.
 */

function mockApi() {
  const posts: { path: string; body: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname.endsWith("/csrf")) return json({ csrfToken: "t" });
    if (init?.method === "POST") {
      posts.push({ path: url.pathname, body: JSON.parse(String(init.body)) });
      return json({ ...engagement(), status: "in_review" });
    }
    if (url.pathname === "/api/v1/practice/engagements")
      return json({ count: 3, counts: {}, engagements: ENGAGEMENTS });
    return json({}, 404);
  });
  return posts;
}

afterEach(() => vi.restoreAllMocks());

it("drops only on allowed columns; forward move skips back moves and cancel", () => {
  const card = ENGAGEMENTS[2]!; // in review
  expect(dropTarget(card, "completed")).toBe("completed");
  expect(dropTarget(card, "in_progress")).toBe("in_progress");
  expect(dropTarget(card, "billed")).toBeNull();
  expect(dropTarget(card, "proposed")).toBeNull();
  expect(forwardMove(card)).toBe("completed");
  expect(forwardMove(engagement({ status: "billed", next: ["cancelled"] }))).toBeNull();
});

it("shows columns with WIP counts and advances a card with →", async () => {
  const posts = mockApi();
  const user = userEvent.setup();
  const { container } = renderWithIntl(<EngagementsScreen practice={PRACTICE} />);
  const column = await screen.findByRole("region", { name: "In progress, 1 engagement" });
  expect(screen.getByRole("region", { name: "Proposed, 1 engagement" })).toBeVisible();
  expect(screen.getByRole("region", { name: "Billed, 0 engagements" })).toBeVisible();
  await expectNoAxeViolations(container);
  const card = within(column).getByRole("button", { name: /ENG-0001/ });
  card.focus();
  await user.keyboard("j");
  expect(screen.getByRole("button", { name: /ENG-0002/ })).toHaveFocus();
  await user.keyboard("k");
  expect(card).toHaveFocus();
  await user.keyboard("{ArrowRight}");
  await waitFor(() => expect(posts).toHaveLength(1));
  expect(posts[0]).toEqual({
    path: `/api/v1/practice/engagements/${ENGAGEMENTS[1]!.id}/transition`,
    body: { to: "in_review", reason: "", meta: {} },
  });
}, 30_000);

it("asks for the reason of a move that needs one", async () => {
  const posts = mockApi();
  const user = userEvent.setup();
  renderWithIntl(<EngagementsScreen practice={PRACTICE} />);
  const proposed = await screen.findByRole("button", { name: /ENG-0003/ });
  proposed.focus();
  await user.keyboard("{ArrowRight}");
  const dialog = await screen.findByRole("dialog", { name: "Move ENG-0003 to Engaged" });
  expect(within(dialog).getByRole("button", { name: "Move" })).toBeDisabled();
  await user.type(within(dialog).getByLabelText("Reason (kept in the activity)"), "Paper letter");
  await user.click(within(dialog).getByRole("button", { name: "Move" }));
  await waitFor(() => expect(posts).toHaveLength(1));
  expect(posts[0]!.body).toEqual({ to: "engaged", reason: "Paper letter", meta: {} });
}, 30_000);
