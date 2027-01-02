"use client";

import {
  AppShell as Shell,
  FullPage,
  NAV_TONES,
  type ShellCrumb,
  type ShellLinkComponent,
  type Tone,
} from "@numo9/ui";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { useAssuranceAttention } from "@/accounting/assurance/badge";
import { authRequest, resetCsrfToken } from "@/auth/client";
import { CORE } from "@/catalogue/features";
import { Gated } from "@/catalogue/Gated";
import { OrgSwitcher } from "@/components/OrgSwitcher";
import { NoEmployeeRecord, PermissionDenied } from "@/components/PermissionDenied";
import { PageNotFound } from "@/components/PageNotFound";
import { ImpersonationBar } from "@/console/impersonation/ImpersonationBar";
import { useConsoleGuard } from "@/console/shell/api";
import { consoleMessages, consoleNav, ConsoleTwoFactorStep } from "@/console/shell/ConsoleFrame";
import { DemoBar } from "@/demo/DemoBar";
import { DemoTour } from "@/demo/DemoTour";
import { TrialChip } from "@/entitlements/TrialChip";
import { PaymentDueNotice } from "@/entitlements/PaymentDueNotice";
import { ReadOnlyNotice } from "@/entitlements/ReadOnlyNotice";
import { GoToOrganisationSlot } from "@/directory/GoToOrganisationSlot";
import { HelpButton } from "@/help/HelpPanel";
import { decide, EntitlementsProvider, useEntitlements } from "@/entitlements/store";
import { defineMessages, useFormatMessage } from "@/i18n";
import { LanguageSwitch } from "@/i18n/LanguageSwitch";
import { JobTray } from "@/jobs/JobTray";
import {
  centreMessages,
  NotificationCentre,
  UnreadAnnouncer,
} from "@/notifications/NotificationCentre";
import { useUnreadCount } from "@/notifications/useUnreadCount";
import { useAccess } from "@/org/access";
import { initialsOf, resetMe, useMe } from "@/org/me";
import {
  loadMyOrganisations,
  resetMyOrganisations,
  useOrganisationLookup,
} from "@/org/myOrganisations";
import { useAppearance } from "@/components/appearance";
import { useOrgPages, useSidebarCollapsed } from "@/components/shellPreferences";
import {
  practiceNav,
  sidebarChrome,
  sidebarItemFor,
  sidebarLinksById,
  sidebarNav,
} from "@/routing/navigation";
import { canOpenRoute, isSelfServicePath, routeNeeds, SETTINGS_NEEDS } from "@/routing/permissions";
import {
  findOrgModule,
  isSettingsSection,
  orgModuleUrl,
  practiceHomeUrl,
  SETTINGS_LABEL,
} from "@/routing/routes";
import { CreateMenu } from "@/search/CreateMenu";
import { SearchSlot } from "@/search/SearchSlot";
import { ModuleSettingsLink } from "@/settings/ModuleSettingsLink";
import { TimerChip } from "@/timesheets/TimerChip";

