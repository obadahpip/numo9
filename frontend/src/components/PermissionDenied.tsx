"use client";

/**
 * The shared "you can't open this" screen (403): the permission panel of Settings → Users and
 * roles (`PermissionExplain`: what is refused, the permission it needs, who has it, who can give
 * it, **Request access**) for any page the person's role does not include — in place of the
 * page, so nobody is told a refusal "couldn't be loaded — Try again".
 *
 * The explanation comes from `GET /api/v1/o/<org>/my-permissions/explain?permission=<key>`, the
 * same body a refused request carries.
 */
import { EmptyState, ExplainPanel } from "@numo9/ui";
import { useEffect, useState } from "react";

import { apiRequest } from "@/auth/client";
import { PermissionExplain } from "@/components/PermissionExplain";
import { defineMessages, useFormatMessage } from "@/i18n";
import type { ApiError } from "@/settings/users-roles/api";
import { xm } from "@/settings/users-roles/messages";

const messages = defineMessages({
  body: {
    id: "permissions.denied.body",
    defaultMessage:
      "Your role in this organisation doesn't include this page. Ask the owner or an administrator if you need it.",
    description:
      "Permission panel of a page while (or when) the detailed explanation is not available",
  },
  noEmployeeTitle: {
    id: "permissions.noEmployee.title",
    defaultMessage: "You don't have an employee record here",
    description: "My workspace for a person who is not an employee of the organisation",
  },
  noEmployeeBody: {
    id: "permissions.noEmployee.body",
    defaultMessage:
      "My workspace shows an employee's own pay, slips, time off and claims. Ask HR to link your account to your employee record if you work here.",
    description: "My workspace for a person who is not an employee of the organisation",
  },
});

export const explainUrl = (org: string, permission: string) =>
  `/api/v1/o/${encodeURIComponent(org)}/my-permissions/explain?permission=${encodeURIComponent(permission)}`;

export function PermissionDenied({ org, permission }: { org: string; permission: string }) {
  const fm = useFormatMessage();
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    let live = true;
    setError(null);
    void apiRequest<ApiError & { allowed?: boolean }>(explainUrl(org, permission)).then(
      (result) => {
        if (live && result.status === 200 && result.body?.explain) setError(result.body);
      },
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [org, permission]);

  if (error) return <PermissionExplain org={org} error={error} headingLevel={1} />;
  return (
    <ExplainPanel
      kind="permission"
      headingLevel={1}
      title={fm(xm.title)}
      body={fm(messages.body)}
      actions={[]}
    />
  );
}

/** My workspace for someone with no employee record: one empty state, no failing requests. */
export function NoEmployeeRecord() {
  const fm = useFormatMessage();
  return (
    <EmptyState
      headingLevel={1}
      title={fm(messages.noEmployeeTitle)}
      body={fm(messages.noEmployeeBody)}
    />
  );
}
