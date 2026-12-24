"use client";

/**
 * Frame of every self-service screen (M-06): loads `GET …/me` once (who you are here, your
 * access, the sections of the package), shows the shared states — loading, **not linked** (no
 * employee record linked to this sign-in in this organisation: ask HR for an invitation), error
 * with retry — the "employment ended" notice of a terminated employee (stubs and slips until a
 * date), and the self-service navigation. Mobile first: one column, the bottom tab bar on phones
 * (content padded above it), up to 48 rem wide on larger screens. The first visit opens in the
 * employee's language (worker EN / FR) unless the person already chose one (M-06-T12).
 */
import { EmptyState, ErrorState, Skeleton, formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { isMe, meApi, meCode, type Me } from "./api";
import { applyEmployeeLocale } from "./language";
import { snm } from "./messages";
import { SelfServiceNav, type MeTab } from "./SelfServiceNav";

type State =
  | { kind: "loading" }
  | { kind: "ready"; me: Me }
  | { kind: "not_linked" }
  | { kind: "error"; detail: string };

export function useMe(org: string): { state: State; reload: () => void } {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    void meApi
      .me(org)
      .then((result) => {
        if (!live) return;
        if (result.status === 200 && isMe(result.body))
          setState({ kind: "ready", me: result.body });
        else if (meCode(result.body) === "self_service.not_linked")
          setState({ kind: "not_linked" });
        else setState({ kind: "error", detail: String(result.status) });
      })
      .catch(() => live && setState({ kind: "error", detail: "network" }));
    return () => {
      live = false;
    };
  }, [org, tick]);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  return { state, reload };
}

export function SelfServiceFrame({
  org,
  tab,
  children,
}: Readonly<{
  org: string;
  /** The tab to mark; null for pages without one (pay stubs, tax slips). */
  tab: MeTab | null;
  children: (me: Me, reload: () => void) => ReactNode;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { state, reload } = useMe(org);
  const date = (iso: string) => formatDate(iso, { locale, timeZone: "America/Toronto" });
  const language = state.kind === "ready" ? state.me.worker.language : undefined;
  useEffect(() => {
    applyEmployeeLocale(language, locale); // the employee's language by default (M-06-T12)
  }, [language, locale]);

  let body: ReactNode;
  if (state.kind === "loading") {
    body = (
      <div role="status" aria-live="polite" className="grid gap-3" data-me-loading="">
        <span className="sr-only">{fm(snm.loading)}</span>
        <Skeleton height={28} width="40%" />
        <Skeleton shape="block" height={104} />
        <Skeleton shape="block" height={104} />
      </div>
    );
  } else if (state.kind === "not_linked") {
    body = <EmptyState title={fm(snm.notLinkedTitle)} body={fm(snm.notLinkedBody)} compact />;
  } else if (state.kind === "error") {
    body = (
      <ErrorState
        title={fm(snm.errorTitle)}
        body={fm(snm.errorBody)}
        retryLabel={fm(snm.retry)}
        onRetry={reload}
      />
    );
  } else {
    const { me } = state;
    body = (
      <>
        {me.access === "read_only" && me.access_until ? (
          <p
            role="note"
            data-me-ended=""
            className="mb-4 rounded-lg border border-border bg-surface-warning-subtle p-3 text-sm text-fg-warning"
          >
            {fm(snm.ended, {
              lastDay: date(me.worker.termination_date ?? me.access_until),
              until: date(me.access_until),
            })}
          </p>
        ) : null}
        {children(me, reload)}
      </>
    );
  }
  const sections = state.kind === "ready" ? state.me.sections : undefined;
  return (
    <div
      // The normal page width on desktop (the phone-width column is for phones only).
      className="w-full max-w-5xl pb-24 md:pb-6"
      data-self-service=""
    >
      <SelfServiceNav org={org} current={tab} sections={sections} />
      {body}
    </div>
  );
}
