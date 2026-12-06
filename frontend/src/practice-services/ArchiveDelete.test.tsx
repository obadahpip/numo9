import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { json, PRACTICE, SERVICES } from "./fixtures";
import { ServicesScreen } from "./ServicesScreen";

/**
 * O-01-T13 — archive with an Undo toast; delete refused when the service is referenced. Acceptance:
 * Undo restores the archived service; deleting a used service is refused with the number of
 * engagements (the server's 409 practice.service.in_use message) and offers "Archive instead";
 * an unused one is deleted.
 */

function mockApi({ used = false } = {}) {
  const sent: { method: string; path: string }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://numo9.test");
    const method = init?.method ?? "GET";
    sent.push({ method, path: url.pathname });
    if (url.pathname.endsWith("/csrf")) return json({ csrfToken: "t" });
    if (url.pathname === "/api/v1/practice/services")
      return json({ practice: PRACTICE, count: 2, archived_count: 1, services: SERVICES });
    if (url.pathname.endsWith("/archive"))
      return json({ ...SERVICES[0], archived: method === "POST" });
    if (url.pathname.endsWith("/tax-codes"))
      return json({ registered: true, billing_organisation: null, codes: [] });
    if (url.pathname.endsWith("/service-categories")) return json({ categories: [] });
    if (url.pathname.endsWith("/prices")) return json({ prices: [] });
    if (method === "DELETE" && url.pathname === `/api/v1/practice/services/${SERVICES[0]!.id}`) {
      if (used)
        return json(
          {
            detail:
              "Monthly bookkeeping is on 3 engagements, so it can't be deleted. Archive it instead: it stays on those engagements and can't be bought.",
            code: "practice.service.in_use",
            count: 3,
          },
          409,
        );
      return new Response(null, { status: 204 });
    }
    return json({}, 404);
  });
  return sent;
}

afterEach(() => vi.restoreAllMocks());

async function openEditor(user: ReturnType<typeof userEvent.setup>) {
  renderWithIntl(<ServicesScreen practice={PRACTICE} />);
  await user.click(await screen.findByText("Monthly bookkeeping"));
  return screen.findByRole("dialog", { name: "Edit Monthly bookkeeping" });
}

it("archives with an Undo toast that restores the service", async () => {
  const sent = mockApi();
  const user = userEvent.setup();
  const drawer = await openEditor(user);
  await user.click(within(drawer).getByRole("button", { name: "Archive" }));
  const toast = await screen.findByText("Monthly bookkeeping archived.");
  expect(sent.some((s) => s.method === "POST" && s.path.endsWith("/archive"))).toBe(true);
  const region = toast.closest("li") ?? document.body;
  // fireEvent: the toast's swipe handling needs pointer capture, which jsdom lacks.
  fireEvent.click(within(region as HTMLElement).getByRole("button", { name: "Undo" }));
  await waitFor(() =>
    expect(sent.some((s) => s.method === "DELETE" && s.path.endsWith("/archive"))).toBe(true),
  );
  expect(await screen.findByText("Monthly bookkeeping restored.")).toBeInTheDocument();
}, 30_000);

it("refuses to delete a used service, naming its engagements, and offers to archive", async () => {
  const sent = mockApi({ used: true });
  const user = userEvent.setup();
  const drawer = await openEditor(user);
  await user.click(within(drawer).getByRole("button", { name: "Delete…" }));
  const confirm = await screen.findByRole("dialog", { name: "Delete Monthly bookkeeping?" });
  await user.click(within(confirm).getByRole("button", { name: "Delete service" }));
  const refused = await screen.findByRole("dialog", {
    name: "Monthly bookkeeping can't be deleted",
  });
  expect(refused).toHaveTextContent("is on 3 engagements");
  await user.click(within(refused).getByRole("button", { name: "Archive instead" }));
  await waitFor(() =>
    expect(sent.some((s) => s.method === "POST" && s.path.endsWith("/archive"))).toBe(true),
  );
}, 30_000);

it("deletes an unused service", async () => {
  mockApi();
  const user = userEvent.setup();
  const drawer = await openEditor(user);
  await user.click(within(drawer).getByRole("button", { name: "Delete…" }));
  const confirm = await screen.findByRole("dialog", { name: "Delete Monthly bookkeeping?" });
  await user.click(within(confirm).getByRole("button", { name: "Delete service" }));
  expect(await screen.findByText("Monthly bookkeeping deleted.")).toBeInTheDocument();
}, 30_000);
