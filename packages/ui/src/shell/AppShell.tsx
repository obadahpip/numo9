"use client";

import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type AnchorHTMLAttributes,
  type ComponentType,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
} from "react";

import { Tooltip } from "../primitives/Tooltip";

import {
  BellIcon,
  CheckIcon,
  ChevronDownIcon,
  ChevronIcon,
  CloseIcon,
  LockIcon,
  MenuIcon,
  NAV_ICONS,
  PanelIcon,
  StarIcon,
  UserIcon,
  type NavIconName,
} from "./icons";

/**
 * Application shell (A-10-T05, rebuilt in Z-02-T02).
 *
 * Layout: a dark vertical sidebar (brand, organisation switcher, grouped module navigation,
 * favourites and recently visited pages) beside a light workspace column (top bar with
 * breadcrumbs, page favourite, search / command palette, quick create, job tray, language,
 * notifications and the account menu; then the banner slot and the page).
 *
 * - From 1024 px the sidebar is always visible and can fold into a 64 px icon rail
 *   (`collapsed` / `onCollapsedChange`; uncontrolled when omitted).
 * - Below 1024 px the same sidebar is a drawer (dialog) opened by the 44 px menu button — one
 *   instance, so slots such as the organisation switcher mount once.
 * - Sections open and close (disclosure buttons); the section holding the current page opens
 *   automatically.
 *
 * The component holds no user-visible text of its own — every label arrives through props, so the
 * app passes i18n messages (en-CA / fr-CA) and the shell never hard-codes a string.
 */

export interface ShellNavItem {
  id: string;
  label: string;
  href: string;
  /** Icon of a top-level link (flat navigation: practice workspace, console); sections have their own. */
  icon?: NavIconName;
  /** Marks the item for the current page (`aria-current="page"`). */
  current?: boolean;
  /**
   * The module isn't in the organisation's package (U-03-T11): the item stays in the navigation
   * with a lock glyph, the explanation as a tooltip (and as text for screen readers and in the
   * drawer). The link still opens the module, which shows its locked panel — never hidden.
   */
  locked?: { label: string };
  /**
   * A count that needs attention (K-09-T24: open critical + warning assurance findings): shown
   * as a pill after the label, `label` read out by screen readers ("3 findings need attention").
   * Hidden when the count is 0.
   */
  badge?: { count: number; label: string };
}

/** A sidebar section (Z-02-T02): one module group, e.g. Sales with its pages. */
export interface ShellNavSection {
  id: string;
  label: string;
  /** Icon of the section (`NAV_ICONS` name). */
  icon?: NavIconName;
  items: ShellNavItem[];
}

export interface ShellNavGroup {
  /** Accessible name of the navigation landmark and the drawer section heading. */
  label: string;
  items: ShellNavItem[];
}

export interface ShellCrumb {
  label: string;
  /** Omit on the last crumb (the current page). */
  href?: string;
}

export interface ShellUserMenuItem {
  id: string;
  label: string;
  href?: string;
  onSelect?: () => void;
}

export type ShellAppearance = "light" | "dark" | "system";

export interface ShellLabels {
  skipToContent: string;
  primaryNav: string;
  breadcrumbs: string;
  openMenu: string;
  closeMenu: string;
  /** Accessible name of the mobile navigation drawer. */
  mobileNav: string;
  /** Sidebar fold button (Z-02-T02); the fold control is shown only when both are given. */
  collapseSidebar?: string;
  expandSidebar?: string;
  /** Heading of the favourites section in the sidebar. */
  favourites?: string;
  /** Heading of the recently visited section in the sidebar. */
  recent?: string;
}

export type ShellLinkComponent = ComponentType<
  AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }
>;

