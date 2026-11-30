import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { GATED } from "@/sales/credit-notes/fixtures";
import { renderWithIntl } from "@/test/intl";

import { CATEGORIES, CHAIRS, ORG, SERVICE, page, row, serveJson } from "./fixtures";
import { ItemList } from "./ItemList";

/**
 * H-01-T16 — the items list: rows with the stock and margin badges, the category tree filter
 * (a category's subtree on the server), type and status chips with the active counts, search on
 * the server, the teaching empty state, the locked tracked chip without the Inventory product,
 * the locked panel on a 402, and the `/` and `N` keys.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(handler?: (url: URL) => { status?: number; body: unknown } | undefined) {
  const calls: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw) => {
        const url = new URL(raw, "http://x");
        if (url.pathname.endsWith("/views")) return { body: [] };
        if (url.pathname.endsWith("/categories")) return { body: { results: CATEGORIES } };
        calls.push(url);
        return handler?.(url) ?? { body: page([row(), SERVICE]) };
      }),
    ),
  );
  return calls;
}

it("lists the items with stock and margin badges", async () => {
  serve();
  renderWithIntl(<ItemList org={ORG} />);
  expect(await screen.findByText("Oak dining chair")).toBeInTheDocument();
  expect(screen.getByText("Counted once stock is set up")).toBeInTheDocument();
  expect(screen.getByText("Not stocked")).toBeInTheDocument();
  expect(screen.getByText("38.0 %")).toBeInTheDocument();
  expect(screen.getByText("No price or cost")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "CH-100" })).toHaveAttribute(
    "href",
    `/o/${ORG}/inventory/items/${row().id}`,
  );
});

it("filters by category subtree, type and status on the server", async () => {
  const calls = serve();
  renderWithIntl(<ItemList org={ORG} />);
  const tree = await screen.findByRole("navigation", { name: "Categories" });
  await userEvent.click(within(tree).getByRole("button", { name: "Chairs (1)" }));
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("category")).toBe(CHAIRS));
  const types = screen.getByRole("group", { name: "Item types" });
  expect(within(types).getByRole("button", { name: "All types (2)" })).toBeInTheDocument();
  await userEvent.click(within(types).getByRole("button", { name: "Services (1)" }));
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("type")).toBe("service"));
  await userEvent.click(
    within(screen.getByRole("group", { name: "Item status" })).getByRole("button", {
      name: "Archived",
    }),
  );
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("status")).toBe("archived"));
});

it("searches on the server", async () => {
  const calls = serve();
  renderWithIntl(<ItemList org={ORG} />);
  const box = await screen.findByPlaceholderText("Search name, code, SKU or barcode");
  await userEvent.type(box, "0012345678905");
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("q")).toBe("0012345678905"), {
    timeout: 2000,
  });
});

it("teaches on an empty catalogue", async () => {
  serve(() => ({ body: page([], { type_counts: { tracked: 0, untracked: 0, service: 0 } }) }));
  renderWithIntl(<ItemList org={ORG} />);
  expect(await screen.findByText("No items yet")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Scan a barcode" })).toHaveAttribute(
    "href",
    `/o/${ORG}/inventory/items/new?scan=1`,
  );
});

it("names the tracked chip locked without the Inventory product", async () => {
  serve(() => ({ body: page([SERVICE], { inventory_included: false }) }));
  renderWithIntl(<ItemList org={ORG} />);
  expect(await screen.findByText("Tracked stock (Inventory product)")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Tracked stock \(/ })).not.toBeInTheDocument();
});

it("shows the locked panel on a 402", async () => {
  serve(() => ({ status: 402, body: { ...GATED, feature: "accounting.items_basic.read" } }));
  renderWithIntl(<ItemList org={ORG} />);
  expect((await screen.findAllByText(/Accounting/)).length).toBeGreaterThan(0);
  expect(screen.queryByRole("grid")).not.toBeInTheDocument();
});

it("`/` focuses the search and `N` adds an item", async () => {
  serve();
  const navigate = vi.fn();
  renderWithIntl(<ItemList org={ORG} navigate={navigate} />);
  const box = await screen.findByPlaceholderText("Search name, code, SKU or barcode");
  fireEvent.keyDown(window, { key: "/" });
  expect(box).toHaveFocus();
  box.blur();
  fireEvent.keyDown(window, { key: "n" });
  expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/inventory/items/new`);
});

it("read-only people get no Add item", async () => {
  serve();
  renderWithIntl(<ItemList org={ORG} canManage={false} />);
  expect(await screen.findByText("You can see the items but not change them.")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Add item" })).not.toBeInTheDocument();
});
