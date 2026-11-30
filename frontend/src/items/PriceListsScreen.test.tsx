import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { CHAIR, ORG, WHOLESALE, page, row, serveJson } from "./fixtures";
import { PriceListsScreen } from "./PriceListsScreen";

/**
 * H-01-T19 — price lists: a list's prices with quantity breaks and dates; a bulk +5 % change
 * previews old and new prices and saves only on Apply; a customer is assigned to the list; a
 * refused price shows the server's reason.
 */
afterEach(() => vi.unstubAllGlobals());

const ENTRY = {
  id: "e1",
  item: { id: CHAIR, code: "CH-100", name: "Oak dining chair" },
  price: "120.0000",
  min_qty: "1",
  valid_from: null,
  valid_to: null,
};
const CAFE = { id: "c1", display_name: "Maple Café", roles: ["customer"] };

function serve() {
  const sent: { path: string; method: string; body: Record<string, unknown> }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
        if (method !== "GET") sent.push({ path: url.pathname, method, body });
        if (url.pathname.endsWith("/bulk-change"))
          return {
            body: {
              applied: body.apply,
              percent: "5",
              count: 1,
              results: [
                {
                  id: "e1",
                  item: ENTRY.item,
                  min_qty: "1",
                  old_price: "120.0000",
                  new_price: "126.0000",
                },
              ],
            },
          };
        if (url.pathname.endsWith(`/price-lists/${WHOLESALE.id}/items`)) {
          if (method === "POST")
            return { status: 400, body: { valid_from: ["CH-100 already has a price then."] } };
          return { body: { results: [ENTRY] } };
        }
        if (url.pathname.endsWith("/price-lists")) return { body: { results: [WHOLESALE] } };
        if (url.pathname.endsWith("/price-list")) return { body: { price_list: WHOLESALE } };
        if (url.pathname.endsWith("/contacts")) return { body: { results: [CAFE], count: 1 } };
        if (url.pathname.endsWith("/inventory/items")) return { body: page([row()]) };
        return { body: { results: [] } };
      }),
    ),
  );
  return sent;
}

it("shows a list's prices and previews a bulk change before applying it", async () => {
  const sent = serve();
  renderWithIntl(<PriceListsScreen org={ORG} />);
  await userEvent.click(await screen.findByRole("button", { name: /Wholesale/ }));
  expect(await screen.findByText("$120.00")).toBeInTheDocument();
  expect(screen.getAllByText("Any date")).toHaveLength(2);
  await userEvent.type(screen.getByLabelText("Change by (%)"), "5");
  await userEvent.click(screen.getByRole("button", { name: "Preview" }));
  expect(await screen.findByText("$126.00")).toBeInTheDocument();
  expect(sent.filter((s) => s.path.endsWith("/bulk-change")).map((s) => s.body.apply)).toEqual([
    false,
  ]);
  await userEvent.click(screen.getByRole("button", { name: "Apply to 1 price" }));
  expect(
    await screen.findByText("1 price changed. The change is in the audit log."),
  ).toBeInTheDocument();
  expect(sent.filter((s) => s.path.endsWith("/bulk-change")).map((s) => s.body.apply)).toEqual([
    false,
    true,
  ]);
});

it("assigns a customer to the list", async () => {
  const sent = serve();
  renderWithIntl(<PriceListsScreen org={ORG} />);
  await userEvent.click(await screen.findByRole("button", { name: /Wholesale/ }));
  await userEvent.selectOptions(await screen.findByLabelText("Customer"), "c1");
  await userEvent.click(screen.getByRole("button", { name: "Assign" }));
  expect(await screen.findByText("Maple Café now buys from Wholesale.")).toBeInTheDocument();
  expect(sent.find((s) => s.method === "PUT")).toMatchObject({
    path: `/api/v1/o/${ORG}/contacts/c1/price-list`,
    body: { price_list: WHOLESALE.id },
  });
});

it("a refused price shows the server's reason", async () => {
  serve();
  renderWithIntl(<PriceListsScreen org={ORG} />);
  await userEvent.click(await screen.findByRole("button", { name: /Wholesale/ }));
  await waitFor(() => expect(screen.getByLabelText("Item")).toBeInTheDocument());
  await userEvent.selectOptions(screen.getByLabelText("Item"), CHAIR);
  await userEvent.type(screen.getByLabelText("Price"), "99");
  await userEvent.click(screen.getByRole("button", { name: "Add price" }));
  expect(
    await screen.findByText("That didn't work: CH-100 already has a price then."),
  ).toBeInTheDocument();
});
