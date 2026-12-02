import type { Page, Route } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";

/** Mocked API of the assembly specs (H-08-T08, T09): SET-5 Oak dining set built from TB-200,
 * 4 × CH-100, PT-500 (batch-tracked) and HW-12 (back-order allowed), like the H-08 wireframes. */ export const ORG =
  "acme";
export const API = `**/api/v1/o/${ORG}/inventory`;
export const ITEM = "11111111-1111-4111-8111-111111111111";
export const V1 = "21111111-1111-4111-8111-111111111111";
export const V2 = "22222222-2222-4222-8222-222222222222";

export const MAIN = { id: "main", code: "MAIN", name: "Main Warehouse" };
export const MTL = { id: "mtl", code: "MTL", name: "Montréal Store" };
export const LOCATIONS = [
  { ...MAIN, path: "Main Warehouse", is_default: true },
  { ...MTL, path: "Montréal Store", is_default: false },
].map((l) => ({ ...l, status: "active", parent: null, depth: 1, on_hand: "0", items_in_stock: 0 }));

export const ref = (id: string, code: string, name: string, tracking = "none") => ({
  id,
  code,
  name,
  sku: null,
  base_unit: "ea",
  tracking_mode: tracking,
});
export const SET = ref(ITEM, "SET-5", "Oak dining set");
export const TABLE = ref("c-table", "TB-200", "Oak table");
export const CHAIR = ref("c-chair", "CH-100", "Oak dining chair");
export const STAIN = ref("c-stain", "PT-500", "Wood stain", "batch");
export const KIT = ref("c-kit", "HW-12", "Hardware kit");
export const GLUE = ref("c-glue", "GL-1", "Wood glue");
export const ACCOUNT = { id: "acc-5160", code: "5160", name: "Labour absorbed" };

export const row = (r: ReturnType<typeof ref>) => ({
  ...r,
  type: "tracked",
  barcode: null,
  status: "active",
  archived: false,
});

export const line = (
  id: string,
  position: number,
  component: ReturnType<typeof ref>,
  qty: string,
  scrap: string,
  gross: string,
) => ({ id, position, component, qty, scrap_pct: scrap, gross_qty: gross, notes: "" });

export const V1_BODY = {
  id: V1,
  item: SET,
  version: 1,
  effective_from: "2026-11-01",
  status: "active",
  notes: "",
  labour_cost: "25",
  absorption_account: ACCOUNT,
  builds: 14,
  lines: [
    line("l1", 0, TABLE, "1", "0", "1"),
    line("l2", 1, CHAIR, "4", "0", "4"),
    line("l3", 2, STAIN, "0.25", "2", "0.255"),
    line("l4", 3, KIT, "1", "5", "1.05"),
  ],
};

/** The roll-up of the dining set: 450.32 of components + 25.00 labour per set. */
export function rollUp(quantity: string, location = MAIN) {
  const ten = quantity === "10";
  const five = quantity === "5";
  const lines = [
    [
      TABLE,
      "1",
      "0",
      ten ? "10" : five ? "5" : "1",
      "212.4",
      ten ? "2124.00" : five ? "1062.00" : "212.40",
    ],
    [
      CHAIR,
      "4",
      "0",
      ten ? "40" : five ? "20" : "4",
      "57.95",
      ten ? "2318.00" : five ? "1159.00" : "231.80",
    ],
    [
      STAIN,
      "0.25",
      "2",
      ten ? "2.55" : five ? "1.275" : "0.255",
      "11.2",
      ten ? "28.56" : five ? "14.28" : "2.86",
    ],
    [
      KIT,
      "1",
      "5",
      ten ? "10.5" : five ? "5.25" : "1.05",
      "3.1",
      ten ? "32.55" : five ? "16.28" : "3.26",
    ],
  ] as const;
  const totals = ten
    ? ["4502.11", "250.00", "4752.11", "475.211"]
    : five
      ? ["2251.56", "125.00", "2376.56", "475.312"]
      : ["450.32", "25.00", "475.32", "475.32"];
  return {
    bom: V1,
    location,
    quantity,
    lines: lines.map(([component, qty, scrap, needed, unit, cost]) => ({
      component,
      qty,
      scrap_pct: scrap,
      needed,
      unit_cost: unit,
      cost,
    })),
    components: totals[0],
    labour: totals[1],
    total: totals[2],
    unit_cost: totals[3],
  };
}

