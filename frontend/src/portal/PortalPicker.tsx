"use client";

/**
 * `/portal` (O-05-T02): the organisations whose client portal the person may open. One → straight
 * to its home; several → a list (each a large link); none → an explanation.
 */
import { EmptyState, ErrorState, Skeleton } from "@numo9/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { portalApi, type PortalOrganisation } from "./api";
import { portalHref } from "./nav";
import { ps } from "./shellMessages";

export function PortalPicker() {
  const fm = useFormatMessage();
  const router = useRouter();
  const [orgs, setOrgs] = useState<PortalOrganisation[] | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(() => {
    setFailed(false);
    void portalApi.organisations().then((answer) => {
      if (answer.status !== 200 || !Array.isArray(answer.body)) return setFailed(true);
      setOrgs(answer.body);
      const only = answer.body.length === 1 ? answer.body[0] : undefined;
      if (only) router.replace(portalHref(only.id));
    });
  }, [router]);
  useEffect(load, [load]);

  return (
    <main className="mx-auto flex max-w-xl flex-col gap-4 p-4 md:p-6">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(ps.pickerTitle)}</h1>
      {failed ? (
        <ErrorState title={fm(ps.loadFailed)} retryLabel={fm(ps.retry)} onRetry={load} />
      ) : orgs === null ? (
        <Skeleton className="h-24 w-full" />
      ) : orgs.length === 0 ? (
        <EmptyState title={fm(ps.pickerTitle)} body={fm(ps.pickerEmpty)} headingLevel={2} />
      ) : (
        <>
          <p className="text-fg-muted">{fm(ps.pickerIntro)}</p>
          <ul className="flex flex-col gap-3">
            {orgs.map((org) => (
              <li key={org.id}>
                <Link
                  href={portalHref(org.id)}
                  className="flex min-h-touch-target flex-col rounded-lg border border-border p-4 hover:border-border-strong"
                >
                  <span className="font-semibold">{org.name}</span>
                  <span className="text-sm text-fg-muted">
                    {fm(ps.pickerRole, { role: org.role_label })}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </main>
  );
}
