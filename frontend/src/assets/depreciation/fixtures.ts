/**
 * Fixtures of the depreciation-run screens (I-02-T12, T13): Vitest and the Playwright route
 * mocks share them. Amounts are the backend fixtures' (desk 10,000.00 over 84 months from
 * 1 Jul 2026: 595.24 to 30 Nov; van 20 % from 1 Aug: 666.67).
 */
import type { Continuity, PreviewLine, Run, RunList, RunPreview } from "./api";

export const ORG = "maple";
export const FURNITURE = "7a1e5b8c-0000-4000-8000-000000000001";
export const VEHICLES = "7a1e5b8c-0000-4000-8000-000000000002";

export const run = (over: Partial<Run> = {}): Run => ({
  id: "9b2f0000-0000-4000-8000-000000000001",
  period_end: "2026-10-31",
  period_start: "2026-07-01",
  status: "posted",
  status_label: "Posted",
  source: "manual",
  journal: { id: "j-412", number: "JNL-0412", date: "2026-10-31" },
  reversal_journal: null,
  total: "1309.53",
  asset_count: 2,
  posted_at: "2026-11-01T14:00:00Z",
  posted_by: { name: "Ana Nguyen" },
  rolled_back_at: null,
  rolled_back_by: null,
  rollback_reason: "",
  can_roll_back: true,
  ...over,
});

export const runList = (over: Partial<RunList> = {}): RunList => {
  const last = run();
  return {
    results: [last],
    last_run: last,
    default_period_end: "2026-11-30",
    auto_run: false,
    ...over,
  };
};

export function line(index: number, over: Partial<PreviewLine> = {}): PreviewLine {
  const number = `FA-${String(index + 1).padStart(4, "0")}`;
  return {
    asset_id: `asset-${index}`,
    number,
    name: `Asset ${index + 1}`,
    asset_type_id: index % 2 === 0 ? FURNITURE : VEHICLES,
    method: "sl",
    period_start: "2026-11-01",
    period_end: "2026-11-30",
    months: 1,
    opening_accumulated: "100.00",
    amount: "10.00",
    closing_accumulated: "110.00",
    closing_nbv: "890.00",
    catch_up: false,
    ...over,
  };
}

/** A preview of ``count`` assets of 10.00 each, half furniture, half vehicles. */
export function bigPreview(count: number): RunPreview {
  const lines = Array.from({ length: count }, (_, i) => line(i));
  const half = Math.ceil(count / 2);
  const amount = (n: number) => (n * 10).toFixed(2);
  return {
    period_end: "2026-11-30",
    period_start: "2026-11-01",
    total: amount(count),
    asset_count: count,
    catch_up_count: 0,
    last_run: run(),
    by_type: [
      {
        asset_type_id: FURNITURE,
        asset_type: "Furniture and fixtures",
        expense_account: { code: "6500", name: "Amortization of tangible assets" },
        accum_account: { code: "1621", name: "Accumulated amortization — furniture" },
        assets: half,
        amount: amount(half),
        opening_accumulated: amount(half * 10),
        closing_accumulated: amount(half * 11),
        closing_nbv: amount(half * 89),
      },
      {
        asset_type_id: VEHICLES,
        asset_type: "Vehicles",
        expense_account: { code: "6500", name: "Amortization of tangible assets" },
        accum_account: { code: "1641", name: "Accumulated amortization — vehicles" },
        assets: count - half,
        amount: amount(count - half),
        opening_accumulated: amount((count - half) * 10),
        closing_accumulated: amount((count - half) * 11),
        closing_nbv: amount((count - half) * 89),
      },
    ],
    lines,
    skipped: [],
  };
}

export const PREVIEW: RunPreview = {
  ...bigPreview(2),
  total: "1261.91",
  catch_up_count: 1,
  by_type: [
    {
      ...bigPreview(2).by_type[0]!,
      assets: 1,
      amount: "595.24",
      opening_accumulated: "0.00",
      closing_accumulated: "595.24",
      closing_nbv: "9404.76",
    },
    {
      ...bigPreview(2).by_type[1]!,
      assets: 1,
      amount: "666.67",
      opening_accumulated: "0.00",
      closing_accumulated: "666.67",
      closing_nbv: "9333.33",
    },
  ],
  lines: [
    line(0, {
      name: "Reception desk and shelving",
      months: 5,
      period_start: "2026-07-01",
      opening_accumulated: "0.00",
      amount: "595.24",
      closing_accumulated: "595.24",
      closing_nbv: "9404.76",
      catch_up: true,
    }),
    line(1, {
      name: "Delivery van",
      method: "db",
      months: 4,
      period_start: "2026-08-01",
      opening_accumulated: "0.00",
      amount: "666.67",
      closing_accumulated: "666.67",
      closing_nbv: "9333.33",
      catch_up: true,
    }),
  ],
};

export const LOCKED = {
  code: "assets.depreciation.locked",
  detail:
    "GL locked to 30 Jun 2026: depreciation dated 30 Jun 2026 can't be posted or rolled back. Choose a later period end, or ask someone who manages lock dates.",
};

export const CONTINUITY: Continuity = {
  date_from: "2026-01-01",
  date_to: "2026-11-30",
  rows: [
    {
      asset_type_id: FURNITURE,
      asset_type: "Furniture and fixtures",
      cost_account: "1620 Furniture and fixtures",
      accum_account: "1621 Accumulated amortization",
      count: 2,
      opening_cost: "12000.00",
      additions: "6000.00",
      cost_disposals: "0.00",
      closing_cost: "18000.00",
      opening_accum: "400.00",
      charge: "550.00",
      accum_disposals: "0.00",
      closing_accum: "950.00",
      nbv: "17050.00",
      gl_cost: "18000.00",
      gl_accum: "950.00",
      shared: false,
      assets: [
        {
          id: "a1",
          number: "FA-0001",
          name: "Reception desk",
          opening_cost: "12000.00",
          additions: "0.00",
          cost_disposals: "0.00",
          closing_cost: "12000.00",
          opening_accum: "400.00",
          charge: "400.00",
          accum_disposals: "0.00",
          closing_accum: "800.00",
          nbv: "11200.00",
        },
        {
          id: "a2",
          number: "FA-0002",
          name: "Shelving",
          opening_cost: "0.00",
          additions: "6000.00",
          cost_disposals: "0.00",
          closing_cost: "6000.00",
          opening_accum: "0.00",
          charge: "150.00",
          accum_disposals: "0.00",
          closing_accum: "150.00",
          nbv: "5850.00",
        },
      ],
    },
  ],
  totals: {
    opening_cost: "12000.00",
    additions: "6000.00",
    cost_disposals: "0.00",
    closing_cost: "18000.00",
    opening_accum: "400.00",
    charge: "550.00",
    accum_disposals: "0.00",
    closing_accum: "950.00",
    nbv: "17050.00",
  },
  gl_cost: "18000.00",
  gl_accum: "950.00",
  ties: true,
};