export interface AppShellProps {
  labels: ShellLabels;
  /** Brand mark link (accessible name, e.g. "Numo9 — Home"). */
  brand: { label: string; href: string };
  /** Flat navigation, used when `navSections` is not given (one untitled section). */
  nav: ShellNavItem[];
  /** Grouped sidebar navigation (Z-02-T02). */
  navSections?: ShellNavSection[];
  /** Accountant's practice links (Directory, Dashboard, …); a sidebar section of its own. */
  practiceNav?: ShellNavGroup;
  /** Pages the person starred (per organisation, stored by the app). */
  favourites?: ShellNavItem[];
  /** Pages recently visited in this organisation (stored by the app). */
  recent?: ShellNavItem[];
  /** Star in the top bar toggling the current page as a favourite. */
  pageFavourite?: { active: boolean; label: string; onToggle: () => void };
  /** Sidebar folded to the icon rail (≥ 1024 px). Uncontrolled when omitted. */
  collapsed?: boolean;
  onCollapsedChange?: (collapsed: boolean) => void;
  breadcrumbs?: ShellCrumb[];
  /** Slot: organisation switcher (A-01-T14), at the top of the sidebar. */
  orgSwitcher?: ReactNode;
  /** Slot: global search / command palette trigger and quick create (A-09). */
  search?: ReactNode;
  /** Slot: background job tray (A-08). Hidden below 768 px. */
  jobTray?: ReactNode;
  /** Slot: language switcher (X-01-T11, `LanguageSwitcher`), next to the notifications. */
  language?: ReactNode;
  /** Notification bell (A-07 opens the notification centre). `label` should include the count. */
  notifications: { label: string; count?: number; onOpen?: () => void };
  /** User menu: `label` is the button's accessible name, e.g. "Account menu: Dana Lee". */
  user: {
    label: string;
    name?: string;
    /** Second line under the name in the menu: email and role, e.g. "dana@x.ca · Owner". */
    detail?: string;
    initials?: string;
    items: ShellUserMenuItem[];
    /** Light / dark / system choice inside the account menu (Z-02-T02). */
    appearance?: {
      label: string;
      value: ShellAppearance;
      options: { value: ShellAppearance; label: string }[];
      onChange: (value: ShellAppearance) => void;
    };
  };
  /** Page context next to the breadcrumbs (help, timer, trial chip, module settings). */
  status?: ReactNode;
  /** Slot under the top bar, full width (e.g. the read-only organisation banner, U-03). */
  banner?: ReactNode;
  /** Link component (Next.js `Link`); defaults to `<a>`. */
  linkComponent?: ShellLinkComponent;
  children: ReactNode;
}

const DefaultLink: ShellLinkComponent = (props) => <a {...props} />;

const LG_QUERY = "(min-width: 1024px)";

const TOP_BUTTON =
  "inline-flex size-touch-target shrink-0 items-center justify-center rounded-md " +
  "text-fg-muted transition-colors duration-[var(--n9-motion-duration-fast)] " +
  "hover:bg-surface-muted hover:text-fg";

const RAIL_BUTTON =
  "inline-flex size-touch-target shrink-0 items-center justify-center rounded-md " +
  "text-fg-inverse-muted hover:bg-surface-inverse-hover hover:text-fg-inverse";

/** The attention pill of a navigation item (hidden at 0). */
function NavBadge({ badge }: { badge?: { count: number; label: string } }) {
  if (!badge || badge.count <= 0) return null;
  return (
    <span
      data-nav-badge={badge.count}
      className="ms-auto inline-flex min-w-5 shrink-0 items-center justify-center rounded-full bg-surface-danger-subtle px-1.5 text-xs font-semibold text-fg-danger tabular-nums"
    >
      <span aria-hidden="true">{badge.count > 99 ? "99+" : badge.count}</span>
      <span className="sr-only">{badge.label}</span>
    </span>
  );
}

function SectionIcon({ name }: { name?: NavIconName }) {
  const Glyph = name ? NAV_ICONS[name] : undefined;
  return (
    <span aria-hidden="true" className="inline-flex size-5 shrink-0 items-center justify-center">
      {Glyph ? <Glyph /> : <span className="size-1.5 rounded-full bg-current" />}
    </span>
  );
}