const messages = defineMessages({
  assuranceBadge: {
    id: "shell.nav.assuranceBadge",
    defaultMessage:
      "{count, plural, one {# assurance finding needs attention} other {# assurance findings need attention}}",
    description:
      "Screen-reader text of the Accounting item's badge (open critical + warning, K-09)",
  },
  skipToContent: {
    id: "shell.skipToContent",
    defaultMessage: "Skip to content",
    description: "Skip link at the top of every page, jumps to the main content",
  },
  mainNav: {
    id: "shell.nav.main",
    defaultMessage: "Main",
    description: "Accessible name of the main navigation",
  },
  breadcrumbs: {
    id: "shell.breadcrumbs",
    defaultMessage: "Breadcrumbs",
    description: "Accessible name of the breadcrumb trail",
  },
  openMenu: {
    id: "shell.menu.open",
    defaultMessage: "Open navigation",
    description: "Menu button (phones and tablets) that opens the navigation drawer",
  },
  closeMenu: {
    id: "shell.menu.close",
    defaultMessage: "Close navigation",
    description: "Menu button when the navigation drawer is open",
  },
  mobileNav: {
    id: "shell.menu.drawer",
    defaultMessage: "Navigation",
    description: "Accessible name of the navigation drawer (phones and tablets)",
  },
  brandHome: {
    id: "shell.brandHome",
    defaultMessage: "Numo9 home",
    description: "Accessible name of the Numo9 brand mark link in the top bar",
  },
  notifications: {
    id: "shell.notifications",
    defaultMessage: "Notifications",
    description: "Notification bell button in the top bar",
  },
  userMenu: {
    id: "shell.userMenu.label",
    defaultMessage: "Account menu",
    description: "User menu button in the top bar",
  },
  languageRegion: {
    id: "shell.userMenu.languageRegion",
    defaultMessage: "Language and region",
    description: "User menu item: opens Profile › Language and region (X-01-T12)",
  },
  signOut: {
    id: "shell.userMenu.signOut",
    defaultMessage: "Sign out",
    description: "User menu item: ends this session and returns to the sign-in page (Z-02-T08)",
  },
  orgSettings: {
    id: "shell.userMenu.orgSettings",
    defaultMessage: "Organisation settings",
    description: "User menu item: opens Settings → General of the current organisation",
  },
  systemStatus: {
    id: "shell.userMenu.systemStatus",
    defaultMessage: "System status",
    description: "User menu item: opens the Numo9 status page (Q-04-T12)",
  },
  home: {
    id: "routes.home",
    defaultMessage: "Home",
    description: "Module name: organisation home",
  },
  userMenuNamed: {
    id: "shell.userMenu.labelNamed",
    defaultMessage: "Account menu: {name}",
    description: "User menu button in the top bar once the signed-in person's name is known",
  },
  identity: {
    id: "shell.userMenu.identity",
    defaultMessage: "{email} · {role}",
    description: "Second line of the account menu's header: the person's email and role here",
  },
  security: {
    id: "shell.userMenu.security",
    defaultMessage: "Security",
    description: "User menu item: two-factor authentication and where you're signed in",
  },
  console: {
    id: "shell.userMenu.console",
    defaultMessage: "Platform console",
    description: "User menu item, platform staff only: opens /console",
  },
  backToPractice: {
    id: "shell.userMenu.backToPractice",
    defaultMessage: "Back to {practice}",
    description: "User menu item inside a client organisation: back to the accountant's practice",
  },
  accountNav: {
    id: "shell.account.nav",
    defaultMessage: "Your account",
    description: "Breadcrumb and sidebar heading of the account pages (/account/…)",
  },
  deleteAccount: {
    id: "shell.account.delete",
    defaultMessage: "Delete account",
    description: "Account pages navigation: /account/delete",
  },
  backToWork: {
    id: "shell.account.back",
    defaultMessage: "Back to work",
    description: "Account pages navigation: back to the organisation or practice",
  },
  pageTitle: {
    id: "shell.pageTitle",
    defaultMessage: "{page} · Numo9",
    description: "Browser tab title of an application page",
  },
  loadingOrganisation: {
    id: "shell.loadingOrganisation",
    defaultMessage: "Loading…",
    description: "First breadcrumb while the organisation's name loads (never its id)",
  },
});

/** Role names for the account menu (the keys of OrganisationMember.role / PracticeMember.role). */
const ROLE_LABELS = defineMessages({
  owner: { id: "shell.role.owner", defaultMessage: "Owner", description: "Role name" },
  admin: { id: "shell.role.admin", defaultMessage: "Administrator", description: "Role name" },
  accountant: {
    id: "shell.role.accountant",
    defaultMessage: "Accountant",
    description: "Role name",
  },
  bookkeeper: {
    id: "shell.role.bookkeeper",
    defaultMessage: "Bookkeeper",
    description: "Role name",
  },
  employee: { id: "shell.role.employee", defaultMessage: "Employee", description: "Role name" },
  read_only: { id: "shell.role.readOnly", defaultMessage: "Read-only", description: "Role name" },
  practice_admin: {
    id: "shell.role.practiceAdmin",
    defaultMessage: "Practice admin",
    description: "Role name",
  },
  reviewer: { id: "shell.role.reviewer", defaultMessage: "Reviewer", description: "Role name" },
  payroll_specialist: {
    id: "shell.role.payrollSpecialist",
    defaultMessage: "Payroll specialist",
    description: "Role name",
  },
});

