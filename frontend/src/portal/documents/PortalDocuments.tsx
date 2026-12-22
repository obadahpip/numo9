"use client";

/**
 * The portal's Documents section (O-05-T13, wireframe o05-643): the engagement letters to sign
 * and signed (O-05-T12), the accountant's document requests — the O-03-T11 `PortalRequestsList`
 * and `PortalChecklist`, embedded with the portal's own pages (drag-drop / camera upload into
 * the organisation's Documents) — and a link to all the organisation's documents. Practice
 * sections explain themselves when no practice serves the organisation.
 */
import { ErrorState } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";
import {
  PortalChecklist,
  PortalRequestsList,
  type RequestPortalPages,
} from "@/practice-requests/PortalChecklist";

import { portalApi, type PortalLetter } from "../api";
import { portalHref } from "../nav";
import { usePortal } from "../PortalShell";
import { ps } from "../shellMessages";
import { pd } from "./messages";

export const PORTAL_REQUEST_PAGES: RequestPortalPages = {
  portalList: (org) => portalHref(org, "documents"),
  portal: (org, id) => portalHref(org, `documents/requests/${id}`),
};

function Letters() {
  const fm = useFormatMessage();
  const { org } = usePortal();
  const [data, setData] = useState<{ pending: PortalLetter[]; signed: PortalLetter[] } | null>(
    null,
  );
  const [failed, setFailed] = useState(false);
  const load = useCallback(() => {
    setFailed(false);
    void portalApi.signatures(org).then((answer) => {
      if (answer.status !== 200) return setFailed(true);
      setData(answer.body);
    });
  }, [org]);
  useEffect(load, [load]);

  const rows = data ? [...data.pending, ...data.signed] : [];
  return (
    <section aria-labelledby="portal-letters" className="flex flex-col gap-3">
      <h2 id="portal-letters" className="text-xl font-bold">
        {fm(pd.signatures)}
      </h2>
      {failed ? (
        <ErrorState title={fm(pd.lettersFailed)} retryLabel={fm(pd.retry)} onRetry={load} />
      ) : data === null ? null : rows.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(pd.noLetters)}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {rows.map((letter) => {
            const pending = letter.status === "sent";
            return (
              <li
                key={letter.id}
                data-letter={letter.status}
                className="flex flex-col gap-1 rounded-lg border border-border p-4 md:flex-row md:items-center md:justify-between"
              >
                <span className="flex flex-col">
                  <span className="font-semibold">
                    {fm(pending ? pd.toSign : pd.signedLetter, { title: letter.engagement.title })}
                  </span>
                  <span className="text-sm text-fg-muted">
                    {fm(pd.letterMeta, {
                      practice: letter.engagement.practice,
                      version: letter.version,
                    })}
                  </span>
                </span>
                <Link
                  href={portalHref(org, `documents/sign/${letter.id}`)}
                  className="flex min-h-touch-target items-center underline"
                >
                  {fm(pending ? pd.openSign : pd.openSigned)}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

export function PortalDocuments() {
  const fm = useFormatMessage();
  const { org, session } = usePortal();
  return (
    <div className="flex flex-col gap-6" data-portal-documents="">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(pd.title)}</h1>
        <Link href={`/o/${org}/documents`} className="text-sm underline">
          {fm(pd.allDocuments)}
        </Link>
      </div>
      {session.practices.length === 0 ? (
        <p className="rounded-md bg-surface-info-subtle p-3 text-sm">{fm(ps.noPractice)}</p>
      ) : null}
      <Letters />
      <PortalRequestsList org={org} pages={PORTAL_REQUEST_PAGES} headingLevel={2} />
    </div>
  );
}

export function PortalRequest({ id }: { id: string }) {
  const { org } = usePortal();
  return <PortalChecklist org={org} requestId={id} pages={PORTAL_REQUEST_PAGES} />;
}