export function AppShell({
  labels,
  brand,
  nav,
  navSections,
  practiceNav,
  favourites = [],
  recent = [],
  pageFavourite,
  collapsed: collapsedProp,
  onCollapsedChange,
  breadcrumbs = [],
  orgSwitcher,
  search,
  jobTray,
  language,
  notifications,
  user,
  status,
  banner,
  linkComponent: Link = DefaultLink,
  children,
}: AppShellProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [collapsedState, setCollapsedState] = useState(false);
  const collapsed = collapsedProp ?? collapsedState;
  const drawerId = useId();
  const menuButton = useRef<HTMLButtonElement>(null);
  const sidebar = useRef<HTMLElement>(null);
  const canFold = Boolean(labels.collapseSidebar && labels.expandSidebar);
  // The icon rail exists only on wide screens; the drawer always shows the full sidebar.
  const rail = collapsed && canFold && !drawerOpen;

  const setCollapsed = useCallback(
    (value: boolean) => {
      if (collapsedProp === undefined) setCollapsedState(value);
      onCollapsedChange?.(value);
    },
    [collapsedProp, onCollapsedChange],
  );

  const closeDrawer = useCallback((returnFocus = true) => {
    setDrawerOpen(false);
    if (returnFocus) menuButton.current?.focus();
  }, []);

  useEffect(() => {
    if (!drawerOpen) return;
    sidebar.current?.querySelector<HTMLElement>("nav a, nav button")?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") closeDrawer();
    };
    document.addEventListener("keydown", onKey);
    // Widening the window past the drawer breakpoint turns the drawer back into the sidebar.
    const wide = typeof window.matchMedia === "function" ? window.matchMedia(LG_QUERY) : null;
    const onWide = (event: MediaQueryListEvent) => {
      if (event.matches) closeDrawer(false);
    };
    wide?.addEventListener?.("change", onWide);
    return () => {
      document.removeEventListener("keydown", onKey);
      wide?.removeEventListener?.("change", onWide);
    };
  }, [drawerOpen, closeDrawer]);

  const sections: ShellNavSection[] = navSections ?? [{ id: "main", label: "", items: nav }];

  /** Unfold the rail and open a section the person picked from it. */
  const [forcedOpen, setForcedOpen] = useState<string | null>(null);
  const openFromRail = (id: string) => {
    setForcedOpen(id);
    setCollapsed(false);
  };

  const onNavigate = () => {
    if (drawerOpen) closeDrawer(false);
  };

  return (
    <div className="flex min-h-screen bg-surface-canvas text-fg">
      <a
        href="#main-content"
        className="sr-only z-50 rounded-md bg-surface-accent px-4 py-2 font-semibold text-fg-on-accent focus:not-sr-only focus:absolute focus:start-2 focus:top-2"
      >
        {labels.skipToContent}
      </a>

      {drawerOpen ? (
        <button
          type="button"
          tabIndex={-1}
          aria-hidden="true"
          data-shell="scrim"
          className="fixed inset-0 z-[45] size-full cursor-default bg-surface-overlay lg:hidden"
          onClick={() => closeDrawer()}
        />
      ) : null}

      <aside
        ref={sidebar}
        id={drawerId}
        data-shell="sidebar"
        data-collapsed={rail ? "true" : undefined}
        data-open={drawerOpen ? "true" : undefined}
        role={drawerOpen ? "dialog" : undefined}
        aria-modal={drawerOpen ? true : undefined}
        aria-label={drawerOpen ? labels.mobileNav : undefined}
        className={
          "fixed inset-y-0 start-0 z-50 flex w-side-nav max-w-[85vw] flex-col bg-surface-inverse " +
          "text-fg-inverse transition-transform duration-[var(--n9-motion-duration-slow)] " +
          "ease-standard [&_:focus-visible]:outline-border-focus-inverse " +
          "lg:sticky lg:top-0 lg:z-30 lg:h-screen lg:max-w-none lg:translate-x-0 " +
          (drawerOpen
            ? "translate-x-0 shadow-elevation-3"
            : // Closed drawer: off screen and out of the tab order on phones and tablets.
              "-translate-x-full max-lg:invisible rtl:translate-x-full lg:rtl:translate-x-0") +
          (rail ? " lg:w-side-nav-collapsed" : "")
        }
      >
        <div
          className={`flex h-top-nav shrink-0 items-center gap-2 px-3 ${rail ? "lg:justify-center lg:px-2" : ""}`}
        >
          <Link
            href={brand.href}
            aria-label={brand.label}
            onClick={onNavigate}
            className="inline-flex size-touch-target shrink-0 items-center justify-center rounded-md"
          >
            {/* The mark is drawn as generated content: a logo, not a text label, so the link's
                accessible name ("Numo9 home") is the only name (WCAG 2.5.3, A-10-T19). */}
            <span
              aria-hidden="true"
              data-mark="N9"
              className="inline-flex size-8 items-center justify-center rounded-md bg-surface-accent text-sm font-extrabold text-fg-on-accent before:content-[attr(data-mark)]"
            />
          </Link>
          {canFold && !drawerOpen && !rail ? (
            <button
              type="button"
              data-shell="fold"
              aria-label={collapsed ? labels.expandSidebar : labels.collapseSidebar}
              aria-expanded={!collapsed}
              aria-controls={drawerId}
              onClick={() => setCollapsed(!collapsed)}
              className={`${RAIL_BUTTON} ms-auto max-lg:hidden`}
            >
              <PanelIcon />
            </button>
          ) : null}
          {drawerOpen ? (
            <button
              type="button"
              aria-label={labels.closeMenu}
              onClick={() => closeDrawer()}
              className={`${RAIL_BUTTON} ms-auto lg:hidden`}
            >
              <CloseIcon />
            </button>
          ) : null}
        </div>

        {orgSwitcher ? (
          <div
            data-shell="org-switcher"
            className={`shrink-0 px-3 pb-2 ${rail ? "lg:hidden" : ""}`}
          >
            {orgSwitcher}
          </div>
        ) : null}

        <div
          data-shell="sidebar-scroll"
          className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-2 pb-4"
        >
          {!rail && favourites.length ? (
            <SidebarList
              heading={labels.favourites}
              icon="favourites"
              items={favourites}
              Link={Link}
              onNavigate={onNavigate}
              dataShell="favourites"
            />
          ) : null}

          <nav aria-label={labels.primaryNav} data-shell="primary-nav">
            <ul className="flex flex-col gap-0.5">
              {sections.map((section) => (
                <SidebarSection
                  key={section.id}
                  section={section}
                  rail={rail}
                  forceOpen={forcedOpen === section.id}
                  Link={Link}
                  onNavigate={onNavigate}
                  onRailPick={() => openFromRail(section.id)}
                />
              ))}
            </ul>
          </nav>

          {practiceNav ? (
            <nav
              aria-label={practiceNav.label}
              data-shell="practice-nav"
              className={`mt-4 border-t border-border-inverse pt-3 ${rail ? "lg:hidden" : ""}`}
            >
              <p className="px-3 pb-1 text-xs font-semibold tracking-wide text-fg-inverse-muted uppercase">
                {practiceNav.label}
              </p>
              <ul className="flex flex-col gap-0.5">
                {practiceNav.items.map((item) => (
                  <li key={item.id}>
                    <SidebarLink item={item} Link={Link} onNavigate={onNavigate} />
                  </li>
                ))}
              </ul>
            </nav>
          ) : null}

          {!rail && recent.length ? (
            <SidebarList
              heading={labels.recent}
              icon="recent"
              items={recent}
              Link={Link}
              onNavigate={onNavigate}
              dataShell="recent"
            />
          ) : null}
        </div>

        {rail ? (
          <div className="hidden shrink-0 justify-center border-t border-border-inverse py-2 lg:flex">
            <button
              type="button"
              data-shell="unfold"
              aria-label={labels.expandSidebar}
              aria-expanded={false}
              aria-controls={drawerId}
              onClick={() => setCollapsed(false)}
              className={RAIL_BUTTON}
            >
              <PanelIcon />
            </button>
          </div>
        ) : null}
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header
          data-shell="top-nav"
          className="sticky top-0 z-40 border-b border-border bg-surface/95 backdrop-blur-sm supports-[backdrop-filter]:bg-surface/85"
        >
          <div className="flex min-h-top-nav flex-wrap items-center gap-x-2 gap-y-1 px-2 md:px-4 lg:px-6">
            <button
              ref={menuButton}
              type="button"
              className={`${TOP_BUTTON} lg:hidden`}
              aria-expanded={drawerOpen}
              aria-controls={drawerId}
              aria-label={drawerOpen ? labels.closeMenu : labels.openMenu}
              onClick={() => (drawerOpen ? closeDrawer() : setDrawerOpen(true))}
            >
              {drawerOpen ? <CloseIcon /> : <MenuIcon />}
            </button>

            <div className="flex min-w-0 flex-1 items-center gap-1">
              {breadcrumbs.length ? (
                <Breadcrumbs label={labels.breadcrumbs} crumbs={breadcrumbs} Link={Link} />
              ) : null}
              {pageFavourite ? (
                <button
                  type="button"
                  data-shell="page-favourite"
                  aria-pressed={pageFavourite.active}
                  aria-label={pageFavourite.label}
                  title={pageFavourite.label}
                  onClick={pageFavourite.onToggle}
                  className={`${TOP_BUTTON} size-9 ${pageFavourite.active ? "text-fg-accent-strong" : ""}`}
                >
                  <StarIcon filled={pageFavourite.active} />
                </button>
              ) : null}
            </div>

            <div className="flex shrink-0 items-center gap-1">
              {search ? (
                <div data-shell="search" className="hidden md:block">
                  {search}
                </div>
              ) : null}
              {jobTray ? (
                <div data-shell="job-tray" className="hidden md:block">
                  {jobTray}
                </div>
              ) : null}
              {language ? (
                <div data-shell="language-slot" className="max-md:hidden">
                  {language}
                </div>
              ) : null}
              <NotificationBell {...notifications} />
              <UserMenu {...user} />
            </div>

            {status ? (
              <div
                data-shell="status"
                className="order-last flex w-full flex-wrap items-center gap-2 pb-2 md:order-none md:w-auto md:pb-0"
              >
                {status}
              </div>
            ) : null}
          </div>
        </header>

        {banner ? <div data-shell="banner">{banner}</div> : null}

        <main
          id="main-content"
          tabIndex={-1}
          className="min-w-0 flex-1 px-4 py-6 outline-none md:px-6 lg:px-8"
        >
          {children}
        </main>
      </div>
    </div>
  );
}

