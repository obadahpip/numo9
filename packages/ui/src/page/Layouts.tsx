"use client";

import { useId, type ReactNode } from "react";

import { useGlide } from "../craft/useGlide";
import { cn } from "../primitives/cn";
import type { ShellLinkComponent } from "../shell/AppShell";

/**
 * Page templates (Z-02-T03). Each is a layout only — header, regions, responsive behaviour — around
 * the existing building blocks (DataGrid, Form, ReportTable, states). Pages pass the content; the
 * template decides where it goes, so every module's lists, records, forms, reports and settings
 * read the same way.
 */

const DefaultLink: ShellLinkComponent = (props) => <a {...props} />;

// ---- list --------------------------------------------------------------------------------------

export interface ListPageProps {
  /** `PageHeader` with the primary action ("New invoice"). */
  header: ReactNode;
  /** Summary metrics above the list (OverviewTiles / KeyFigures), when they help decide. */
  summary?: ReactNode;
  /** Search, status filters, saved views, density — one row that wraps on small screens. */
  toolbar?: ReactNode;
  /** Shown instead of the toolbar while rows are selected (bulk actions). */
  bulkBar?: ReactNode;
  /** The DataGrid (or EmptyState / ErrorState / skeleton). */
  children: ReactNode;
  /** Advanced filter drawer (a `Drawer`), rendered outside the flow. */
  filters?: ReactNode;
}

/** List page: header → summary → toolbar (or bulk bar) → grid. Full width for wide tables. */
export function ListPage({ header, summary, toolbar, bulkBar, children, filters }: ListPageProps) {
  return (
    <div data-component="list-page" className="flex min-w-0 flex-col">
      {header}
      {summary ? <div className="mb-6">{summary}</div> : null}
      {bulkBar || toolbar ? (
        <div
          data-list-toolbar={bulkBar ? "bulk" : "filters"}
          className={cn(
            "mb-3 flex min-h-10 flex-wrap items-center gap-2",
            Boolean(bulkBar) &&
              "sticky top-[calc(var(--n9-size-top-nav)+0.5rem)] z-10 rounded-md border border-border bg-surface px-3 py-2 shadow-elevation-1",
          )}
        >
          {bulkBar ?? toolbar}
        </div>
      ) : null}
      <div className="min-w-0">{children}</div>
      {filters}
    </div>
  );
}

// ---- record ------------------------------------------------------------------------------------

export interface RecordPageProps {
  /** `PageHeader` with back link, identity, status and the record's actions. */
  header: ReactNode;
  /** Key figures (total, paid, balance due) right under the header. */
  figures?: ReactNode;
  /** Main column: overview, lines, related records. */
  children: ReactNode;
  /**
   * Side column (≥ 1280 px beside the main column, below it on smaller screens): attachments,
   * notes, activity timeline, audit history where authorised.
   */
  aside?: ReactNode;
  /** Accessible name of the side column ("Record details"). */
  asideLabel?: string;
}

/** Record details: header → key figures → main + side column. */
export function RecordPage({ header, figures, children, aside, asideLabel }: RecordPageProps) {
  return (
    <div data-component="record-page" className="flex min-w-0 flex-col">
      {header}
      {figures ? <div className="mb-6">{figures}</div> : null}
      <div
        className={cn(
          "grid min-w-0 gap-6",
          Boolean(aside) &&
            "xl:grid-cols-[minmax(0,1fr)_20rem] 2xl:grid-cols-[minmax(0,1fr)_22rem]",
        )}
      >
        <div className="flex min-w-0 flex-col gap-6">{children}</div>
        {aside ? (
          <aside aria-label={asideLabel} className="flex min-w-0 flex-col gap-6">
            {aside}
          </aside>
        ) : null}
      </div>
    </div>
  );
}

// ---- form --------------------------------------------------------------------------------------

export interface FormSectionProps {
  title: ReactNode;
  /** Contextual guidance: what these fields are for, where they show up. */
  description?: ReactNode;
  children: ReactNode;
  className?: string;
}

