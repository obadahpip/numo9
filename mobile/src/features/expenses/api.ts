// Y-03-T14…T18: the employee's expense claims (E-04 through the M-06 self-service, organisation in
// the X-Numo9-Org header) — GET/POST /api/v1/me/employee/claims, GET/PATCH …/claims/{id},
// POST …/claims/{id}/submit | /resubmit, GET …/claims/mileage-rate (CRA per-km tiers + your
// kilometres this year); the form's choices: GET /api/v1/o/{org}/expense-claims/categories
// (expense accounts, purchase tax codes + the G-02 default) and the projects of
// GET /api/v1/o/{org}/time-entries/options (J-01, shared with the timesheets). The OpenAPI
// document types the claim bodies as plain objects (numo9.purchases.expense_api claim_row /
// claim_detail), so they are declared here.
import { useQuery } from "@tanstack/react-query";

import { unwrap, type ApiClient, type Schema } from "@/api";
import { useEmployeeOrg } from "@/features/pay/api";
import { orgKey, staleTimeFor, userKey } from "@/query";
import { useApi } from "@/shell/api";

export type ClaimStatus = "draft" | "submitted" | "approved" | "rejected" | "paid";

export interface PersonRef {
  id: string;
  name: string;
}

export interface ClaimRow {
  id: string;
  number: string;
  title: string;
  status: ClaimStatus;
  status_label: string;
  claimant: PersonRef | null;
  submitted_at: string | null;
  currency: string;
  total: string;
  /** Y-03-T14: the reimbursement bill's last payment date once paid. */
  reimbursed_on: string | null;
  /** The reimbursement bill's due date while approved and not paid yet. */
  reimbursement_due: string | null;
}

export interface ClaimList {
  counts: Partial<Record<ClaimStatus, number>>;
  results: ClaimRow[];
}

export interface ClaimLine {
  id: string;
  kind: "receipt" | "mileage";
  date: string;
  description: string;
  account: { id: string; code: string; name: string } | null;
  amount: string;
  project: { id: string; code: string; name: string } | null;
  merchant?: string;
  tax_code?: { id: string; code: string } | null;
  receipt?: { id: string; name: string } | null;
  from_place?: string;
  to_place?: string;
  distance_km?: string;
}

export interface ClaimDetail extends ClaimRow {
  decided_by: PersonRef | null;
  decided_at: string | null;
  rejection_reason: string;
  notes: string;
  lines: ClaimLine[];
  can_edit: boolean;
}

/** The body of POST /claims and PATCH /claims/{id} (E-04 ClaimSerializer). */
export interface ClaimLineInput {
  kind: "receipt" | "mileage";
  date: string;
  description: string;
  account: string | null;
  amount: string;
  merchant: string;
  tax_code: string | null;
  receipt: string | null;
  from_place: string;
  to_place: string;
  distance_km: string | null;
  project: string | null;
}

export interface ClaimInput {
  title: string;
  notes: string;
  lines: ClaimLineInput[];
}

export type MileageRate = Schema<"MobileMileageRate">;

export interface Category {
  id: string;
  code: string;
  name: string;
}

export interface Categories {
  categories: Category[];
  tax_codes: { id: string; code: string; name: string }[];
  default_tax_code: string | null;
}

export interface ProjectOption {
  id: string;
  code: string;
  name: string;
  status: string;
  customer: string | null;
  tasks: { id: string; name: string }[];
}

export interface TimeOptions {
  projects: ProjectOption[];
}

const header = (org: string) => ({ "X-Numo9-Org": org });

export const claimKeys = {
  all: (org: string) => orgKey(org, "me", "employee", "claims"),
  list: (org: string) => orgKey(org, "me", "employee", "claims", "list"),
  claim: (org: string, id: string) => orgKey(org, "me", "employee", "claims", "detail", id),
  rate: (org: string, date: string, claim: string | null) =>
    orgKey(org, "me", "employee", "claims", "mileage-rate", date, claim ?? "new"),
  categories: (org: string) => orgKey(org, "expense-claims", "categories"),
  projects: (org: string) => orgKey(org, "time-entries", "options"),
};