/** One sidebar section: a disclosure with its pages, a single link, or an icon on the rail. */
function SidebarSection({
  section,
  rail,
  forceOpen,
  Link,
  onNavigate,
  onRailPick,
}: {
  section: ShellNavSection;
  rail: boolean;
  forceOpen: boolean;
  Link: ShellLinkComponent;
  onNavigate: () => void;
  onRailPick: () => void;
}) {
  const panelId = useId();
  const hasCurrent = section.items.some((item) => item.current);
  const [open, setOpen] = useState(hasCurrent);
  // Navigating into a section opens it; leaving does not close it (the person may want it open).
  useEffect(() => {
    if (hasCurrent || forceOpen) setOpen(true);
  }, [hasCurrent, forceOpen]);

  const attention = section.items.reduce((sum, item) => sum + (item.badge?.count ?? 0), 0);
  const attentionLabel = section.items.find((item) => item.badge && item.badge.count > 0)?.badge
    ?.label;

  // Untitled section (flat navigation) or a module with one page: plain links.
  if (!section.label || section.items.length === 1) {
    return (
      <>
        {section.items.map((item) => (
          <li key={item.id}>
            <SidebarLink
              item={item}
              icon={section.icon}
              rail={rail}
              Link={Link}
              onNavigate={onNavigate}
            />
          </li>
        ))}
      </>
    );
  }

  if (rail) {
    return (
      <li>
        <Tooltip content={section.label} side="right">
          <button
            type="button"
            data-section={section.id}
            aria-label={section.label}
            onClick={onRailPick}
            className={
              "relative flex h-10 w-full items-center justify-center rounded-md " +
              (hasCurrent
                ? "bg-surface-inverse-active text-fg-inverse-accent"
                : "text-fg-inverse-muted hover:bg-surface-inverse-hover hover:text-fg-inverse")
            }
          >
            <SectionIcon name={section.icon} />
            {attention > 0 ? (
              <span
                aria-hidden="true"
                className="absolute end-2 top-2 size-2 rounded-full bg-[var(--n9-text-danger)]"
              />
            ) : null}
          </button>
        </Tooltip>
      </li>
    );
  }

  return (
    <li>
      <button
        type="button"
        data-section={section.id}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
        className={
          "flex h-9 w-full items-center gap-3 rounded-md px-3 text-start text-sm font-medium " +
          (hasCurrent
            ? "text-fg-inverse"
            : "text-fg-inverse-muted hover:bg-surface-inverse-hover hover:text-fg-inverse")
        }
      >
        <SectionIcon name={section.icon} />
        <span className="min-w-0 flex-1 truncate">{section.label}</span>
        {!open && attention > 0 && attentionLabel ? (
          <NavBadge badge={{ count: attention, label: attentionLabel }} />
        ) : null}
        <span
          aria-hidden="true"
          className={`inline-flex shrink-0 transition-transform duration-[var(--n9-motion-duration-fast)] ${open ? "" : "-rotate-90 rtl:rotate-90"}`}
        >
          <ChevronDownIcon />
        </span>
      </button>
      <ul id={panelId} hidden={!open} className="mt-0.5 mb-1 flex flex-col gap-0.5">
        {section.items.map((item) => (
          <li key={item.id}>
            <SidebarLink item={item} nested Link={Link} onNavigate={onNavigate} />
          </li>
        ))}
      </ul>
    </li>
  );
}

