// Y-03-T25: what the employee may still do here, from GET /api/v1/me/employee (`access`:
// "full" | "read_only"; `access_until`; `worker.termination_date`; `sections`). A terminated
// employee keeps reading pay stubs and tax slips until the end of the access period; every other
// section and every write answers 403 `self_service.ended` — the app hides those actions instead
// of letting the person run into the refusal, and shows the banner below.
import { useQuery } from "@tanstack/react-query";

import { PermissionError } from "@/api";
import { employeeQueryKey, fetchEmployee } from "@/features/shell/organisations";
import { useShell } from "@/features/shell/ShellProvider";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";
import { Card, Text } from "@/ui";

/** The 403 code of a self-service write after the employment ended. */
export const SELF_SERVICE_ENDED = "self_service.ended";

export function isSelfServiceEnded(error: unknown): boolean {
  return error instanceof PermissionError && error.reason === SELF_SERVICE_ENDED;
}

export interface EmployeeAccess {
  /** Still loading the self-service summary. */
  loading: boolean;
  /** The employment ended: stubs and slips read-only, nothing else. */
  ended: boolean;
  lastDay: string | null;
  until: string | null;
  sections: Record<string, boolean>;
}

interface AccessBody {
  access?: string;
  access_until?: string | null;
  worker?: { termination_date?: string | null };
  sections?: Record<string, boolean>;
}

export function useEmployeeAccess(): EmployeeAccess {
  const api = useApi();
  const { activeOrg } = useShell();
  const orgId = activeOrg?.id ?? null;
  const query = useQuery({
    queryKey: orgId ? employeeQueryKey(orgId) : userKey("me", "employee", "none"),
    queryFn: () => fetchEmployee(api, orgId as string),
    enabled: !!orgId,
    staleTime: STALE_TIMES.profile,
  });
  const body = (query.data ?? {}) as AccessBody;
  const ended = body.access !== undefined && body.access !== "full";
  return {
    loading: query.isPending,
    ended,
    lastDay: body.worker?.termination_date ?? null,
    until: body.access_until ?? null,
    sections: body.sections ?? {},
  };
}

/** "Your employment ended on …; stubs and slips stay available until …" */
export function EndedBanner({
  access,
  testID = "employment-ended",
}: {
  access: EmployeeAccess;
  testID?: string;
}) {
  const t = useT("selfService.state");
  const te = useT("mobileEmployee.ended");
  const { activeOrg } = useShell();
  const f = useFormat(activeOrg?.time_zone);
  if (!access.ended) return null;
  return (
    <Card tone="subtle" testID={testID}>
      <Text accessibilityRole="alert" variant="bodyStrong">
        {access.lastDay && access.until
          ? t("ended", {
              lastDay: f.date(access.lastDay, { style: "long" }),
              until: f.date(access.until, { style: "long" }),
            })
          : te("title")}
      </Text>
      <Text tone="muted">{te("readOnly")}</Text>
    </Card>
  );
}
