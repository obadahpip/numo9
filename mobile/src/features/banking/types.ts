// Y-02-T08…T11: the shapes of the banking endpoints the app reads. Their OpenAPI responses are
// untyped objects (the views answer dicts — numo9.banking.api), so these interfaces mirror the
// backend rows field by field (account_row, _register_row, transaction_row, the tax-default
// answer, tax code_row, the chart of accounts _row, contacts) and `asType` narrows the JSON.

/** BankAccountType (numo9.banking.models). */
export type BankAccountKind =
  "chequing" | "savings" | "credit_card" | "line_of_credit" | "loan" | "cash" | "clearing";

/** GET bank-accounts → results[] (numo9.banking.api.account_row). */
export interface BankAccountRow {
  id: string;
  type: BankAccountKind;
  type_label: string;
  display_name: string;
  institution: string;
  currency: string;
  masked_number: string;
  ledger_account: { id: string; code: string; name: string };
  /** Decimal string; the CAD equivalent for a foreign-currency account. */
  ledger_balance: string;
  /** The balance in the account's own currency (foreign-currency accounts only). */
  currency_balance: string | null;
  ledger_currency: string;
  statement_balance: string | null;
  statement_balance_date: string | null;
  is_reconciled_tracking: boolean;
  is_liability: boolean;
  archived_at: string | null;
  transaction_count: number;
  last_activity: string | null;
}

/** GET bank-accounts/<id>/register → results[] (numo9.banking.register). */
export interface RegisterRow {
  id: string;
  date: string;
  journal: { id: string; number: string; type: string };
  status: "posted" | "reversed" | string;
  contact: { id: string; name: string } | null;
  description: string;
  reference: string;
  /** The bank transaction (spend / receive money) the line comes from, if any. */
  transaction: string | null;
  voided: boolean;
  received: string | null;
  spent: string | null;
  balance: string;
  reconciled: boolean;
}

export interface RegisterPage {
  account: BankAccountRow;
  results: RegisterRow[];
  count: number;
  offset: number;
  next_offset: number | null;
}

export type TransactionKind = "spend" | "receive";

/** GET bank-transactions/<id> (numo9.banking.api.transaction_row, lines=True). */
export interface BankTransactionDetail {
  id: string;
  kind: TransactionKind | string;
  bank_account: { id: string; name: string };
  date: string;
  contact: { id: string; name: string } | null;
  reference: string;
  tax_mode: "exclusive" | "inclusive" | "no_tax";
  subtotal: string;
  tax_total: string;
  total: string;
  status: "posted" | "voided" | string;
  voided_at: string | null;
  journal: { id: string; number: string } | null;
  override: { reason: string; by: string } | null;
  lines?: {
    line: number;
    account: { id: string; code: string };
    description: string;
    amount: string;
    net: string;
    tax_amount: string;
    tax_code: string;
    taxes: { role: string; amount: string; recoverable: boolean }[];
  }[];
}

/** GET bank-transactions/tax-default (G-02-T09). */
export interface TaxDefault {
  code: string;
  name: string;
  version: number | null;
  source: string;
  explanation: string;
  params: Record<string, unknown>;
  province: string;
  flags: string[];
  warnings: string[];
  taxes: { role: string; amount: string; recoverable: boolean }[];
}

/** GET tax/codes → results[] (numo9.tax.api.code_row). */
export interface TaxCodeRow {
  id: string;
  code: string;
  version: number;
  name: string;
  side: "sales" | "purchase";
  type: string;
  type_label: string;
  province: string;
  effective_from: string;
  effective_to: string | null;
  expired: boolean;
  archived_at: string | null;
  rate: string;
}

/** GET accounts → results[] (numo9.ledger.accounts_api._row). */
export interface LedgerAccountRow {
  id: string;
  code: string;
  name: string;
  type: "asset" | "liability" | "equity" | "revenue" | "expense";
  subtype: string;
  subtype_label: string;
  has_children: boolean;
  is_bank: boolean;
  status: string;
  default_tax_key: string;
}

/** GET contacts → results[]. */
export interface ContactRow {
  id: string;
  display_name: string;
  roles?: string[];
}

/** The F-07 shortfall of a refused posting (numo9.ledger.cash_guard.Projection.as_dict). */
export interface Shortfall {
  account: { id: string; label: string };
  change: string;
  at_date: string;
  date: string;
  lowest: string;
  lowest_on: string;
  message: string;
  action?: "warn" | "block";
  account_type?: string;
  remedies?: unknown[];
}

/** Narrow an untyped JSON answer to the interface above (the shapes are the backend's rows). */
export function asType<T>(value: unknown): T {
  return value as T;
}

/** `{ results: [...] }` → the rows (an absent list is empty). */
export function resultsOf<T>(value: unknown): T[] {
  if (
    value &&
    typeof value === "object" &&
    Array.isArray((value as { results?: unknown }).results)
  ) {
    return (value as { results: T[] }).results;
  }
  return [];
}
