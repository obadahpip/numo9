import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { EngagementsScreen } from "./EngagementsScreen";
import { ENGAGEMENTS, json, PRACTICE } from "./fixtures";

/**
 * O-02-T13 — list view with filters and saved views (wireframe o02-611). Acceptance: a saved view
 * persists per user — it is stored on the server (POST …/engagements/views) and loaded back from
 * there in a new session; filters go to the server as query parameters.
 */

function mockApi(saved: { id: string; name: string; filters: unknown }[] = []) {
  const calls: { method: string; url: string; body: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://numo9.test");
    const method = init?.method ?? "GET";
    calls.push({
      method,
      url: url.pathname + url.search,
      body: init?.body ? JSON.parse(String(init.body)) : null,
    });
    if (url.pathname.endsWith("/csrf")) return json({ csrfToken: "t" });
    if (url.pathname === "/api/v1/practice/engagements/views") {
      if (method === "POST") return json({ id: "v1", ...JSON.parse(String(init!.body)) }, 201);
      return json({ views: saved });
    }
    if (url.pathname === "/api/v1/practice/engagements")
      return json({ count: 3, counts: {}, engagements: ENGAGEMENTS });
    return json({}, 404);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

it("filters on the server and saves the view on the server", async () => {
  const calls = mockApi();
  const user = userEvent.setup();
  const { container } = renderWithIntl(<EngagementsScreen practice={PRACTICE} />);
  await user.click(await screen.findByRole("button", { name: "List" }));
  const table = await screen.findByRole("table");
  expect(within(table).getAllByRole("row")).toHaveLength(4);
  await user.click(screen.getByRole("checkbox", { name: "Only mine" }));
  await user.click(screen.getByRole("checkbox", { name: "In review" }));
  await waitFor(() =>
    expect(
      calls.some((c) => c.url.includes("staff=me") && c.url.includes("status=in_review")),
    ).toBe(true),
  );
  await user.type(screen.getByLabelText("Name of the view"), "My reviews");
  await user.click(screen.getByRole("button", { name: "Save view" }));
  await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
  const post = calls.find((c) => c.method === "POST")!;
  expect(post.body).toEqual({
    practice: PRACTICE,
    name: "My reviews",
    filters: { staff: "me", status: ["in_review"] },
  });
  await expectNoAxeViolations(container);
}, 30_000);

it("a saved view comes back from the server and applies its filters", async () => {
  const calls = mockApi([
    { id: "v1", name: "My reviews", filters: { status: ["in_review"], staff: "me" } },
  ]);
  const user = userEvent.setup();
  renderWithIntl(<EngagementsScreen practice={PRACTICE} />);
  await user.click(await screen.findByRole("button", { name: "List" }));
  const select = await screen.findByLabelText("Saved view");
  await waitFor(() =>
    expect(within(select).getByRole("option", { name: "My reviews" })).toBeTruthy(),
  );
  await user.selectOptions(select, "v1");
  await waitFor(() =>
    expect(
      calls.some((c) => c.url.includes("status=in_review") && c.url.includes("staff=me")),
    ).toBe(true),
  );
  expect(screen.getByRole("checkbox", { name: "Only mine" })).toBeChecked();
}, 30_000);
