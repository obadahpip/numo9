import { act, renderHook, waitFor } from "@testing-library/react";
import type { DocumentGridLine } from "@numo9/ui";
import { vi } from "vitest";

import { IntlWrapper } from "@/test/intl";

import { CHAIR, CONSULT, ORG, SERVICE, page, resolved, row, serveJson } from "./fixtures";
import { useItemLines } from "./useItemLines";

/**
 * H-01-T20 — items on document lines: the picker lists the sold items; picking one asks the
 * price resolver (with the customer and date) and fills the line's description, account and
 * price; the hint says where the price came from and, for tracked stock only, that quantities
 * move stock — a service gets no stock hint.
 */
afterEach(() => vi.unstubAllGlobals());

const LINE: DocumentGridLine = {
  id: "l1",
  item: "",
  description: "",
  quantity: "2",
  unitPrice: null,
  discount: "",
  account: null,
  taxCode: null,
};

function setup(answer: unknown) {
  const asked: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw) => {
        const url = new URL(raw, "http://x");
        asked.push(url);
        if (url.pathname.endsWith("/prices/resolve")) return { body: answer };
        return { body: page([row(), SERVICE]) };
      }),
    ),
  );
  let lines: DocumentGridLine[] = [LINE];
  const setLines = (update: (current: DocumentGridLine[]) => DocumentGridLine[]) => {
    lines = update(lines);
  };
  const hook = renderHook(
    () => useItemLines({ org: ORG, side: "sales", contact: "c1", date: "2026-11-30", setLines }),
    { wrapper: IntlWrapper },
  );
  return { hook, asked, lines: () => lines };
}

it("lists the sold items and fills a line from the resolver", async () => {
  const { hook, asked, lines } = setup(resolved());
  await waitFor(() => expect(hook.result.current.items).toHaveLength(2));
  expect(asked[0]?.searchParams.get("sold")).toBe("true");
  act(() => hook.result.current.onItemPick("l1", hook.result.current.items[0]!));
  await waitFor(() => expect(lines()[0]?.unitPrice).toBe("135.00"));
  expect(lines()[0]).toMatchObject({
    item: CHAIR,
    description: "Oak dining chair",
    account: "a-4000",
    quantity: "2",
  });
  const resolve = asked.find((u) => u.pathname.endsWith("/prices/resolve"));
  expect(resolve?.searchParams.get("contact")).toBe("c1");
  expect(resolve?.searchParams.get("date")).toBe("2026-11-30");
  expect(hook.result.current.itemHints.l1).toBe(
    "Tracked stock: quantities move stock once approved · Price: Wholesale price list",
  );
});

it("a service gets no stock hint", async () => {
  const { hook } = setup(
    resolved({
      item: {
        id: CONSULT,
        code: "SV-1",
        name: "Design consultation",
        type: "service",
        is_tracked: false,
        is_service: true,
      },
      price: {
        price: "120.0000",
        currency: "CAD",
        source: "base",
        label: "Base price",
        tax_inclusive: false,
      },
    }),
  );
  await waitFor(() => expect(hook.result.current.items).toHaveLength(2));
  act(() => hook.result.current.onItemPick("l1", hook.result.current.items[1]!));
  await waitFor(() => expect(hook.result.current.itemHints.l1).toBe("Price: Base price"));
});
