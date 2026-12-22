"use client";

/**
 * The client portal's shell (O-05-T02, wireframes o05-640 / o05-641): the organisation switcher
 * (only organisations whose portal the person may open), the six navigation items with their
 * counts as text, the person and their role, and the page. Mobile first: under `md` the navigation
 * is a drawer behind the menu button; every target is at least 44 px.
 *
 * Guard: the shell asks `GET o/<org>/portal/session`; a 404 (no portal access — or no such
 * organisation, the two are never told apart) renders the not-found state, never the page.
 * The session (and counts set by the home screen) is shared with the sections through
 * `usePortal()`.
 */
import { BUTTON_BASE, cn, ErrorState, ExplainPanel, OrgSwitcher, Skeleton } from "@numo9/ui";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useLocale } from "next-intl";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { useFormatMessage } from "@/i18n";
import { LOCALE_COOKIE } from "@/i18n/locales";
import { loadMyOrganisations } from "@/org/myOrganisations";
import { applyEmployeeLocale } from "@/selfservice/language";

import { portalApi, type PortalOrganisation, type PortalSession } from "./api";
import { PORTAL_NAV, PORTAL_ROOT, portalHref, sectionOf, type PortalSection } from "./nav";
import { ps } from "./shellMessages";
import { pw } from "./viewAsMessages";

export type PortalCounts = Partial<Record<PortalSection, number>>;

export interface PortalContextValue {
  org: string;
  session: PortalSession;
  counts: PortalCounts;
  setCounts: (counts: PortalCounts) => void;
  /** Ask the session again (after "view as client" ends, a role change…). */
  reload: () => void;
}

const PortalContext = createContext<PortalContextValue | null>(null);

export function usePortal(): PortalContextValue {
  const value = useContext(PortalContext);
  if (value === null) throw new Error("usePortal() outside <PortalShell>");
  return value;
}

/** For components that also render outside the portal (the O-03 checklist page). */
export function useOptionalPortal(): PortalContextValue | null {
  return useContext(PortalContext);
}

type Load =
  | { kind: "loading" }
  | { kind: "ready"; session: PortalSession }
  | { kind: "notFound" }
  | { kind: "error" };

/** For practice staff who serve the organisation: "View as the client" (O-05-T16). */
function ViewAsOffer({ org, onStarted }: { org: string; onStarted: () => void }) {
  const fm = useFormatMessage();
  const [staff, setStaff] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    void loadMyOrganisations()
      .then((orgs) => {
        const found = orgs.find((o) => o.id === org);
        if (live) setStaff(Boolean(found && found.via_practices.length));
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [org]);
  if (!staff) return null;
  return (
    <div className="flex flex-col gap-2" data-view-as-offer="">
      <p className="text-sm">{fm(pw.offer)}</p>
      <button
        type="button"
        className={`${BUTTON_BASE} min-h-touch-target self-start border border-border-strong px-4 text-sm`}
        onClick={() =>
          void portalApi.viewAsStart(org).then((answer) => {
            if (answer.status === 200) onStarted();
            else setFailed(true);
          })
        }
      >
        {fm(pw.start)}
      </button>
      {failed ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(pw.failed)}
        </p>
      ) : null}
    </div>
  );
}

export function PortalNotFound({
  org,
  onViewAs,
}: {
  org?: string;
  onViewAs?: () => void;
} = {}) {
  const fm = useFormatMessage();
  return (
    <main className="flex min-h-screen flex-col justify-center p-6" data-portal-not-found="">
      <ExplainPanel
        kind="notFound"
        headingLevel={1}
        title={fm(ps.notFoundTitle)}
        body={fm(ps.notFoundBody)}
        actions={[
          <Link
            key="back"
            href={PORTAL_ROOT}
            className={`${BUTTON_BASE} min-h-touch-target border border-border-strong px-4 text-sm`}
          >
            {fm(ps.notFoundBack)}
          </Link>,
        ]}
      >
        {org && onViewAs ? <ViewAsOffer org={org} onStarted={onViewAs} /> : null}
      </ExplainPanel>
    </main>
  );
}