/** "payroll_specialist" → "Payroll specialist" for a role without a catalogue name. */
function plainRole(key: string): string {
  const words = key.replace(/[_-]+/g, " ").trim();
  return words ? words[0]!.toLocaleUpperCase() + words.slice(1) : "";
}

/** Pages that borrow another module's navigation item but need their own breadcrumb label. */
const PAGE_CRUMBS = defineMessages({
  approvals: {
    id: "shell.crumb.approvals",
    defaultMessage: "Approvals",
    description: "Breadcrumb: approvals inbox",
  },
  "accounting/period-close": {
    id: "shell.crumb.periodClose",
    defaultMessage: "Period close",
    description: "Breadcrumb: period close",
  },
  "accounting/recode": {
    id: "shell.crumb.recode",
    defaultMessage: "Find and recode",
    description: "Breadcrumb: find and recode",
  },
  "accounting/journals/recurring": {
    id: "shell.crumb.recurringJournals",
    defaultMessage: "Recurring journals",
    description: "Breadcrumb: recurring journals",
  },
  "payroll/eft/decoder": {
    id: "shell.crumb.eftDecoder",
    defaultMessage: "EFT file decoder",
    description: "Breadcrumb: payroll EFT file decoder",
  },
});

/** Module path of the current page below `/o/:org/`, e.g. `sales/invoices/123`. */
function pagePath(pathname: string | null, org: string | undefined): string {
  if (!pathname || !org) return "";
  const prefix = `/o/${org}/`;
  return pathname.startsWith(prefix) ? pathname.slice(prefix.length).replace(/\/+$/, "") : "";
}

/** Most specific registry module containing `path` (`sales/invoices/1` → `sales`). */
function containingModule(path: string) {
  const parts = path.split("/");
  for (let n = parts.length; n > 0; n--) {
    const found = findOrgModule(parts.slice(0, n).join("/"));
    if (found) return found;
  }
  return undefined;
}

/** Breadcrumb label of a page listed in PAGE_CRUMBS (longest matching prefix). */
function pageCrumb(path: string) {
  const parts = path.split("/");
  for (let n = parts.length; n > 0; n--) {
    const key = parts.slice(0, n).join("/") as keyof typeof PAGE_CRUMBS;
    if (key in PAGE_CRUMBS) return PAGE_CRUMBS[key];
  }
  return undefined;
}

const NextLink: ShellLinkComponent = ({ href, ...props }) => <Link href={href} {...props} />;

interface AppShellProps {
  /** Active organisation slug (`/o/:org/…`); omitted outside an organisation. */
  org?: string;
  /** Current module path in the route registry, e.g. `accounting/journals`. */
  modulePath?: string;
  /** Breadcrumb of a page outside the organisation registry (platform console, A-08-T08). */
  section?: string;
  /** Practice public id of a practice page (`/p/:practice/…`, the directory V-01). */
  practice?: string;
  children: ReactNode;
}

/**
 * Numo9 application shell (A-10-T05): the `@numo9/ui` shell with i18n labels, the organisation's
 * primary navigation, breadcrumbs, the org switcher (A-01-T14), the job tray (A-08-T07) and the
 * notification bell + centre (A-07-T09) and the timer chip (J-02-T09). Inside an organisation the search slot is the command palette (A-09-T07); on practice pages
 * it is "Go to organisation" (V-01-T13). Practice navigation (V-01) and the
 * signed-in user (A-02) plug into the shell's slots as those deliverables land. A module with its
 * own settings section shows its gear at the end of the breadcrumb bar (A-05-T10, gap-03);
 * settings pages read Organisation / Settings / <section>.
 *
 * Z-02-T02: the navigation is a grouped, foldable sidebar (`sidebarNav`) with favourites and
 * recently visited pages per organisation, a star in the top bar for the current page, and the
 * light / dark / system appearance in the account menu.
 *
 * Entitlements (U-03-T10…T12): inside an organisation the shell mounts the entitlement store, so
 * every `<Gated>` below decides from the organisation's package; navigation items of gated
 * modules show a lock glyph; a gated module renders its locked panel at its own URL (never a
 * redirect, gap-14); a read-only organisation gets the read-only notice under the top navigation.
 */
