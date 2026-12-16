// Y-02-T23: customer lookup — the contacts API (B-01) and the contact's receivables (the AR aging
// row for the contact, Y-02-T23 backend) and statement PDF (B-02):
//
//   GET /o/{org}/contacts?role=customer&q=          search (name with or without accents, email…)
//   GET /o/{org}/contacts/{id}                      the card: email, phone, billing address
//   GET /o/{org}/contacts/{id}/receivables          balance owing, overdue, aging buckets
//   GET /o/{org}/contacts/{id}/statement.pdf        the outstanding statement, to share
import { useQuery } from "@tanstack/react-query";

import { unwrap, type ApiClient } from "@/api";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";

export interface ContactAddress {
  id: string;
  kind: string;
  line1: string;
  line2: string;
  city: string;
  province: string;
  postal_code: string;
  country: string;
}

export interface ContactDetail {
  id: string;
  number: string;
  display_name: string;
  legal_name: string;
  email: string;
  phone: string;
  person: string;
  province: string;
  city: string;
  currency: string;
  roles: string[];
  credit_hold: boolean;
  addresses: ContactAddress[];
}

export interface Receivables {
  contact: { id: string; name: string };
  as_of: string;
  currency: string;
  basis: string;
  balance: string;
  current: string;
  overdue: string;
  buckets: { key: string; label: string; amount: string }[];
  open_documents: number;
}

export const customerKeys = {
  detail: (org: string, id: string) => orgKey(org, "contacts", "detail", id),
  receivables: (org: string, id: string) => orgKey(org, "contacts", "receivables", id),
};

const none = (...parts: string[]) => userKey("customers", "none", ...parts);

export function useContact(org: string | null, id: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: org && id ? customerKeys.detail(org, id) : none("detail"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/contacts/{public_id}", {
          params: { path: { org: org as string, public_id: id as string } },
        }),
      ).then((body) => body as unknown as ContactDetail),
    enabled: !!org && !!id,
    staleTime: STALE_TIMES.detail,
  });
}

export function useReceivables(org: string | null, id: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: org && id ? customerKeys.receivables(org, id) : none("receivables"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/contacts/{public_id}/receivables", {
          params: { path: { org: org as string, public_id: id as string } },
        }),
      ).then((body) => body as unknown as Receivables),
    enabled: !!org && !!id,
    staleTime: STALE_TIMES.detail,
  });
}

/** The outstanding statement as at `asOf` (receivables), as PDF bytes. */
export function fetchStatementPdf(
  api: ApiClient,
  org: string,
  id: string,
  asOf: string,
): Promise<ArrayBuffer> {
  return unwrap(
    api.GET("/api/v1/o/{org}/contacts/{public_id}/statement.pdf", {
      params: {
        path: { org, public_id: id },
        query: { kind: "outstanding", side: "receivables", as_at: asOf },
      },
      parseAs: "arrayBuffer",
    }),
  ).then((body) => body as unknown as ArrayBuffer);
}
