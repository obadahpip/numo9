/** Fixtures of the items suites (H-01-T16…T20). */
import type {
  Category,
  Item,
  ItemListPage,
  ItemRow,
  PriceList,
  ResolvedLine,
  UnitRow,
} from "./api";

export { serveJson } from "@/banking/fixtures";

export const ORG = "acme";
export const CHAIR = "11111111-0000-4000-8000-000000000001";
export const CONSULT = "11111111-0000-4000-8000-000000000002";
export const FURNITURE = "22222222-0000-4000-8000-000000000001";
export const CHAIRS = "22222222-0000-4000-8000-000000000002";

export function row(over: Partial<ItemRow> = {}): ItemRow {
  return {
    id: CHAIR,
    code: "CH-100",
    name: "Oak dining chair",
    type: "tracked",
    sku: "CH-100-OAK",
    barcode: "0012345678905",
    category: { id: CHAIRS, name: "Chairs", depth: 2 },
    sales_price: "150.0000",
    purchase_price: "93.0000",
    is_sold: true,
    is_purchased: true,
    status: "active",
    archived: false,
    on_hand: null,
    margin_pct: "38.0",
    image: null,
    thumbnail: null,
    updated_at: "2026-11-30T10:00:00Z",
    ...over,
  };
}

export const SERVICE = row({
  id: CONSULT,
  code: "SV-1",
  name: "Design consultation",
  type: "service",
  sku: null,
  barcode: null,
  category: null,
  sales_price: "120.0000",
  purchase_price: null,
  margin_pct: null,
});

export function page(results: ItemRow[], over: Partial<ItemListPage> = {}): ItemListPage {
  return {
    results,
    count: results.length,
    next_offset: null,
    type_counts: { tracked: 1, untracked: 0, service: 1 },
    inventory_included: true,
    ...over,
  };
}

export const CATEGORIES: Category[] = [
  {
    id: FURNITURE,
    name: "Furniture",
    full_name: "Furniture",
    depth: 1,
    sort: 0,
    parent: null,
    item_count: 1,
  },
  {
    id: CHAIRS,
    name: "Chairs",
    full_name: "Furniture → Chairs",
    depth: 2,
    sort: 0,
    parent: FURNITURE,
    item_count: 1,
  },
];

export function item(over: Partial<Item> = {}): Item {
  return {
    ...row(),
    description: "",
    sales_account: { id: "a-4000", code: "4000", name: "Sales" },
    purchase_account: { id: "a-5000", code: "5000", name: "Cost of goods sold" },
    inventory_account: { id: "a-1500", code: "1500", name: "Inventory" },
    cogs_account: { id: "a-5000", code: "5000", name: "Cost of goods sold" },
    sales_tax_code: null,
    purchase_tax_code: null,
    sales_tax_key: "",
    purchase_tax_key: "",
    custom_fields: {},
    image_urls: null,
    archived_at: null,
    created_at: "2026-11-01T10:00:00Z",
    category_path: [],
    ...over,
  };
}

export const WHOLESALE: PriceList = {
  id: "33333333-0000-4000-8000-000000000001",
  name: "Wholesale",
  currency: "CAD",
  tax_inclusive: false,
  is_default: false,
  item_count: 1,
  customer_count: 0,
};

export function resolved(over: Partial<ResolvedLine> = {}): ResolvedLine {
  return {
    item: {
      id: CHAIR,
      code: "CH-100",
      name: "Oak dining chair",
      type: "tracked",
      is_tracked: true,
      is_service: false,
    },
    description: "Oak dining chair",
    account: { id: "a-4000", code: "4000", name: "Sales" },
    tax_code: null,
    tax_key: "",
    price: {
      price: "135.0000",
      currency: "CAD",
      source: "price_list",
      label: "Wholesale price list",
      tax_inclusive: false,
    },
    ...over,
  };
}

// ---- units of measure (H-02) --------------------------------------------------------------------

export function unitRow(
  code: string,
  name: string,
  dimension: UnitRow["dimension"],
  over: Partial<UnitRow> = {},
): UnitRow {
  return {
    id: `unit-${code}`,
    code,
    name,
    name_i18n: { "en-ca": name },
    dimension,
    is_system: true,
    position: 0,
    aliases: [name.toLowerCase(), `${name.toLowerCase()}s`],
    in_use: { items: 0, lines: 0 },
    conversions: [],
    ...over,
  };
}

export const UNITS: UnitRow[] = [
  unitRow("ea", "Each", "count", { in_use: { items: 212, lines: 640 }, aliases: ["each", "pcs"] }),
  unitRow("box", "Box", "count", { in_use: { items: 18, lines: 41 }, aliases: ["boxes", "bx"] }),
  unitRow("case", "Case", "count", { in_use: { items: 6, lines: 12 }, aliases: ["cases", "cs"] }),
  unitRow("dz", "Dozen", "count", { conversions: ["1 dz = 12 ea"] }),
  unitRow("kg", "Kilogram", "mass", { conversions: ["1 kg = 1000 g"] }),
  unitRow("g", "Gram", "mass", { conversions: ["1 kg = 1000 g"] }),
  unitRow("L", "Litre", "volume"),
  unitRow("h", "Hour", "time", { aliases: ["hour", "hours", "hr"] }),
];