/**
 * One group of a form: title and guidance on the start side, fields on the end side from 1024 px
 * (stacked below). Sections are separated by a rule, not boxed.
 */
export function FormSection({ title, description, children, className }: FormSectionProps) {
  const id = useId();
  return (
    <section
      aria-labelledby={id}
      data-component="form-section"
      className={cn(
        "grid gap-4 border-t border-border py-6 first:border-t-0 first:pt-0 lg:grid-cols-[16rem_minmax(0,1fr)] lg:gap-8",
        className,
      )}
    >
      <div className="min-w-0">
        <h2 id={id} className="text-xl font-bold tracking-tight text-fg">
          {title}
        </h2>
        {description ? <p className="mt-1 text-sm text-fg-muted">{description}</p> : null}
      </div>
      <div className="flex min-w-0 flex-col gap-4">{children}</div>
    </section>
  );
}

export interface FormPageProps {
  header: ReactNode;
  /** FormSections (inside the caller's `<form>` / `Form`). */
  children: ReactNode;
  /** A live summary beside the form from 1280 px (document totals, what will be posted). */
  summary?: ReactNode;
  summaryLabel?: string;
  /** The StickySaveBar (or the form's own sticky actions). */
  actions?: ReactNode;
}

/** Form page: header → sections (+ summary column) → sticky actions. Max 72 rem for reading. */
export function FormPage({ header, children, summary, summaryLabel, actions }: FormPageProps) {
  return (
    <div data-component="form-page" className="flex min-w-0 flex-col">
      {header}
      <div
        className={cn(
          "grid min-w-0 gap-8",
          summary ? "xl:grid-cols-[minmax(0,1fr)_20rem]" : "max-w-6xl",
        )}
      >
        <div className="min-w-0">{children}</div>
        {summary ? (
          <aside
            aria-label={summaryLabel}
            className="min-w-0 xl:sticky xl:top-[calc(var(--n9-size-top-nav)+1.5rem)] xl:self-start"
          >
            {summary}
          </aside>
        ) : null}
      </div>
      {actions}
    </div>
  );
}

// ---- report ------------------------------------------------------------------------------------

export interface ReportWorkspaceProps {
  /** `PageHeader` with the report name, period and the export actions. */
  header: ReactNode;
  /**
   * Report controls: period, accounting / tax book (SegmentedControl), comparison, options.
   * One row that wraps; hidden when printing.
   */
  controls?: ReactNode;
  /**
   * The book being viewed, always visible above the report ("Tax book") — dual-book rule: the
   * person always knows which book the figures come from. Printed too.
   */
  bookNotice?: ReactNode;
  /**
   * Which book the notice names: `tax` and `comparison` get their own tint so the tax book is
   * never mistaken for the accounting book (the notice's words still say which book it is).
   */
  bookTone?: "accounting" | "tax" | "comparison";
  /** The ReportTable (full width; scrolls inside itself, never the page). */
  children: ReactNode;
  /** Notes under the report (basis, rounding, generated time). */
  footnote?: ReactNode;
}

/** Report workspace: header → controls → book notice → report → footnote; print friendly. */
export function ReportWorkspace({
  header,
  controls,
  bookNotice,
  bookTone = "accounting",
  children,
  footnote,
}: ReportWorkspaceProps) {
  return (
    <div data-component="report-workspace" className="flex min-w-0 flex-col print:block">
      {header}
      {controls ? (
        <div
          data-report-controls=""
          className="mb-4 flex flex-wrap items-center gap-2 print:hidden"
        >
          {controls}
        </div>
      ) : null}
      {bookNotice ? (
        <div
          data-report-book={bookTone}
          className={cn(
            "mb-4 inline-flex w-fit items-center gap-2 rounded-full border px-3.5 py-1.5 text-sm font-medium",
            bookTone === "tax"
              ? "border-border-info bg-surface-info-subtle text-fg"
              : bookTone === "comparison"
                ? "border-border-warning bg-surface-warning-subtle text-fg"
                : "border-border bg-surface-subtle text-fg",
          )}
        >
          <span
            aria-hidden="true"
            className={cn(
              "size-2 rounded-full",
              bookTone === "tax"
                ? "bg-[var(--n9-text-info)]"
                : bookTone === "comparison"
                  ? "bg-[var(--n9-text-warning)]"
                  : "bg-fg-subtle",
            )}
          />
          {bookNotice}
        </div>
      ) : null}
      <div className="min-w-0 overflow-x-auto rounded-lg border border-border bg-surface print:overflow-visible print:border-0">
        {children}
      </div>
      {footnote ? <div className="mt-3 text-xs text-fg-subtle">{footnote}</div> : null}
    </div>
  );
}

