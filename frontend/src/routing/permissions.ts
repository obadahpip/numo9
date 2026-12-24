/**
 * The permission a page below `/o/:org/` needs to be opened at all — one table for the sidebar
 * (a page the person can't open is not listed), the route guard (the shared permission panel in
 * place of the page, never "couldn't be loaded — Try again") and the home widgets.
 *
 * A section (`sales`) lists every view permission of its module: any one of them opens the
 * section's own pages; the well-known pages below it name exactly the permission their API
 * checks. A page that is not listed is open to everyone in the organisation (the API decides).
 * The backend stays the authority: this table only decides what is offered.
 */
const ROUTE_NEEDS: readonly (readonly [string, readonly string[]])[] = [
  ["sales", ["sales.invoices.view", "sales.quotes.view", "sales.payments.view"]],
  ["sales/invoices", ["sales.invoices.view"]],
  ["sales/quotes", ["sales.quotes.view"]],
  ["sales/payments", ["sales.payments.view"]],
  [
    "purchases",
    [
      "purchases.bills.view",
      "purchases.orders.view",
      "purchases.expenses.view",
      "documents.capture.view",
    ],
  ],
  ["purchases/bills", ["purchases.bills.view"]],
  ["purchases/orders", ["purchases.orders.view"]],
  ["purchases/capture", ["documents.capture.view"]],
  ["banking", ["accounting.banking.view"]],
  ["contacts", ["contacts.contacts.view"]],
  [
    "accounting",
    [
      "accounting.accounts.view",
      "accounting.journals.view",
      "accounting.assurance.view",
      "accounting.budgets.view",
      "accounting.sheets.view",
      "accounting.period_close.view",
      "accounting.conversion.view",
    ],
  ],
  ["accounting/chart-of-accounts", ["accounting.accounts.view"]],
  ["accounting/journals", ["accounting.journals.view"]],
  ["accounting/period-close", ["accounting.period_close.view"]],
  ["accounting/assurance", ["accounting.assurance.view"]],
  ["accounting/budgets", ["accounting.budgets.view"]],
  ["accounting/sheets", ["accounting.sheets.view"]],
  ["accounting/conversion", ["accounting.conversion.view"]],
  [
    "tax",
    [
      "tax.returns.view",
      "tax.corporate.view",
      "tax.cca.view",
      "tax.gifi.view",
      "tax.payments.view",
      "tax.codes.view",
    ],
  ],
  ["tax/returns", ["tax.returns.view"]],
  ["tax/corporate", ["tax.corporate.view"]],
  ["tax/cca", ["tax.cca.view"]],
  ["tax/gifi", ["tax.gifi.view"]],
  ["tax/payments", ["tax.payments.view"]],
  [
    "inventory",
    [
      "inventory.items.view",
      "inventory.stock.view",
      "inventory.analytics.view",
      "inventory.pricing.view",
    ],
  ],
  [
    "payroll",
    [
      "payroll.runs.view",
      "payroll.remittances.view",
      "payroll.roe.view",
      "payroll.yearend.view",
      "payroll.items.view",
    ],
  ],
  ["payroll/runs", ["payroll.runs.view"]],
  ["payroll/remittances", ["payroll.remittances.view"]],
  ["payroll/roe", ["payroll.roe.view"]],
  ["payroll/year-end", ["payroll.yearend.view"]],
  ["people", ["hr.worker.view", "hr.documents.view", "hr.leave.view"]],
  ["people/employees", ["hr.worker.view"]],
  ["projects", ["accounting.projects.view", "accounting.time.view", "accounting.time.own"]],
  ["finance", ["finance.loans.view", "finance.credit_terms.view"]],
  ["finance/loans", ["finance.loans.view"]],
  ["finance/credit-terms", ["finance.credit_terms.view"]],
  ["reports", ["reports.reports.view", "reports.kpis.view"]],
  ["reports/kpis", ["reports.kpis.view"]],
  ["documents", ["documents.file.view"]],
];

/** Pages of the person's own employee record (My workspace). */
export const SELF_SERVICE_PATH = "me";

const clean = (path: string) => path.replace(/^\/+|\/+$/g, "");

const under = (path: string, base: string) => path === base || path.startsWith(`${base}/`);

/**
 * The view permissions of a page (`sales/invoices/7` → `["sales.invoices.view"]`): the person
 * needs one of them. `undefined` — nothing to check here.
 */
export function routeNeeds(pagePath: string): readonly string[] | undefined {
  const path = clean(pagePath);
  let best: readonly [string, readonly string[]] | undefined;
  for (const entry of ROUTE_NEEDS) {
    if (under(path, entry[0]) && (!best || entry[0].length > best[0].length)) best = entry;
  }
  return best?.[1];
}

export function isSelfServicePath(pagePath: string): boolean {
  return under(clean(pagePath), SELF_SERVICE_PATH);
}

export interface RouteAccess {
  canAny: (keys: readonly string[]) => boolean;
  employee: boolean;
}

/** Whether the person may open the page (sidebar listing and route guard). */
export function canOpenRoute(pagePath: string, access: RouteAccess): boolean {
  if (isSelfServicePath(pagePath)) return access.employee;
  const needs = routeNeeds(pagePath);
  return needs === undefined || access.canAny(needs);
}

/** Settings is offered to people who manage or may read something there. */
export const SETTINGS_NEEDS: readonly string[] = [
  "organisation.settings.manage",
  "organisation.members.view",
  "organisation.billing.view",
  "roles.role.view",
];
