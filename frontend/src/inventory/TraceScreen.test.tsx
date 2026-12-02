import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { ItemTrackingScreen } from "./ItemTrackingScreen";
import { TraceScreen } from "./TraceScreen";
import type { Trace } from "./trackingApi";
import { TrackingSettingsCard } from "./TrackingSettingsCard";

/**
 * H-06-T12 — the traceability report (search, batch trace backward / forward with the recall
 * list, serial chain), the item's Batches/Serials tab with expiry chips, the batch settings card.
 */
afterEach(() => vi.unstubAllGlobals());

const ORG = "acme";
const ITEM_ID = "11111111-1111-4111-8111-111111111111";
const MAIN = { id: "main", code: "MAIN", name: "Main Warehouse" };
const MTL = { id: "mtl", code: "MTL", name: "Montréal Store" };
const STAIN = {
  id: ITEM_ID,
  code: "PT-500",
  name: "Wood stain",
  sku: null,
  base_unit: "ea",
  tracking_mode: "batch" as const,
};
const BATCH = {
  id: "b1",
  number: "L-2311",
  item: STAIN,
  mfg_date: "2026-06-20",
  expiry_date: "2026-12-20",
  expiry_state: "soon" as const,
  on_hand: "20",
  levels: [
    { location: MAIN, qty: "14" },
    { location: MTL, qty: "6" },
  ],
};
const row = (over: Partial<Trace["chain"][number]>): Trace["chain"][number] => ({
  movement: "m",
  date: "2026-07-02",
  type: "receipt",
  qty: "60",
  location: MAIN,
  to_location: null,
  source: {
    type: "purchases.goods_receipt",
    id: "g1",
    label: "Receipt PO-0031",
    url: `/o/x/purchases/orders/p1`,
  },
  contact: { id: "s1", name: "Prairie Coatings Ltd." },
  is_reversal: false,
  reversed: false,
  direction: "backward",
  ...over,
});
const TRACE: Trace = {
  kind: "batch",
  batch: BATCH,
  received: "60",
  chain: [],
  backward: [row({ movement: "m1" })],
  forward: [
    row({
      movement: "m2",
      date: "2026-08-14",
      type: "issue",
      qty: "-24",
      direction: "forward",
      source: {
        type: "sales.invoice_revision",
        id: "r1",
        label: "Invoice INV-0118",
        url: "/o/x/sales/invoices/i1",
      },
      contact: { id: "c1", name: "Cedar Homes Inc." },
    }),
    row({
      movement: "m3",
      date: "2026-09-03",
      type: "transfer_out",
      qty: "6",
      to_location: MTL,
      direction: "forward",
      source: { type: "inventory.transfer", id: "t1", label: "TRF-0007", url: null },
      contact: null,
    }),
  ],
  suppliers: [{ id: "s1", name: "Prairie Coatings Ltd.", qty: "60" }],
  customers: [{ id: "c1", name: "Cedar Homes Inc.", qty: "24" }],
};

