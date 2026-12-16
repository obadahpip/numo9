// Y-03-T05…T09: the employee's pay stubs and tax slips — GET /api/v1/me/employee/pay-stubs,
// …/pay-stubs/{id}, …/pay-stubs/{id}/pdf, …/slips, …/slips/{id}, …/slips/{id}/pdf (the M-06
// self-service, organisation in the X-Numo9-Org header). The figures are the server's; the app
// only groups and shows them (amounts stay decimal strings → AmountText / integer cents).
import { useQuery } from "@tanstack/react-query";

import { unwrap, type ApiClient, type Schema } from "@/api";
import { useShell } from "@/features/shell/ShellProvider";
import { orgKey, staleTimeFor, userKey } from "@/query";
import { useApi } from "@/shell/api";

export type PayStubRow = Schema<"MobilePayStub">;
export type PayStubList = Schema<"MobilePayStubList">;
export type PayStubItem = Schema<"MobilePayStubItem">;
export type PayStubDetail = Schema<"MobilePayStubDetail">;
export type SlipRow = Schema<"MobileSlip">;
export type SlipYear = Schema<"MobileSlipYear">;
export type SlipList = Schema<"MobileSlipList">;
export type SlipDetail = Schema<"MobileSlipDetail">;
export type SignedPdf = Schema<"MobileSignedPdf">;

const header = (org: string) => ({ "X-Numo9-Org": org });

export const payKeys = {
  stubs: (org: string) => orgKey(org, "me", "employee", "pay-stubs"),
  stub: (org: string, id: string) => orgKey(org, "me", "employee", "pay-stubs", id),
  slips: (org: string) => orgKey(org, "me", "employee", "slips"),
  slip: (org: string, id: string) => orgKey(org, "me", "employee", "slips", id),
};

export function fetchPayStubs(api: ApiClient, org: string): Promise<PayStubList> {
  return unwrap(api.GET("/api/v1/me/employee/pay-stubs", { params: { header: header(org) } }));
}

export function fetchPayStub(api: ApiClient, org: string, id: string): Promise<PayStubDetail> {
  return unwrap(
    api.GET("/api/v1/me/employee/pay-stubs/{public_id}", {
      params: { header: header(org), path: { public_id: id } },
    }),
  );
}

export function fetchSlips(api: ApiClient, org: string): Promise<SlipList> {
  return unwrap(api.GET("/api/v1/me/employee/slips", { params: { header: header(org) } }));
}

export function fetchSlip(api: ApiClient, org: string, id: string): Promise<SlipDetail> {
  return unwrap(
    api.GET("/api/v1/me/employee/slips/{public_id}", {
      params: { header: header(org), path: { public_id: id } },
    }),
  );
}

/** A 5-minute signed URL of the stub's PDF (`download` → as an attachment). */
export function fetchStubPdf(
  api: ApiClient,
  org: string,
  id: string,
  download: boolean,
): Promise<SignedPdf> {
  return unwrap(
    api.GET("/api/v1/me/employee/pay-stubs/{public_id}/pdf", {
      params: {
        header: header(org),
        path: { public_id: id },
        query: download ? { download: true } : undefined,
      },
    }),
  );
}

/** A 5-minute signed URL of the slip's employee copy (no PDF for an RL-1: 404). */
export function fetchSlipPdf(
  api: ApiClient,
  org: string,
  id: string,
  download: boolean,
): Promise<SignedPdf> {
  return unwrap(
    api.GET("/api/v1/me/employee/slips/{public_id}/pdf", {
      params: {
        header: header(org),
        path: { public_id: id },
        query: download ? { download: true } : undefined,
      },
    }),
  );
}

/** The active organisation of the employee experience (id + time zone). */
export function useEmployeeOrg() {
  const { activeOrg } = useShell();
  return { orgId: activeOrg?.id ?? null, timeZone: activeOrg?.time_zone, org: activeOrg };
}

const none = (what: string) => userKey("me", "employee", what, "none");

export function usePayStubs() {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId ? payKeys.stubs(orgId) : none("pay-stubs"),
    queryFn: () => fetchPayStubs(api, orgId as string),
    enabled: !!orgId,
    staleTime: staleTimeFor("list"),
  });
}

export function usePayStub(id: string | undefined) {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId && id ? payKeys.stub(orgId, id) : none("pay-stub"),
    queryFn: () => fetchPayStub(api, orgId as string, id as string),
    enabled: !!orgId && !!id,
    staleTime: staleTimeFor("document"),
  });
}

export function useSlips() {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId ? payKeys.slips(orgId) : none("slips"),
    queryFn: () => fetchSlips(api, orgId as string),
    enabled: !!orgId,
    staleTime: staleTimeFor("list"),
  });
}

export function useSlip(id: string | undefined) {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId && id ? payKeys.slip(orgId, id) : none("slip"),
    queryFn: () => fetchSlip(api, orgId as string, id as string),
    enabled: !!orgId && !!id,
    staleTime: staleTimeFor("document"),
  });
}
