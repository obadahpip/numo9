"use client";

/**
 * `/portal` (O-05-T02): the organisations whose client portal the person may open. One → straight
 * to its home; several → a list (each a large link); none → an explanation.
 */
import { EmptyState, ErrorState, FullPage, Skeleton } from "@numo9/ui";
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
    <FullPage width="flex max-w-2xl flex-col gap-4">
      <h1 className="page-title">{fm(ps.pickerTitle)}</h1>
      {failed ? (
        <ErrorState title={fm(ps.loadFailed)} retryLabel={fm(ps.retry)} onRetry={load} />
      ) : orgs === null ? (
        <Skeleton className="h-24 w-full" />
      ) : orgs.length === 0 ? (
        <EmptyState title={fm(ps.pickerTitle)} body={fm(ps.pickerEmpty)} headingLevel={2} />
      ) : (
        <>
          <p className="text-base">{fm(ps.pickerIntro)}</p>
          <ul className="flex flex-col gap-3">
            {orgs.map((org) => (
              <li key={org.id}>
                <Link
                  href={portalHref(org.id)}
                  className="n9-press flex min-h-20 flex-col justify-center rounded-lg bg-surface px-6 py-4 hover:bg-tone-note"
                >
                  <span className="figure text-xl">{org.name}</span>
                  <span className="text-sm text-fg-muted">
                    {fm(ps.pickerRole, { role: org.role_label })}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </FullPage>
  );
}