function NavLinks({
  org,
  active,
  counts,
  onPick,
}: {
  org: string;
  active: PortalSection;
  counts: PortalCounts;
  onPick?: () => void;
}) {
  const fm = useFormatMessage();
  return (
    <ul className="flex flex-col gap-1 md:flex-row md:gap-2">
      {PORTAL_NAV.map((item) => {
        const count = counts[item.section] ?? 0;
        const label = fm(item.label);
        return (
          <li key={item.section}>
            <Link
              href={portalHref(org, item.section)}
              aria-current={item.section === active ? "page" : undefined}
              onClick={onPick}
              data-portal-nav={item.section}
              className={cn(
                "flex min-h-touch-target items-center rounded-md px-3 text-sm font-medium",
                item.section === active
                  ? "bg-surface-muted font-semibold text-fg md:border-b-2 md:border-border-strong"
                  : "text-fg-muted hover:text-fg",
              )}
            >
              {count > 0 ? fm(ps.navCount, { label, count }) : label}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

/** The person's language (O-05-T18, X-03-T11): the portal opens in it, and the button switches it
 * — the account's language (`User.locale`) changes, so the portal's emails and documents follow —
 * then the page reloads in it. The cookie is written only once the change is saved. */
export function LanguageButton({
  org,
  reload = () => window.location.reload(),
}: {
  org: string;
  reload?: () => void;
}) {
  const fm = useFormatMessage();
  const current = useLocale();
  const other = current.toLowerCase().startsWith("fr") ? "en-ca" : "fr-ca";
  return (
    <button
      type="button"
      lang={other === "fr-ca" ? "fr-CA" : "en-CA"}
      aria-label={fm(ps.languageLabel)}
      className={`${BUTTON_BASE} min-h-touch-target px-2 text-sm underline`}
      onClick={() =>
        void portalApi.language(org, other).then((answer) => {
          if (answer.status !== 200) return; // not saved (e.g. view-as): nothing changes
          document.cookie = `${LOCALE_COOKIE}=${other === "fr-ca" ? "fr-CA" : "en-CA"}; path=/; max-age=31536000; samesite=lax`;
          reload();
        })
      }
    >
      {fm(ps.languageOther)}
    </button>
  );
}

function Switcher({ org, session }: { org: string; session: PortalSession }) {
  const fm = useFormatMessage();
  const router = useRouter();
  const pathname = usePathname() ?? "";
  const [orgs, setOrgs] = useState<PortalOrganisation[] | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(() => {
    setFailed(false);
    void portalApi.organisations().then((answer) => {
      if (answer.status === 200 && Array.isArray(answer.body)) setOrgs(answer.body);
      else setFailed(true);
    });
  }, []);
  useEffect(load, [load]);
  const section = sectionOf(pathname);
  const list = (orgs ?? []).map((o) => ({ id: o.id, name: o.name }));
  return (
    <OrgSwitcher
      labels={{
        button: fm(ps.switcher),
        panel: fm(ps.switcherPanel),
        search: fm(ps.switcherSearch),
        recent: fm(ps.switcherRecent),
        results: fm(ps.switcherResults),
        noResults: fm(ps.switcherNone),
        loading: fm(ps.switcherLoading),
        error: fm(ps.switcherError),
        retry: fm(ps.switcherRetry),
        openDirectory: fm(ps.switcherDirectory),
        current: fm(ps.switcherCurrent),
        moreResults: (shown, total) => fm(ps.switcherMore, { shown, total }),
      }}
      active={{ id: org, name: session.organisation.name }}
      organisations={list}
      status={failed ? "error" : orgs === null ? "loading" : "ready"}
      recentIds={list.slice(0, 5).map((o) => o.id)}
      hrefFor={(target) => portalHref(target.id, section)}
      onNavigate={(href) => router.push(href)}
      onRetry={load}
      linkComponent={Link}
    />
  );
}

export function PortalShell({
  org,
  children,
  banners,
}: {
  org: string;
  children: ReactNode;
  /** State banners under the header (trial / grace / read-only, view as client). */
  banners?: (session: PortalSession) => ReactNode;
}) {
  const fm = useFormatMessage();
  const pathname = usePathname() ?? "";
  const locale = useLocale();
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [counts, setCounts] = useState<PortalCounts>({});
  const [menu, setMenu] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const reload = useCallback(() => setAttempt((n) => n + 1), []);

  useEffect(() => {
    let live = true;
    void portalApi.session(org).then((answer) => {
      if (!live) return;
      if (answer.status === 200) {
        // The portal opens in the person's own language unless they already chose one here.
        if (applyEmployeeLocale(answer.body.person.locale, locale)) return;
        setLoad({ kind: "ready", session: answer.body });
      } else if ([401, 403, 404].includes(answer.status)) setLoad({ kind: "notFound" });
      else setLoad({ kind: "error" });
    });
    return () => {
      live = false;
    };
    // The locale is read once per session load; a change reloads the page anyway.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [org, attempt]);

  const session = load.kind === "ready" ? load.session : null;
  const value = useMemo(
    () => (session ? { org, session, counts, setCounts, reload } : null),
    [org, session, counts, reload],
  );

  if (load.kind === "notFound") {
    return (
      <PortalNotFound
        org={org}
        onViewAs={() => {
          setLoad({ kind: "loading" });
          reload();
        }}
      />
    );
  }
  if (load.kind === "error") {
    return (
      <main className="mx-auto max-w-xl p-6">
        <ErrorState
          title={fm(ps.loadFailed)}
          retryLabel={fm(ps.retry)}
          onRetry={() => {
            setLoad({ kind: "loading" });
            reload();
          }}
        />
      </main>
    );
  }
  if (value === null || session === null) {
    return (
      <main className="mx-auto max-w-5xl p-6" aria-busy="true">
        <p className="sr-only" role="status">
          {fm(ps.loading)}
        </p>
        <Skeleton className="h-12 w-full" />
      </main>
    );
  }

  const active = sectionOf(pathname);
  const role = session.person.role_label;
  return (
    <PortalContext.Provider value={value}>
      <div className="flex min-h-screen flex-col" data-portal-shell="">
        <a
          href="#portal-main"
          className="sr-only focus:not-sr-only focus:absolute focus:start-2 focus:top-2 focus:z-50 focus:rounded-md focus:bg-surface focus:p-2"
        >
          {fm(ps.skip)}
        </a>
        <header className="border-b border-border bg-surface">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-2 px-4 py-2">
            <Link
              href={portalHref(org)}
              aria-label={fm(ps.brand)}
              className="inline-flex size-touch-target shrink-0 items-center justify-center rounded-md"
            >
              {/* The mark is generated content (a logo, not a label), as in the app shell. */}
              <span
                aria-hidden="true"
                data-mark="N9"
                className="inline-flex size-8 items-center justify-center rounded-md bg-surface-accent text-sm font-extrabold text-fg-on-accent before:content-[attr(data-mark)]"
              />
            </Link>
            <Switcher org={org} session={session} />
            <button
              type="button"
              className={`${BUTTON_BASE} ms-auto min-h-touch-target border border-border px-3 text-sm md:hidden`}
              aria-expanded={menu}
              aria-controls="portal-drawer"
              onClick={() => setMenu((open) => !open)}
            >
              {fm(menu ? ps.closeMenu : ps.openMenu)}
            </button>
            <LanguageButton org={org} />
            <p className="hidden text-sm text-fg-muted md:ms-auto md:block">
              {role ? fm(ps.person, { name: session.person.name, role }) : session.person.name}
            </p>
            {session.person.role && !session.view_as ? (
              <Link
                href={`/o/${org}/home`}
                className="hidden min-h-touch-target items-center px-2 text-sm underline md:flex"
              >
                {fm(ps.fullApp)}
              </Link>
            ) : null}
          </div>
          <nav aria-label={fm(ps.nav)} className="mx-auto hidden max-w-6xl px-4 pb-2 md:block">
            <NavLinks org={org} active={active} counts={counts} />
          </nav>
          {menu ? (
            <nav id="portal-drawer" aria-label={fm(ps.nav)} className="px-4 pb-3 md:hidden">
              <NavLinks org={org} active={active} counts={counts} onPick={() => setMenu(false)} />
            </nav>
          ) : null}
        </header>
        {banners ? banners(session) : null}
        <main id="portal-main" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 p-4 md:p-6">
          {children}
        </main>
      </div>
    </PortalContext.Provider>
  );
}