/**
 * Z-02-T08: ends this browser's session (allauth headless; 401 means signed out), forgets the
 * cached CSRF token and organisations, and loads the sign-in page fresh so no screen keeps the
 * previous user's data in memory.
 */
async function signOut(): Promise<void> {
  try {
    await authRequest("/auth/session", { method: "DELETE" });
  } finally {
    resetCsrfToken();
    resetMyOrganisations();
    resetMe();
    window.location.assign("/login");
  }
}

/** Name of the practice of a practice page, from the person's own organisations list. */
function usePracticeName(practice: string | undefined): string | undefined {
  const [name, setName] = useState<string | undefined>(undefined);
  useEffect(() => {
    if (!practice) return;
    let live = true;
    loadMyOrganisations().then(
      (orgs) => {
        const found = orgs
          .flatMap((org) => org.via_practices)
          .find((entry) => entry.practice_id === practice);
        if (live) setName(found?.practice_name);
      },
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [practice]);
  return name;
}

/**
 * The tab title of pages that set none of their own (the product name alone, or the address the
 * browser shows before a title arrives): "<page> · Numo9". A page with its own metadata keeps it.
 */
function usePageTitle(title: string | undefined, brand = "Numo9"): void {
  const applied = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (!title || typeof document === "undefined") return;
    const current = document.title.trim();
    const untitled =
      current === "" || current === brand || current === applied.current || current.includes("://");
    if (!untitled) return;
    document.title = title;
    applied.current = title;
  }, [title, brand]);
}

export function AppShell(props: Readonly<AppShellProps>) {
  if (!props.org) return <ShellFrame {...props} />;
  return (
    <EntitlementsProvider org={props.org}>
      <ShellFrame {...props} />
    </EntitlementsProvider>
  );
}

