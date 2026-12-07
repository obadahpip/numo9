import type { Purchase, Shop, ShopServiceDetail } from "./api";

/** Sample shop (P-03): Maple & Pine (Ontario) buys from Lakeview CPA. */
export const ORG = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";
export const YEAR_END = "11111111-2222-4333-8444-555555555555";
export const BOOKKEEPING = "22222222-3333-4444-8555-666666666666";
export const PURCHASE = "33333333-4444-4555-8666-777777777777";

const hst = (amount: string) => [{ key: "hst_on", kind: "hst", name: "HST", rate: "13", amount }];

export const shop: Shop = {
  organisation: ORG,
  can_buy: true,
  bills: "recorded",
  practices: [
    {
      id: "p-1",
      name: "Lakeview CPA",
      onboarded: true,
      services: [
        {
          id: BOOKKEEPING,
          name: "Monthly bookkeeping",
          code: "SVC-001",
          description: "Reconciled books every month",
          billing_type: "monthly",
          unit_label: "",
          quote: {
            unit_price: "350.00",
            quantity: "1.00",
            subtotal: "350.00",
            tax_code: "sales.ON.standard",
            tax_lines: hst("45.50"),
            tax_total: "45.50",
            total: "395.50",
            currency: "CAD",
            province: "ON",
          },
        },
        {
          id: YEAR_END,
          name: "T2 year-end package",
          code: "SVC-002",
          description: "Corporate return and statements",
          billing_type: "one_off",
          unit_label: "",
          quote: {
            unit_price: "1850.00",
            quantity: "1.00",
            subtotal: "1850.00",
            tax_code: "sales.ON.standard",
            tax_lines: hst("240.50"),
            tax_total: "240.50",
            total: "2090.50",
            currency: "CAD",
            province: "ON",
          },
        },
      ],
    },
  ],
};

export const detail: ShopServiceDetail = {
  ...shop.practices[0]!.services[1]!,
  deliverables: [
    { key: "t2", label: "T2 corporate return (filed)", kind: "task" },
    { key: "fs", label: "Financial statements", kind: "document" },
  ],
  practice: { id: "p-1", name: "Lakeview CPA", onboarded: true },
  letter_required: true,
  can_buy: true,
  bills: "recorded",
};

export const purchase: Purchase = {
  id: PURCHASE,
  created_at: "2026-12-06T15:00:00Z",
  service: { id: YEAR_END, name: "T2 year-end package" },
  practice: { id: "p-1", name: "Lakeview CPA" },
  status: "fulfilled",
  status_label: "Paid",
  subtotal: "1850.00",
  tax_lines: hst("240.50"),
  tax_total: "240.50",
  total: "2090.50",
  currency: "CAD",
  failure_message: "",
  fulfilled_at: "2026-12-06T15:01:00Z",
  expires_at: "2026-12-07T15:00:00Z",
  checkout_url: "",
  invoice_number: "INV-0042",
  bill: { outcome: "recorded", number: "BILL-0007", id: "b-1" },
  engagement: { id: "e-1", number: "ENG-0012", status: "engaged" },
};
