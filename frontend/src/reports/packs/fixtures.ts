/** Fixtures of the management pack tests (K-06-T09, T10). */
import type { PackDefinition, PackRun, Palette } from "./api";

export const PACK_ID = "9a9a9a9a-0000-4000-8000-000000000001";
export const RUN_ID = "7b7b7b7b-0000-4000-8000-000000000002";

export const PALETTE: Palette = {
  sections: [
    {
      key: "report",
      label: "Report",
      description: "",
      options: [
        {
          name: "report",
          kind: "choice",
          default: null,
          choices: ["profit_and_loss", "balance_sheet", "cash_flow"],
          required: true,
        },
        { name: "budget", kind: "text", default: null, choices: [], required: false },
      ],
      feature: null,
      owner: "packs",
      group: "reports",
      available: true,
    },
    {
      key: "kpis",
      label: "Key figures",
      description: "",
      options: [],
      feature: null,
      owner: "packs",
      group: "other",
      available: true,
    },
    {
      key: "commentary",
      label: "Commentary",
      description: "",
      options: [
        { name: "heading", kind: "text", default: null, choices: [], required: false },
        { name: "text", kind: "longtext", default: null, choices: [], required: false },
      ],
      feature: null,
      owner: "packs",
      group: "other",
      available: true,
    },
    {
      key: "financing",
      label: "Financing",
      description: "",
      options: [],
      feature: "finance.loans.read",
      owner: "finance",
      group: "other",
      available: false,
    },
  ],
  reports: [
    { id: "profit_and_loss", name: "Profit and loss", available: true },
    { id: "balance_sheet", name: "Balance sheet", available: true },
    { id: "cash_flow", name: "Cash flow statement", available: true },
  ],
};

export const RUN: PackRun = {
  id: RUN_ID,
  pack: PACK_ID,
  status: "succeeded",
  state: "draft",
  params: { date_from: "2026-01-01", date_to: "2026-12-31", book: "accounting" },
  snapshot_at: "2026-12-05T15:42:07Z",
  pages: 10,
  file_name: "year-end-pack-2026-12-31.pdf",
  file_size: 52000,
  duration_ms: 5400,
  error: null,
  job: null,
  created_at: "2026-12-05T15:42:00Z",
  created_by: { name: "Sam Patel" },
  published_at: null,
  published_by: null,
};

export const PACK: PackDefinition = {
  id: PACK_ID,
  name: "Year-end pack",
  description: "",
  sections: [
    { id: "s1", key: "report", title: "", options: { report: "profit_and_loss", budget: null } },
    { id: "s2", key: "report", title: "", options: { report: "balance_sheet", budget: null } },
    {
      id: "s3",
      key: "commentary",
      title: "",
      options: { heading: "Results", text: "A good year." },
    },
  ],
  options: { cover: true, contents: true, title: "", subtitle: "", branding: "practice" },
  default_params: { period: "last_financial_year", book: "accounting" },
  updated_at: "2026-12-05T15:00:00Z",
  last_run: RUN,
};
