// Y-02-T08…T11: the banking reads (numo9.banking, ledger, tax, contacts — the web app's own
// endpoints). Every key is orgKey(org, "banking", …): nothing is shared between organisations.
import { keepPreviousData, useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { unwrap } from "@/api";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";

import {
  asType,
  resultsOf,
  type BankAccountRow,
  type BankTransactionDetail,
  type ContactRow,
  type LedgerAccountRow,
  type RegisterPage,
  type TaxCodeRow,
  type TaxDefault,
  type TransactionKind,
} from "./types";

const NONE = userKey("banking", "none");

export const bankingKey = (orgId: string, ...parts: unknown[]) =>
  orgKey(orgId, "banking", ...parts);

export function useBankAccounts(orgId: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? bankingKey(orgId, "accounts") : NONE,
    queryFn: async () =>
      resultsOf<BankAccountRow>(
        await unwrap(
          api.GET("/api/v1/o/{org}/bank-accounts", { params: { path: { org: orgId as string } } }),
        ),
      ),
    enabled: !!orgId,
    staleTime: STALE_TIMES.live,
  });
}

export interface RegisterFilters {
  direction: "all" | "in" | "out";
  unreconciled: boolean;
  dateFrom: string | null;
  dateTo: string | null;
}

export const NO_FILTERS: RegisterFilters = {
  direction: "all",
  unreconciled: false,
  dateFrom: null,
  dateTo: null,
};

/** Lines per page of the transactions list (infinite scroll). */
export const REGISTER_PAGE = 50;

export function useRegister(orgId: string | null, accountId: string, filters: RegisterFilters) {
  const api = useApi();
  return useInfiniteQuery({
    queryKey: orgId ? bankingKey(orgId, "register", accountId, filters) : NONE,
    queryFn: async ({ pageParam }) =>
      asType<RegisterPage>(
        await unwrap(
          api.GET("/api/v1/o/{org}/bank-accounts/{public_id}/register", {
            params: {
              path: { org: orgId as string, public_id: accountId },
              query: {
                order: "newest",
                limit: REGISTER_PAGE,
                offset: pageParam,
                ...(filters.direction !== "all" ? { direction: filters.direction } : {}),
                ...(filters.unreconciled ? { reconciled: false } : {}),
                ...(filters.dateFrom ? { date_from: filters.dateFrom } : {}),
                ...(filters.dateTo ? { date_to: filters.dateTo } : {}),
              },
            },
          }),
        ),
      ),
    initialPageParam: 0,
    getNextPageParam: (last) => last.next_offset ?? undefined,
    enabled: !!orgId && !!accountId,
    staleTime: STALE_TIMES.list,
    placeholderData: keepPreviousData,
  });
}

export function useBankTransaction(orgId: string | null, id: string) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? bankingKey(orgId, "transaction", id) : NONE,
    queryFn: async () =>
      asType<BankTransactionDetail>(
        await unwrap(
          api.GET("/api/v1/o/{org}/bank-transactions/{public_id}", {
            params: { path: { org: orgId as string, public_id: id } },
          }),
        ),
      ),
    enabled: !!orgId && !!id,
    staleTime: STALE_TIMES.detail,
  });
}

/** Expense accounts for spend money, revenue accounts for receive money (posting accounts only). */
export function useLedgerAccounts(orgId: string | null, kind: TransactionKind) {
  const api = useApi();
  const type = kind === "spend" ? "expense" : "revenue";
  return useQuery({
    queryKey: orgId ? bankingKey(orgId, "ledger-accounts", type) : NONE,
    queryFn: async () =>
      resultsOf<LedgerAccountRow>(
        await unwrap(
          api.GET("/api/v1/o/{org}/accounts", {
            params: { path: { org: orgId as string }, query: { type, status: "active" } },
          }),
        ),
      ).filter((a) => a.type === type && !a.has_children),
    enabled: !!orgId,
    staleTime: STALE_TIMES.reference,
  });
}

/** Tax codes of the transaction's side in effect on its date (expired rates are not offered). */
export function useTaxCodes(orgId: string | null, kind: TransactionKind, date: string) {
  const api = useApi();
  const side = kind === "spend" ? "purchase" : "sales";
  return useQuery({
    queryKey: orgId ? bankingKey(orgId, "tax-codes", side, date) : NONE,
    queryFn: async () =>
      resultsOf<TaxCodeRow>(
        await unwrap(
          api.GET("/api/v1/o/{org}/tax/codes", {
            params: { path: { org: orgId as string }, query: { side, date } },
          }),
        ),
      ).filter((code) => inEffect(code, date) && code.side === side),
    enabled: !!orgId && !!date,
    staleTime: STALE_TIMES.reference,
    placeholderData: keepPreviousData,
  });
}

/** In effect on `date` (the server filters already; this keeps a stale cache honest too). */
export function inEffect(code: TaxCodeRow, date: string): boolean {
  if (code.archived_at) return false;
  if (code.effective_from > date) return false;
  return code.effective_to == null || code.effective_to >= date;
}

export interface TaxDefaultInput {
  kind: TransactionKind;
  date: string;
  account: string | null;
  contact: string | null;
  amount: string | null;
}

/** G-02-T09: the line's default tax code (and its portions for the amount, a preview). */
export function useTaxDefault(orgId: string | null, input: TaxDefaultInput) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? bankingKey(orgId, "tax-default", input) : NONE,
    queryFn: async () =>
      asType<TaxDefault>(
        await unwrap(
          api.GET("/api/v1/o/{org}/bank-transactions/tax-default", {
            params: {
              path: { org: orgId as string },
              query: {
                kind: input.kind,
                date: input.date,
                tax_mode: "inclusive",
                ...(input.account ? { account: input.account } : {}),
                ...(input.contact ? { contact: input.contact } : {}),
                ...(input.amount ? { amount: input.amount } : {}),
              },
            },
          }),
        ),
      ),
    enabled: !!orgId && !!input.account && !!input.date,
    staleTime: STALE_TIMES.detail,
    placeholderData: keepPreviousData,
  });
}

export function useContacts(orgId: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? bankingKey(orgId, "contacts") : NONE,
    queryFn: async () =>
      resultsOf<ContactRow>(
        await unwrap(
          api.GET("/api/v1/o/{org}/contacts", {
            params: { path: { org: orgId as string }, query: { status: "active", limit: 200 } },
          }),
        ),
      ),
    enabled: !!orgId,
    staleTime: STALE_TIMES.reference,
  });
}