describe("TraceScreen", () => {
  it("finds a batch and shows where it came from and where it went", async () => {
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url) => {
          calls.push(url);
          if (url.includes("/batches?")) return { body: { count: 1, results: [BATCH] } };
          return { body: TRACE };
        }),
      ),
    );
    renderWithIntl(<TraceScreen org={ORG} today="2026-12-02" />);
    fireEvent.change(screen.getByLabelText("Number or item code"), { target: { value: "L-2311" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await screen.findByRole("heading", { name: "Batch L-2311 — PT-500 Wood stain" });
    expect(calls).toContain(`/api/v1/o/${ORG}/inventory/batches?q=L-2311&limit=50`);
    expect(calls).toContain(`/api/v1/o/${ORG}/inventory/batches/b1/trace`);
    expect(screen.getByText("2026-12-20 · 18 days")).toBeInTheDocument();
    expect(screen.getByText("Made 2026-06-20 · received 60 · on hand 20")).toBeInTheDocument();
    const back = within(document.querySelector("[data-trace-backward]") as HTMLElement);
    expect(back.getByRole("link", { name: "Receipt PO-0031" })).toHaveAttribute(
      "href",
      `/o/${ORG}/purchases/orders/p1`,
    );
    const forward = within(document.querySelector("[data-trace-forward]") as HTMLElement);
    expect(forward.getByText("Main Warehouse → Montréal Store")).toBeInTheDocument();
    expect(forward.getByText("Cedar Homes Inc.: 24")).toBeInTheDocument();
  });

  it("opens a serial directly and shows its chain", async () => {
    const serialTrace: Trace = {
      kind: "serial",
      serial: {
        id: "s9",
        number: "SN-042",
        item: { ...STAIN, code: "SAW-9", name: "Mitre saw", tracking_mode: "serial" },
        status: "issued",
        location: null,
      },
      origin: row({ movement: "a" }),
      chain: [
        row({ movement: "a" }),
        row({
          movement: "b",
          type: "issue",
          qty: "-1",
          direction: "forward",
          is_reversal: false,
          reversed: true,
        }),
      ],
      backward: [row({ movement: "a" })],
      forward: [],
      suppliers: [],
      customers: [],
    };
    vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: serialTrace }))));
    renderWithIntl(<TraceScreen org={ORG} serial="s9" today="2026-12-02" />);
    await screen.findByRole("heading", { name: "Serial SN-042 — SAW-9 Mitre saw" });
    expect(screen.getByText("Issued · —")).toBeInTheDocument();
    const chain = within(document.querySelector("[data-trace-chain]") as HTMLElement);
    expect(chain.getAllByRole("row")).toHaveLength(3);
    expect(chain.getByText("reversed")).toBeInTheDocument();
  });
});

describe("ItemTrackingScreen", () => {
  it("lists batches per location with expiry chips and trace links", async () => {
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url) => {
          calls.push(url);
          if (url.includes("/batches"))
            return {
              body: {
                count: 1,
                results: [
                  BATCH,
                  {
                    ...BATCH,
                    id: "b0",
                    number: "L-2310",
                    expiry_date: "2026-11-30",
                    expiry_state: "expired",
                    on_hand: "6",
                    levels: [{ location: MAIN, qty: "6" }],
                  },
                ],
              },
            };
          return { body: { ...STAIN, type: "tracked", tracking_locked: null } };
        }),
      ),
    );
    renderWithIntl(<ItemTrackingScreen org={ORG} id={ITEM_ID} today="2026-12-02" />);
    await waitFor(() => expect(document.querySelector("[data-batch-table]")).not.toBeNull());
    expect(calls.some((u) => u.includes(`batches?item=${ITEM_ID}&in_stock=1&limit=500`))).toBe(
      true,
    );
    const rows = screen.getAllByRole("row");
    expect(rows).toHaveLength(4); // header + 2 locations of L-2311 + L-2310
    expect(screen.getAllByText("2026-12-20 · 18 days")).toHaveLength(2);
    expect(screen.getByText("Expired 2026-11-30").closest("[data-expiry]")).toHaveAttribute(
      "data-expiry",
      "expired",
    );
    expect(screen.getAllByRole("link", { name: "Trace L-2311" })[0]).toHaveAttribute(
      "href",
      `/o/${ORG}/inventory/trace?batch=b1`,
    );
    expect(screen.getByRole("link", { name: "Batches/Serials" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    fireEvent.click(screen.getByLabelText("In stock only"));
    await waitFor(() =>
      expect(calls.some((u) => u.endsWith(`batches?item=${ITEM_ID}&limit=500`))).toBe(true),
    );
  });
});

describe("TrackingSettingsCard", () => {
  it("saves the expired-batch policy and the alert days", async () => {
    const sent: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url, init) => {
          if (init?.method === "PUT") {
            sent.push(JSON.parse(String(init.body)));
            return { body: { expired_policy: "block", expiry_alert_days: 45, soon_days: 30 } };
          }
          return { body: { expired_policy: "warn", expiry_alert_days: 30, soon_days: 30 } };
        }),
      ),
    );
    renderWithIntl(<TrackingSettingsCard org={ORG} />);
    fireEvent.click(await screen.findByRole("radio", { name: "Block" }));
    const days = screen.getByLabelText("Expiry alert: days before a batch expires");
    fireEvent.change(days, { target: { value: "45" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("Batch settings saved.");
    expect(sent).toEqual([{ expired_policy: "block", expiry_alert_days: 45 }]);
  });
});
