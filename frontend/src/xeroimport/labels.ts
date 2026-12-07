/** Labels shared by the Move to Numo9 screens (T-01-T25 …): export types, date formats, steps. */
import type { MessageDescriptor } from "@/i18n";

import type { DateFormat, ExportType } from "./api";
import { xm } from "./messages";

export const TYPE_LABELS: Record<ExportType, MessageDescriptor> = {
  chart_of_accounts: xm.typeChart,
  contacts: xm.typeContacts,
  items: xm.typeItems,
  sales_invoices: xm.typeSales,
  bills: xm.typeBills,
  manual_journals: xm.typeJournals,
  account_transactions: xm.typeTransactions,
  fixed_assets: xm.typeAssets,
  trial_balance: xm.typeTb,
  aged_receivables: xm.typeAr,
  aged_payables: xm.typeAp,
  tax_rates: xm.typeRates,
  payroll_ytd: xm.typePayroll,
  unknown: xm.typeUnknown,
};

/** "How to export" help per export type (Numo9's own words; no Xero screenshots). */
export const TYPE_HELP: Record<ExportType, MessageDescriptor> = {
  chart_of_accounts: xm.helpList,
  contacts: xm.helpList,
  items: xm.helpList,
  sales_invoices: xm.helpList,
  bills: xm.helpList,
  manual_journals: xm.helpList,
  account_transactions: xm.helpReport,
  fixed_assets: xm.helpList,
  trial_balance: xm.helpReport,
  aged_receivables: xm.helpReport,
  aged_payables: xm.helpReport,
  tax_rates: xm.helpRates,
  payroll_ytd: xm.helpPayroll,
  unknown: xm.helpList,
};

/** The user guide (T-01-T59, docs/user-guide/move-from-xero.md) on the documentation site. */
export const MOVE_GUIDE_URL = "/docs/user-guide/move-from-xero/";

export const DATE_LABELS: Record<DateFormat, MessageDescriptor> = {
  dmy: xm.dmy,
  mdy: xm.mdy,
  ymd: xm.ymd,
  text: xm.text,
};

export const STEPS = ["files", "check", "review", "dry_run", "import", "finalise"] as const;
export type StepKey = (typeof STEPS)[number];

export const STEP_LABELS: Record<StepKey, MessageDescriptor> = {
  files: xm.stepFiles,
  check: xm.stepCheck,
  review: xm.stepReview,
  dry_run: xm.stepDryRun,
  import: xm.stepImport,
  finalise: xm.stepFinalise,
};