/** 9 tables, 26 chairs (limiting: 6 sets), 96 stain, 3 kits (back-order allowed). */
export const MAX = {
  bom: V1,
  location: MAIN,
  quantity: "6",
  limiting: CHAIR,
  components: [
    { component: TABLE, on_hand: "9", gross_qty: "1", can_build: "9", backorder_allowed: false },
    { component: CHAIR, on_hand: "26", gross_qty: "4", can_build: "6", backorder_allowed: false },
    {
      component: STAIN,
      on_hand: "96",
      gross_qty: "0.255",
      can_build: "376",
      backorder_allowed: false,
    },
    { component: KIT, on_hand: "3", gross_qty: "1.05", can_build: "2", backorder_allowed: true },
  ],
};

export async function mockItemBasics(page: Page) {
  await mockCsrf(page);
  await page.route(`${API}/items/${ITEM}`, (r) =>
    r.fulfill({
      json: {
        ...row(SET),
        tracking_locked: null,
        base_unit: { id: "u", code: "ea", name: "Each" },
      },
    }),
  );
  await page.route(`${API}/items?*`, (r) =>
    r.fulfill({
      json: {
        results: [SET, TABLE, CHAIR, STAIN, KIT, GLUE].map(row),
        count: 6,
        next_offset: null,
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/accounts?status=active`, (r) =>
    r.fulfill({
      json: {
        count: 1,
        results: [
          {
            ...ACCOUNT,
            type: "expense",
            subtype: "cost_of_sales",
            subtype_label: "Cost of sales",
            depth: 1,
            has_children: false,
            system_role: "",
            is_bank: false,
          },
        ],
      },
    }),
  );
  await page.route(`${API}/locations*`, (r) =>
    r.fulfill({ json: { results: LOCATIONS, counts: { active: 2, archived: 0 } } }),
  );
}

export const quantityOf = (r: Route) =>
  new URL(r.request().url()).searchParams.get("quantity") ?? "1";

export async function mockBoms(page: Page, boms: () => Record<string, unknown>[]) {
  await page.route(`${API}/boms?*`, (r) =>
    r.fulfill({ json: { results: boms().map((b) => ({ ...b, lines: undefined })) } }),
  );
  await page.route(`${API}/boms/*/roll-up?*`, (r) => r.fulfill({ json: rollUp(quantityOf(r)) }));
  await page.route(`${API}/boms/*/max-buildable?*`, (r) => r.fulfill({ json: MAX }));
  await page.route(`${API}/builds?*`, (r) =>
    r.fulfill({ json: { results: [], counts: { draft: 0, posted: 0, reversed: 0 } } }),
  );
}

/** A build of `quantity` dining sets in the H-08 wireframe's numbers (5 sets: 2,376.56). */
export function buildBody(
  quantity: string,
  status: "draft" | "posted" | "reversed",
  extra: Record<string, unknown> = {},
) {
  const r = rollUp(quantity);
  return {
    id: "build-1",
    number: status === "draft" ? "" : "BLD-0001",
    status,
    date: "2026-12-02",
    reference: "",
    notes: "",
    version: 1,
    item: SET,
    bom: { id: V1, version: 1 },
    location: MAIN,
    quantity,
    tracking: {},
    labour_amount: r.labour,
    absorption_account: ACCOUNT,
    components_cost: status === "draft" ? "0.00" : r.components,
    total_cost: status === "draft" ? "0.00" : r.total,
    unit_cost: status === "draft" ? "0" : r.unit_cost,
    journal: null,
    labour_journal: null,
    posted_at: null,
    posted_by: null,
    reversed_at: null,
    reversed_by: null,
    reversal_reason: "",
    reversal_date: null,
    lines: [],
    movements_url: "movements?source_type=inventory.assembly_build&source_id=build-1",
    ...extra,
  };
}