/** A page link in the sidebar: yellow indicator when current, lock glyph when gated. */
function SidebarLink({
  item,
  icon,
  nested = false,
  rail = false,
  Link,
  onNavigate,
}: {
  item: ShellNavItem;
  icon?: NavIconName;
  nested?: boolean;
  rail?: boolean;
  Link: ShellLinkComponent;
  onNavigate: () => void;
}) {
  const link = (
    <Link
      href={item.href}
      aria-current={item.current ? "page" : undefined}
      data-locked={item.locked ? "true" : undefined}
      aria-label={rail ? item.label : undefined}
      onClick={onNavigate}
      className={
        "relative flex min-h-9 items-center gap-3 rounded-md text-sm " +
        (rail ? "h-10 justify-center px-0 " : nested ? "py-1.5 ps-11 pe-3 " : "px-3 py-1.5 ") +
        (item.current
          ? "bg-surface-inverse-active font-medium text-fg-inverse before:absolute before:inset-y-1.5 before:start-0 before:w-0.5 before:rounded-full before:bg-surface-accent"
          : "text-fg-inverse-muted hover:bg-surface-inverse-hover hover:text-fg-inverse")
      }
    >
      {nested ? null : <SectionIcon name={item.icon ?? icon} />}
      {rail ? null : (
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate">{item.label}</span>
          {/* Touch users don't hover: in the drawer the explanation is written out. */}
          {item.locked ? (
            <span className="text-xs text-fg-inverse-muted lg:sr-only">
              <span className="sr-only">: </span>
              {item.locked.label}
            </span>
          ) : null}
        </span>
      )}
      {rail ? null : <NavBadge badge={item.badge} />}
      {item.locked && !rail ? (
        <span className="shrink-0 text-fg-inverse-muted">
          <LockIcon />
        </span>
      ) : null}
    </Link>
  );
  const tip = item.locked ? item.locked.label : rail ? item.label : null;
  return tip ? (
    <Tooltip content={tip} side="right">
      {link}
    </Tooltip>
  ) : (
    link
  );
}