function ShellFrame({ org, modulePath, section, practice, children }: Readonly<AppShellProps>) {
  const fm = useFormatMessage();
  const entitlements = useEntitlements();
  const unread = useUnreadCount(org);
  // K-09-T24: open critical + warning assurance findings on the Accounting item.
  const attention = useAssuranceAttention(
    org,
    Boolean(org) && decide(entitlements, "accounting.assurance.read").state === "allowed",
  );
  const pathname = usePathname();
  const router = useRouter();
  const [centreOpen, setCentreOpen] = useState(false);
  // Platform console and account pages have their own sidebar (no organisation, no practice).
  const consolePage = !org && !practice && (pathname ?? "").startsWith("/console");
  const accountPage = !org && !practice && (pathname ?? "").startsWith("/account");
  const guard = useConsoleGuard(consolePage);
  const practiceName = usePracticeName(practice);
  const here = pagePath(pathname, org);
  const entry = modulePath === undefined ? containingModule(here) : findOrgModule(modulePath);
  const crumb = pageCrumb(here);

  // Z-02-T02: grouped sidebar, favourites / recent (per organisation), fold state, appearance.
  const [appearance, setAppearance] = useAppearance();
  const [collapsed, setCollapsed] = useSidebarCollapsed();
  const assuranceBadge = attention
    ? { count: attention, label: fm(messages.assuranceBadge, { count: attention }) }
    : undefined;
  // ~110 links: cheap enough to build on every render, which keeps locks and badges current.
  // Role-based navigation: only the pages the person's permissions open are listed.
  const access = useAccess(org);
  const sections = org
    ? sidebarNav(
        fm,
        org,
        here || modulePath,
        (key) => decide(entitlements, key),
        { "accounting-assurance": assuranceBadge },
        (item) =>
          item.id === "settings"
            ? access.canAny(SETTINGS_NEEDS)
            : canOpenRoute(item.modulePath, access),
      )
    : [];
  const linksById = sidebarLinksById(sections);
  const currentItem = org ? sidebarItemFor(here || modulePath || "") : undefined;
  const pages = useOrgPages(org, currentItem?.id, (id) => linksById.has(id));
  const pageLinks = (ids: string[]) =>
    ids.flatMap((id) => {
      const link = linksById.get(id);
      // Favourites and recent pages get their own ids so they never mark aria-current twice.
      return link ? [{ ...link, id: `${id}~pinned`, current: false }] : [];
    });
  const currentLabel = currentItem ? linksById.get(currentItem.id)?.label : undefined;
  const currentSection = currentItem
    ? sections.find((entry) => entry.items.some((item) => item.id === currentItem.id))
    : undefined;
  const homeHref = org ? orgModuleUrl(org, "home") : practice ? practiceHomeUrl(practice) : "/";

  const breadcrumbs: ShellCrumb[] = [];
  const lookup = useOrganisationLookup(org);
  const orgName = lookup.organisation?.name;
  const me = useMe();
  if (org) {
    breadcrumbs.push({ label: orgName ?? fm(messages.loadingOrganisation), href: homeHref });
  }
  if (org && entry && isSettingsSection(entry.path)) {
    // Organisation / Settings / Lock dates (wireframe 04-settings).
    breadcrumbs.push({ label: fm(SETTINGS_LABEL), href: orgModuleUrl(org, "settings/general") });
    breadcrumbs.push({ label: fm(entry.sectionLabel ?? entry.label) });
  } else if (consolePage) {
    // "Platform console / <area>" on every console page, whatever the page passes.
    const consoleLabel = fm(consoleMessages.nav);
    const area = (section ?? "").replace(new RegExp(`^${consoleLabel}\\s*[·:/-]\\s*`), "");
    breadcrumbs.push({ label: consoleLabel, href: area ? "/console" : undefined });
    if (area) breadcrumbs.push({ label: area });
  } else if (accountPage) {
    breadcrumbs.push({ label: fm(messages.accountNav) });
    breadcrumbs.push({
      label:
        section ??
        fm(
          (pathname ?? "").startsWith("/account/language")
            ? messages.languageRegion
            : (pathname ?? "").startsWith("/account/delete")
              ? messages.deleteAccount
              : messages.security,
        ),
    });
  } else if (practice) {
    if (practiceName) breadcrumbs.push({ label: practiceName, href: practiceHomeUrl(practice) });
    breadcrumbs.push({
      label:
        section ??
        practiceNav(fm, practice, pathname ?? "").find((item) => item.current)?.label ??
        fm(messages.home),
    });
  } else if (org && !crumb && currentSection && currentLabel) {
    // The page's own place in the navigation: "Sales / Invoices", never its parent's name.
    if (currentSection.items.length > 1 && currentSection.label !== currentLabel) {
      breadcrumbs.push({ label: currentSection.label });
    }
    breadcrumbs.push({ label: currentLabel });
  } else {
    breadcrumbs.push({ label: section ?? fm(crumb ?? entry?.label ?? messages.home) });
  }
  const lastCrumb = breadcrumbs[breadcrumbs.length - 1]?.label;
  usePageTitle(lastCrumb ? fm(messages.pageTitle, { page: lastCrumb }) : undefined);

  // Platform owners and practice admins bound by the 2FA policy set it up before anything else.
  const mustEnrol = me?.two_factor_setup_required === true && !accountPage;
  useEffect(() => {
    if (mustEnrol) router.replace("/account/security");
  }, [mustEnrol, router]);

  // The account menu says who is signed in and in which role here.
  const roleKey =
    lookup.organisation?.membership?.role ?? lookup.organisation?.via_practices[0]?.practice_role;
  const roleLabel = roleKey
    ? roleKey in ROLE_LABELS
      ? fm(ROLE_LABELS[roleKey as keyof typeof ROLE_LABELS])
      : plainRole(roleKey)
    : undefined;
  const identity = me
    ? roleLabel
      ? fm(messages.identity, { email: me.email, role: roleLabel })
      : me.email
    : undefined;

  // An address naming an organisation the person does not belong to (or that does not exist):
  // the 404 page, never the application around a failed dashboard.
  if (org && lookup.known === false) return <PageNotFound />;

  // The console exists only for platform staff with 2FA: anyone else gets the plain 404 page and
  // a platform user without 2FA the plain set-up step — no console chrome in either case.
  if (consolePage && guard.state === "missing") return <PageNotFound />;
  if (consolePage && guard.state !== "ok") {
    return (
      <FullPage>
        {guard.state === "two_factor" ? (
          <ConsoleTwoFactorStep />
        ) : (
          <p className="text-center text-base">{fm(consoleMessages.loading)}</p>
        )}
      </FullPage>
    );
  }
  const flatNav = practice
    ? practiceNav(fm, practice, pathname ?? "")
    : accountPage
      ? [
          {
            id: "account-security",
            label: fm(messages.security),
            href: "/account/security",
            icon: "settings" as const,
            current: (pathname ?? "").startsWith("/account/security"),
          },
          {
            id: "account-language",
            label: fm(messages.languageRegion),
            href: "/account/language",
            icon: "me" as const,
            current: (pathname ?? "").startsWith("/account/language"),
          },
          {
            id: "account-delete",
            label: fm(messages.deleteAccount),
            href: "/account/delete",
            icon: "documents" as const,
            current: (pathname ?? "").startsWith("/account/delete"),
          },
          {
            id: "account-back",
            label: fm(messages.backToWork),
            href: "/",
            icon: "home" as const,
            current: false,
          },
        ]
      : [];
  const consoleSections =
    consolePage && guard.state === "ok"
      ? consoleNav(fm, guard.me.permissions, pathname ?? "/console")
      : undefined;

  // Route guard: a page the person's role does not include shows the permission panel in its
  // place (and none of the page's buttons); My workspace needs an employee record.
  const page = here || modulePath || "";
  const denied = Boolean(org) && access.ready && !canOpenRoute(page, access);
  const deniedNeed = denied ? routeNeeds(page)?.[0] : undefined;
  // A page that isn't in the sidebar (a module's settings, a tool) still wears its module's colour.
  const moduleTone = (NAV_TONES as Partial<Record<string, Tone>>)[page.split("/")[0] ?? ""];

  return (
    <Shell
      labels={{
        skipToContent: fm(messages.skipToContent),
        primaryNav: fm(messages.mainNav),
        breadcrumbs: fm(messages.breadcrumbs),
        openMenu: fm(messages.openMenu),
        closeMenu: fm(messages.closeMenu),
        mobileNav: fm(messages.mobileNav),
        collapseSidebar: fm(sidebarChrome.collapse),
        expandSidebar: fm(sidebarChrome.expand),
        favourites: fm(sidebarChrome.favourites),
        recent: fm(sidebarChrome.recent),
      }}
      brand={{ label: fm(messages.brandHome), href: homeHref }}
      nav={org ? [] : flatNav}
      navSections={org ? sections : consoleSections}
      favourites={pageLinks(pages.favourites)}
      recent={pageLinks(pages.recent)}
      pageFavourite={
        currentItem && currentLabel
          ? {
              active: pages.isFavourite(currentItem.id),
              label: fm(
                pages.isFavourite(currentItem.id)
                  ? sidebarChrome.removeFavourite
                  : sidebarChrome.addFavourite,
                { page: currentLabel },
              ),
              onToggle: () => pages.toggleFavourite(currentItem.id),
            }
          : undefined
      }
      tone={org ? moduleTone : undefined}
      collapsed={collapsed}
      onCollapsedChange={setCollapsed}
      banner={
        <>
          {/* U-06-T11: the red support-session bar, on every page while impersonating. */}
          <ImpersonationBar />
          {org ? (
            <>
              <DemoBar org={org} />
              <DemoTour />
              <ReadOnlyNotice />
              <PaymentDueNotice />
            </>
          ) : null}
        </>
      }
      breadcrumbs={breadcrumbs}
      orgSwitcher={
        org ? (
          <OrgSwitcher org={org} modulePath={entry?.path} linkComponent={NextLink} />
        ) : practice || consolePage || accountPage ? (
          // Where the organisation switcher sits: the name of the place the sidebar belongs to.
          <p
            data-shell="workspace-name"
            className="line-clamp-2 px-[1.125rem] py-4 text-sm leading-tight font-semibold text-fg"
          >
            {practice
              ? (practiceName ?? fm(messages.loadingOrganisation))
              : fm(consolePage ? consoleMessages.nav : messages.accountNav)}
          </p>
        ) : undefined
      }
      jobTray={org ? <JobTray org={org} /> : undefined}
      search={
        org ? (
          <SearchSlot org={org} />
        ) : practice ? (
          <GoToOrganisationSlot practice={practice} />
        ) : undefined
      }
      create={org ? <CreateMenu org={org} /> : undefined}
      status={
        org ? (
          <>
            {/* T-04-T14: Help (guides search) on every page. */}
            <HelpButton />
            {/* J-02-T09: the timer chip on every page (time on projects, Accounting). */}
            {decide(entitlements, "accounting.project_time.write").state === "allowed" ? (
              <TimerChip org={org} />
            ) : null}
            <TrialChip />
            {entry?.settings ? (
              <ModuleSettingsLink org={org} module={entry} linkComponent={NextLink} />
            ) : null}
          </>
        ) : (
          <HelpButton />
        )
      }
      language={<LanguageSwitch />}
      notifications={
        org
          ? {
              label: fm(centreMessages.bell, { count: unread.count ?? 0 }),
              count: unread.count ?? 0,
              onOpen: () => setCentreOpen(true),
            }
          : { label: fm(messages.notifications) }
      }
      user={{
        label: me
          ? fm(messages.userMenuNamed, { name: me.name || me.email })
          : fm(messages.userMenu),
        name: me ? me.name || me.email : undefined,
        detail: identity,
        initials: me ? initialsOf(me) : undefined,
        appearance: {
          label: fm(sidebarChrome.appearance),
          value: appearance,
          options: [
            { value: "light", label: fm(sidebarChrome.appearanceLight) },
            { value: "dark", label: fm(sidebarChrome.appearanceDark) },
            { value: "system", label: fm(sidebarChrome.appearanceSystem) },
          ],
          onChange: setAppearance,
        },
        items: [
          ...(org
            ? [
                {
                  id: "org-settings",
                  label: fm(messages.orgSettings),
                  href: orgModuleUrl(org, "settings/general"),
                },
              ]
            : []),
          ...(org && lookup.practice
            ? [
                {
                  id: "back-to-practice",
                  label: fm(messages.backToPractice, { practice: lookup.practice.name }),
                  href: practiceHomeUrl(lookup.practice.id),
                },
              ]
            : []),
          ...(me?.platform
            ? [{ id: "platform-console", label: fm(messages.console), href: "/console" }]
            : []),
          { id: "security", label: fm(messages.security), href: "/account/security" },
          { id: "language-region", label: fm(messages.languageRegion), href: "/account/language" },
          // The status page (Q-04-T12): /status redirects to NUMO9_STATUS_URL.
          { id: "system-status", label: fm(messages.systemStatus), href: "/status" },
          { id: "sign-out", label: fm(messages.signOut), onSelect: () => void signOut() },
        ],
      }}
      linkComponent={NextLink}
    >
      {org ? (
        <>
          <NotificationCentre
            org={org}
            open={centreOpen}
            onOpenChange={setCentreOpen}
            onCount={unread.set}
          />
          <UnreadAnnouncer count={unread.count} />
        </>
      ) : null}
      {org && denied ? (
        deniedNeed && !isSelfServicePath(page) ? (
          <PermissionDenied org={org} permission={deniedNeed} />
        ) : (
          <NoEmployeeRecord />
        )
      ) : org && entry && entry.feature !== CORE ? (
        // The module's own feature key: its locked panel in place, the URL unchanged (gap-14).
        <Gated feature={entry.feature} headingLevel={1}>
          {children}
        </Gated>
      ) : (
        children
      )}
    </Shell>
  );
}