// ---- settings ----------------------------------------------------------------------------------

export interface SettingsNavItem {
  id: string;
  label: string;
  href: string;
  current?: boolean;
}

export interface SettingsNavGroup {
  id: string;
  label: string;
  items: SettingsNavItem[];
}

export interface SettingsLayoutProps {
  /** Accessible name of the settings navigation ("Settings"). */
  navLabel: string;
  groups: SettingsNavGroup[];
  header: ReactNode;
  children: ReactNode;
  linkComponent?: ShellLinkComponent;
}

/**
 * Settings: grouped section navigation on the start side (≥ 1024 px; a horizontal, scrollable
 * row of the current group's sections below), the section's header and content beside it.
 */
export function SettingsLayout({
  navLabel,
  groups,
  header,
  children,
  linkComponent: Link = DefaultLink,
}: SettingsLayoutProps) {
  const currentGroup = groups.find((group) => group.items.some((item) => item.current));
  const linkClass = (current?: boolean) =>
    cn(
      "relative flex min-h-10 items-center rounded-[0.75rem] px-3.5 text-sm whitespace-nowrap",
      current
        ? "font-semibold text-fg group-[:not([data-glide-ready])]/settings:bg-tone-note max-lg:bg-tone-note"
        : "text-fg-muted hover:bg-surface-muted hover:text-fg",
    );
  const { list, pill } = useGlide<HTMLDivElement>({
    selector: 'a[aria-current="page"]',
    remember: "settings",
    watch: currentGroup?.items.find((item) => item.current)?.id,
  });
  return (
    <div
      data-component="settings-layout"
      className="grid min-w-0 gap-6 lg:grid-cols-[14rem_minmax(0,1fr)] lg:gap-10"
    >
      <nav
        aria-label={navLabel}
        className="min-w-0 lg:sticky lg:top-[calc(var(--n9-size-top-nav)+1.5rem)] lg:self-start"
      >
        <div ref={list} className="group/settings relative flex flex-col gap-5 max-lg:hidden">
          <span ref={pill} aria-hidden="true" className="n9-glide rounded-[0.75rem] bg-tone-note" />
          {groups.map((group) => (
            <div key={group.id}>
              <p className="px-3.5 pb-1 text-xs font-medium text-fg-subtle">{group.label}</p>
              <ul className="flex flex-col gap-0.5">
                {group.items.map((item) => (
                  <li key={item.id}>
                    <Link
                      href={item.href}
                      aria-current={item.current ? "page" : undefined}
                      className={linkClass(item.current)}
                    >
                      {item.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        {/* Below 1024 px: the current group's sections as a scrollable row. */}
        <ul className="-mx-4 flex gap-1 overflow-x-auto px-4 pb-1 lg:hidden" data-settings-row="">
          {(currentGroup ?? groups[0])?.items.map((item) => (
            <li key={item.id}>
              <Link
                href={item.href}
                aria-current={item.current ? "page" : undefined}
                className={linkClass(item.current)}
              >
                {item.label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      <div className="min-w-0 max-w-4xl">
        {header}
        {children}
      </div>
    </div>
  );
}
