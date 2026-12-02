import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { CHAIR, ORG, item, serveJson } from "./fixtures";
import { ItemEditor, fieldErrors, inputOf, valuesOf } from "./ItemEditor";

/**
 * H-01-T17 — the item editor: the basics first with the type chooser and its descriptions; a
 * tracked item on a fresh organisation shows the account preview card and saving confirms it
 * (`provision_accounts`); the type lock (409) lands on the type; Ctrl+Enter saves; tracked stock
 * is locked without the Inventory product; a service never sends inventory / COGS accounts.
 */
afterEach(() => vi.unstubAllGlobals());

const PREVIEW = {
  needs_confirmation: true,
  accounts: [
    {
      role: "inventory",
      action: "create",
      code: "1500",
      name: "Inventory",
      gifi: "1121",
      account: null,
    },
    {
      role: "cogs",
      action: "create",
      code: "5000",
      name: "Cost of goods sold",
      gifi: "8320",
      account: null,
    },
  ],
};

function serve(
  handler: (url: URL, init?: RequestInit) => { status?: number; body: unknown } | undefined,
) {
  const sent: { url: URL; method: string; body: Record<string, unknown> }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        if (method !== "GET")
          sent.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : {} });
        const answer = handler(url, init);
        if (answer) return answer;
        if (url.pathname.endsWith("/account-preview")) return { body: PREVIEW };
        return { body: { results: [] } };
      }),
    ),
  );
  return sent;
}

it("starts with the basics and describes each type", async () => {
  serve(() => undefined);
  renderWithIntl(<ItemEditor org={ORG} />);
  expect(await screen.findByLabelText("Name")).toBeInTheDocument();
  expect(screen.getByLabelText("Code")).toBeInTheDocument();
  expect(
    screen.getByText("Numo9 counts it and posts the cost of goods sold when you sell it."),
  ).toBeInTheDocument();
  expect(screen.getByText("Work or time you bill. Never affects stock.")).toBeInTheDocument();
  expect(screen.getByText("Identifiers").closest("details")).not.toHaveAttribute("open");
});

it("a first tracked item shows the accounts it creates and saving confirms them", async () => {
  const navigate = vi.fn();
  const sent = serve((url, init) =>
    init?.method === "POST" && url.pathname.endsWith("/inventory/items")
      ? { status: 201, body: item() }
      : undefined,
  );
  renderWithIntl(<ItemEditor org={ORG} navigate={navigate} />);
  await userEvent.type(await screen.findByLabelText("Name"), "Oak dining chair");
  await userEvent.type(screen.getByLabelText("Code"), "CH-100");
  await userEvent.click(screen.getByRole("radio", { name: /Tracked stock/ }));
  expect(await screen.findByText("Saving creates these accounts:")).toBeInTheDocument();
  expect(screen.getByText("1500 Inventory")).toBeInTheDocument();
  expect(screen.getByText("5000 Cost of goods sold")).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Sale price"), "150");
  await userEvent.click(screen.getByRole("button", { name: "Save item" }));
  await waitFor(() => expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/inventory/items/${CHAIR}`));
  const body = sent.find((s) => s.method === "POST")?.body ?? {};
  expect(body).toMatchObject({
    name: "Oak dining chair",
    code: "CH-100",
    type: "tracked",
    sales_price: "150",
    provision_accounts: true,
  });
});

it("the type lock lands on the type field", async () => {
  serve((url, init) => {
    if (url.pathname.endsWith(`/items/${CHAIR}`) && init?.method === "PATCH")
      return {
        status: 409,
        body: {
          code: "inventory.item.type_locked",
          field: "type",
          detail: "CH-100 has stock movements, so it stays tracked stock. Archive it instead.",
        },
      };
    if (url.pathname.endsWith(`/items/${CHAIR}`)) return { body: item() };
    return undefined;
  });
  renderWithIntl(<ItemEditor org={ORG} id={CHAIR} />);
  await userEvent.click(await screen.findByRole("radio", { name: /Service/ }));
  fireEvent.keyDown(window, { key: "Enter", ctrlKey: true });
  expect(
    await screen.findByText(
      "CH-100 has stock movements, so it stays tracked stock. Archive it instead.",
    ),
  ).toBeInTheDocument();
});

it("tracked stock is locked without the Inventory product", async () => {
  serve(() => undefined);
  renderWithIntl(<ItemEditor org={ORG} inventoryIncluded={false} />);
  expect(await screen.findByRole("radio", { name: /Tracked stock/ })).toBeDisabled();
  expect(
    screen.getByText(
      "Tracked stock is part of the Inventory product, which isn't in this package.",
    ),
  ).toBeInTheDocument();
});

it("maps values, input and refusals", () => {
  const values = valuesOf(item());
  expect(values.sales_price).toBe("150");
  expect(inputOf({ ...values, type: "service" })).toMatchObject({
    inventory_account: null,
    cogs_account: null,
  });
  expect(inputOf({ ...values, sku: " ", barcode: "" })).toMatchObject({ sku: null, barcode: null });
  expect(fieldErrors({ sku: ["SKU ch-100 is already used by CH-100."] })).toEqual({
    sku: "SKU ch-100 is already used by CH-100.",
  });
});

it("H-06: the tracking mode is sent for tracked stock only and its lock is a field error", () => {
  const values = {
    ...valuesOf(item()),
    type: "tracked" as const,
    tracking_mode: "serial" as const,
  };
  expect(inputOf(values)).toMatchObject({ tracking_mode: "serial" });
  expect(inputOf({ ...values, type: "service" })).toMatchObject({ tracking_mode: "none" });
  expect(
    fieldErrors({
      code: "inventory.item.tracking_locked",
      detail: "CH-100 Oak dining chair has stock movements, so its tracking can't change.",
    }),
  ).toEqual({
    tracking_mode: "CH-100 Oak dining chair has stock movements, so its tracking can't change.",
  });
});
