"use client";

import { AppShell as Shell, type ShellCrumb, type ShellLinkComponent } from "@numo9/ui";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";

import { useAssuranceAttention } from "@/accounting/assurance/badge";
import { authRequest, resetCsrfToken } from "@/auth/client";
import { CORE } from "@/catalogue/features";
import { Gated } from "@/catalogue/Gated";
import { OrgSwitcher } from "@/components/OrgSwitcher";
import { ImpersonationBar } from "@/console/impersonation/ImpersonationBar";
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
import { resetMyOrganisations, useOrganisationName } from "@/org/myOrganisations";
import { useAppearance } from "@/components/appearance";
import { useOrgPages, useSidebarCollapsed } from "@/components/shellPreferences";
import {
  practiceNav,
  sidebarChrome,
  sidebarItemFor,
  sidebarLinksById,
  sidebarNav,
} from "@/routing/navigation";
import {
  findOrgModule,
  isSettingsSection,
  orgModuleUrl,
  practiceHomeUrl,
  SETTINGS_LABEL,
} from "@/routing/routes";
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
});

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
    window.location.assign("/login");
  }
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
  const [centreOpen, setCentreOpen] = useState(false);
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
  const sections = org
    ? sidebarNav(fm, org, here || modulePath, (key) => decide(entitlements, key), {
        "accounting-assurance": assuranceBadge,
      })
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
  const homeHref = org ? orgModuleUrl(org, "home") : practice ? practiceHomeUrl(practice) : "/";

  const breadcrumbs: ShellCrumb[] = [];
  const orgName = useOrganisationName(org);
  if (org) breadcrumbs.push({ label: orgName ?? "…", href: homeHref });
  if (org && entry && isSettingsSection(entry.path)) {
    // Organisation / Settings / Lock dates (wireframe 04-settings).
    breadcrumbs.push({ label: fm(SETTINGS_LABEL), href: orgModuleUrl(org, "settings/general") });
    breadcrumbs.push({ label: fm(entry.sectionLabel ?? entry.label) });
  } else {
    breadcrumbs.push({ label: section ?? fm(crumb ?? entry?.label ?? messages.home) });
  }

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
      nav={org ? [] : practice ? practiceNav(fm, practice, pathname ?? "") : []}
      navSections={org ? sections : undefined}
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
        label: fm(messages.userMenu),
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
          // The status page (Q-04-T12): /status redirects to NUMO9_STATUS_URL.
          { id: "system-status", label: fm(messages.systemStatus), href: "/status" },
          { id: "language-region", label: fm(messages.languageRegion), href: "/account/language" },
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
      {org && entry && entry.feature !== CORE ? (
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
