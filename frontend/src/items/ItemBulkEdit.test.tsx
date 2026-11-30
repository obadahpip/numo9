import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { CATEGORIES, CHAIRS, ORG, serveJson } from "./fixtures";
import { ItemBulkEdit } from "./ItemBulkEdit";

/**
 * H-01-T22 — bulk edit bar: sets the chosen category on the selected items as a job, polls it,
 * shows the totals and the items it couldn't change with their reasons.
 */
afterEach(() => vi.unstubAllGlobals());

it("runs the job and shows a result per item", async () => {
  const posted: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        if (url.pathname.endsWith("/categories")) return { body: { results: CATEGORIES } };
        if (url.pathname.endsWith("/items/bulk")) {
          posted.push(JSON.parse(String(init?.body)));
          return {
            status: 202,
            body: { id: "j1", status: "queued", done: false, counts: null, rows: [] },
          };
        }
        return {
          body: {
            id: "j1",
            status: "succeeded",
            done: true,
            counts: { succeeded: 1, skipped: 0, failed: 1 },
            rows: [
              { id: "a", label: "CH-100 Oak chair", outcome: "succeeded", message: "" },
              {
                id: "b",
                label: "SV-1 Consult",
                outcome: "failed",
                message: "Services can't hold stock.",
              },
            ],
          },
        };
      }),
    ),
  );
  const onDone = vi.fn();
  renderWithIntl(<ItemBulkEdit org={ORG} ids={["a", "b"]} onDone={onDone} />);
  await screen.findByRole("option", { name: "Furniture → Chairs" });
  await userEvent.selectOptions(screen.getByLabelText("New value"), CHAIRS);
  await userEvent.click(screen.getByRole("button", { name: "Apply to 2 items" }));
  expect(posted[0]).toEqual({
    action: "category",
    items: ["a", "b"],
    values: { category: CHAIRS },
  });
  expect(
    await screen.findByText("1 changed · 0 already so · 1 not changed", {}, { timeout: 3000 }),
  ).toBeInTheDocument();
  expect(screen.getByText("SV-1 Consult: Services can't hold stock.")).toBeInTheDocument();
  expect(onDone).toHaveBeenCalled();
});