/** Favourites / recently visited: a small titled list in the sidebar. */
function SidebarList({
  heading,
  icon,
  items,
  Link,
  onNavigate,
  dataShell,
}: {
  heading?: string;
  icon: NavIconName;
  items: ShellNavItem[];
  Link: ShellLinkComponent;
  onNavigate: () => void;
  dataShell: string;
}) {
  const headingId = useId();
  return (
    <section
      data-shell={dataShell}
      aria-labelledby={heading ? headingId : undefined}
      className="my-2"
    >
      {heading ? (
        <p
          id={headingId}
          className="flex items-center gap-2 px-3 pb-1 text-xs font-semibold tracking-wide text-fg-inverse-muted uppercase"
        >
          <span aria-hidden="true" className="inline-flex size-4 [&_svg]:size-4">
            <SectionIcon name={icon} />
          </span>
          {heading}
        </p>
      ) : null}
      <ul className="flex flex-col gap-0.5">
        {items.map((item) => (
          <li key={item.id}>
            <SidebarLink item={item} nested Link={Link} onNavigate={onNavigate} />
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Breadcrumbs; below 768 px only the current page shows. */
export function Breadcrumbs({
  label,
  crumbs,
  Link = DefaultLink,
}: {
  label: string;
  crumbs: ShellCrumb[];
  Link?: ShellLinkComponent;
}) {
  const collapsed = crumbs.length > 2;
  return (
    <nav aria-label={label} className="min-w-0">
      <ol className="flex min-w-0 items-center gap-1 text-sm text-fg-muted">
        {crumbs.map((crumb, index) => {
          const last = index === crumbs.length - 1;
          const hiddenOnPhone = collapsed && index < crumbs.length - 2;
          return (
            <li
              key={`${index}-${crumb.label}`}
              // Below 768 px only the current page shows (the top bar is narrow).
              className={`min-w-0 items-center gap-1 ${hiddenOnPhone ? "hidden md:flex" : "flex"} ${last ? "" : "max-md:hidden"}`}
            >
              {index > 0 || collapsed ? (
                <span
                  className={`text-fg-subtle rtl:-scale-x-100 ${index === 0 ? "md:hidden" : ""} ${last ? "max-md:hidden" : ""}`}
                  aria-hidden="true"
                >
                  <ChevronIcon />
                </span>
              ) : null}
              {last || !crumb.href ? (
                <span
                  aria-current={last ? "page" : undefined}
                  className="truncate font-medium text-fg"
                >
                  {crumb.label}
                </span>
              ) : (
                <Link href={crumb.href} className="truncate hover:text-fg hover:underline">
                  {crumb.label}
                </Link>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function NotificationBell({ label, count = 0, onOpen }: AppShellProps["notifications"]) {
  return (
    <button
      type="button"
      data-shell="notifications"
      className={`${TOP_BUTTON} relative`}
      aria-label={label}
      onClick={onOpen}
    >
      <BellIcon />
      {count > 0 ? (
        <span
          aria-hidden="true"
          className="absolute end-1.5 top-1.5 min-w-4 rounded-full bg-surface-accent px-1 text-center text-xs leading-4 font-semibold text-fg-on-accent tabular-nums"
        >
          {count > 99 ? "99+" : count}
        </span>
      ) : null}
    </button>
  );
}

function UserMenu({ label, name, detail, initials, items, appearance }: AppShellProps["user"]) {
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const appearanceId = useId();
  const button = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLUListElement>(null);
  const root = useRef<HTMLDivElement>(null);

  const menuItems = () => [
    ...(menu.current?.querySelectorAll<HTMLElement>("[role=menuitem], [role=menuitemradio]") ?? []),
  ];

  const close = useCallback((returnFocus: boolean) => {
    setOpen(false);
    if (returnFocus) button.current?.focus();
  }, []);

  useEffect(() => {
    if (!open) return;
    menuItems()[0]?.focus();
    const onPointer = (event: MouseEvent) => {
      if (!root.current?.contains(event.target as Node)) close(false);
    };
    document.addEventListener("mousedown", onPointer);
    return () => document.removeEventListener("mousedown", onPointer);
  }, [open, close]);

  const onMenuKey = (event: ReactKeyboardEvent<HTMLUListElement>) => {
    const list = menuItems();
    const index = list.indexOf(document.activeElement as HTMLElement);
    const focusAt = (i: number) => list[(i + list.length) % list.length]?.focus();
    switch (event.key) {
      case "ArrowDown":
        event.preventDefault();
        focusAt(index + 1);
        break;
      case "ArrowUp":
        event.preventDefault();
        focusAt(index - 1);
        break;
      case "Home":
        event.preventDefault();
        focusAt(0);
        break;
      case "End":
        event.preventDefault();
        focusAt(list.length - 1);
        break;
      case "Escape":
        event.preventDefault();
        close(true);
        break;
      case "Tab":
        close(false);
        break;
    }
  };

  const itemClass =
    "flex min-h-10 w-full items-center gap-2 px-3 text-start text-sm hover:bg-surface-muted focus:bg-surface-muted";

  return (
    <div ref={root} data-shell="user-menu" className="relative">
      <button
        ref={button}
        type="button"
        className={`${TOP_BUTTON} rounded-full`}
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        onClick={() => setOpen((value) => !value)}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" && !open) {
            event.preventDefault();
            setOpen(true);
          }
        }}
      >
        <span className="inline-flex size-8 items-center justify-center rounded-full bg-surface-inverse text-xs font-semibold text-fg-inverse ring-1 ring-border">
          {/* Initials are a decorative avatar (generated content); the name is `label`. */}
          {initials ? (
            <span
              aria-hidden="true"
              data-initials={initials}
              className="before:content-[attr(data-initials)]"
            />
          ) : (
            <UserIcon />
          )}
        </span>
      </button>
      <ul
        ref={menu}
        id={menuId}
        role="menu"
        aria-label={label}
        hidden={!open}
        onKeyDown={onMenuKey}
        className="absolute end-0 top-full z-50 mt-1 min-w-60 rounded-lg border border-border bg-surface py-1 text-fg shadow-elevation-2 [&_:focus-visible]:outline-border-focus"
      >
        {name ? (
          <li
            role="none"
            data-shell="user-identity"
            className="border-b border-border-subtle px-3 py-2 text-sm"
          >
            <span className="block truncate font-semibold">{name}</span>
            {detail ? <span className="block truncate text-xs text-fg-muted">{detail}</span> : null}
          </li>
        ) : null}
        {items.map((item) => (
          <li key={item.id} role="none">
            {item.href ? (
              <a
                role="menuitem"
                tabIndex={-1}
                href={item.href}
                className={itemClass}
                onClick={() => {
                  item.onSelect?.();
                  close(false);
                }}
              >
                {item.label}
              </a>
            ) : (
              <button
                role="menuitem"
                tabIndex={-1}
                type="button"
                className={itemClass}
                onClick={() => {
                  item.onSelect?.();
                  close(true);
                }}
              >
                {item.label}
              </button>
            )}
          </li>
        ))}
        {appearance ? (
          <li role="none" className="mt-1 border-t border-border-subtle pt-1">
            <p id={appearanceId} className="px-3 pt-1 pb-1 text-xs font-medium text-fg-subtle">
              {appearance.label}
            </p>
            <ul role="group" aria-labelledby={appearanceId}>
              {appearance.options.map((option) => {
                const checked = option.value === appearance.value;
                return (
                  <li key={option.value} role="none">
                    <button
                      role="menuitemradio"
                      aria-checked={checked}
                      tabIndex={-1}
                      type="button"
                      data-appearance={option.value}
                      className={itemClass}
                      onClick={() => appearance.onChange(option.value)}
                    >
                      <span aria-hidden="true" className="inline-flex size-4 text-fg">
                        {checked ? <CheckIcon /> : null}
                      </span>
                      {option.label}
                    </button>
                  </li>
                );
              })}
            </ul>
          </li>
        ) : null}
      </ul>
    </div>
  );
}