export async function fetchClaims(api: ApiClient, org: string): Promise<ClaimList> {
  const body = await unwrap(
    api.GET("/api/v1/me/employee/claims", { params: { header: header(org) } }),
  );
  return body as unknown as ClaimList;
}

export async function fetchClaim(api: ApiClient, org: string, id: string): Promise<ClaimDetail> {
  const body = await unwrap(
    api.GET("/api/v1/me/employee/claims/{public_id}", {
      params: { header: header(org), path: { public_id: id } },
    }),
  );
  return body as unknown as ClaimDetail;
}

/** Create (no id) or save (id: your draft or rejected claim). */
export async function saveClaim(
  api: ApiClient,
  org: string,
  id: string | null,
  input: ClaimInput,
  headers?: Record<string, string>,
): Promise<ClaimDetail> {
  const body = id
    ? await unwrap(
        api.PATCH("/api/v1/me/employee/claims/{public_id}", {
          params: { header: header(org), path: { public_id: id } },
          body: input as never,
          headers,
        }),
      )
    : await unwrap(
        api.POST("/api/v1/me/employee/claims", {
          params: { header: header(org) },
          body: input as never,
          headers,
        }),
      );
  return body as unknown as ClaimDetail;
}

/** Submit a draft, or send a rejected claim again (a new submission in its history). */
export async function submitClaim(
  api: ApiClient,
  org: string,
  id: string,
  again: boolean,
): Promise<ClaimDetail> {
  const options = { params: { header: header(org), path: { public_id: id } } };
  const body = again
    ? await unwrap(api.POST("/api/v1/me/employee/claims/{public_id}/resubmit", options))
    : await unwrap(api.POST("/api/v1/me/employee/claims/{public_id}/submit", options));
  return body as unknown as ClaimDetail;
}

export function fetchMileageRate(
  api: ApiClient,
  org: string,
  date: string,
  claim: string | null,
): Promise<MileageRate> {
  return unwrap(
    api.GET("/api/v1/me/employee/claims/mileage-rate", {
      params: { header: header(org), query: claim ? { date, claim } : { date } },
    }),
  );
}

export async function fetchCategories(api: ApiClient, org: string): Promise<Categories> {
  const body = await unwrap(
    api.GET("/api/v1/o/{org}/expense-claims/categories", { params: { path: { org } } }),
  );
  return body as unknown as Categories;
}

export async function fetchTimeOptions(api: ApiClient, org: string): Promise<TimeOptions> {
  const body = await unwrap(
    api.GET("/api/v1/o/{org}/time-entries/options", { params: { path: { org } } }),
  );
  return body as unknown as TimeOptions;
}

const none = (what: string) => userKey("me", "employee", "claims", what, "none");

export function useClaims(enabled = true) {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId ? claimKeys.list(orgId) : none("list"),
    queryFn: () => fetchClaims(api, orgId as string),
    enabled: !!orgId && enabled,
    staleTime: staleTimeFor("list"),
  });
}

export function useClaim(id: string | null | undefined) {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId && id ? claimKeys.claim(orgId, id) : none("detail"),
    queryFn: () => fetchClaim(api, orgId as string, id as string),
    enabled: !!orgId && !!id,
    staleTime: staleTimeFor("detail"),
  });
}

export function useMileageRate(date: string | null, claim: string | null) {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId && date ? claimKeys.rate(orgId, date, claim) : none("rate"),
    queryFn: () => fetchMileageRate(api, orgId as string, date as string, claim),
    enabled: !!orgId && !!date,
    staleTime: staleTimeFor("reference"),
  });
}

export function useCategories() {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId ? claimKeys.categories(orgId) : none("categories"),
    queryFn: () => fetchCategories(api, orgId as string),
    enabled: !!orgId,
    staleTime: staleTimeFor("reference"),
  });
}

/** Open projects and their tasks (J-01) — the claim's optional project, the timesheet's choice. */
export function useProjects(enabled = true) {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId ? claimKeys.projects(orgId) : none("projects"),
    queryFn: () => fetchTimeOptions(api, orgId as string),
    enabled: !!orgId && enabled,
    staleTime: staleTimeFor("reference"),
  });
}
