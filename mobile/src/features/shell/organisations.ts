// Y-01-T20 / T21: the person's organisations and the employee check, as queries.
//
//   useOrganisations()        GET /api/v1/me/organisations   key ["u", user, "organisations"]
//   useEmployeeCheck(org)     GET /api/v1/me/employee        key ["u", user, "o", org, "me", "employee"]
import { useQuery } from "@tanstack/react-query";

import { ApiError, NotFoundError, PermissionError, GatedError, unwrap, type Schema } from "@/api";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";

export type MyOrganisation = Schema<"MyOrganisation">;

export const organisationsQueryKey = () => userKey("organisations");

export function useOrganisations(enabled = true) {
  const api = useApi();
  return useQuery({
    queryKey: organisationsQueryKey(),
    queryFn: () => unwrap(api.GET("/api/v1/me/organisations")),
    enabled,
    staleTime: STALE_TIMES.profile,
  });
}

/** The employee view of /api/v1/me/employee the shell reads (the rest belongs to Y-03). */
export interface EmployeeSummary {
  organisation?: { id: string; name: string };
  worker?: { id: string; name: string; status?: string };
  access?: string;
  sections?: Record<string, boolean>;
  cards?: {
    latest_pay?: { id: string; pay_date: string; net?: string | null } | null;
    /** Y-03-T04: the next pay date of the employee's pay schedule (null: none scheduled). */
    next_pay?: {
      pay_date: string;
      period_start?: string;
      period_end?: string;
      schedule?: string;
      frequency?: string;
    } | null;
    vacation?: { policy: { id: string; name: string }; available: string | null } | null;
  };
}

export const employeeQueryKey = (orgId: string) => orgKey(orgId, "me", "employee");

/** Fetch the employee self-service summary of `orgId` (X-Numo9-Org = the active organisation). */
export function fetchEmployee(api: ReturnType<typeof useApi>, orgId: string) {
  return unwrap(
    api.GET("/api/v1/me/employee", { params: { header: { "X-Numo9-Org": orgId } } }),
  ) as Promise<EmployeeSummary>;
}

/**
 * Is the person an employee of `orgId`? 200 → yes; 404 (`self_service.not_linked`), 403 and 402
 * (no HR product) → no. Other errors are thrown (the query retries; the shell treats "unknown" as
 * "no" until it answers).
 */
export async function checkEmployee(
  api: ReturnType<typeof useApi>,
  orgId: string,
): Promise<boolean> {
  try {
    await fetchEmployee(api, orgId);
    return true;
  } catch (error) {
    if (
      error instanceof NotFoundError ||
      error instanceof PermissionError ||
      error instanceof GatedError
    ) {
      return false;
    }
    if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
    throw error;
  }
}

export function useEmployeeCheck(orgId: string | null, enabled: boolean) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? orgKey(orgId, "shell", "is-employee") : userKey("shell", "is-employee"),
    queryFn: () => checkEmployee(api, orgId as string),
    enabled: enabled && !!orgId,
    staleTime: STALE_TIMES.profile,
  });
}
