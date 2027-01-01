import type { ReactNode } from "react";

import { cn } from "../primitives/cn";
import type { ShellLinkComponent } from "../shell/AppShell";

/**
 * Page header (Z-02-T03): the one header of every working page — title (`h1`), optional status,
 * description and meta line, the page's primary action and its secondary actions, a back link for
 * record and form pages, and an optional row of contextual navigation (tabs, segmented control).
 *
 * The title stands on the page's colour band (Z-03: the shell measures this header and ends the
 * band under it), so the header itself has no card and no rule. The breadcrumbs sit above it in
 * the shell, so the header does not repeat them.
 *
 * No user-visible text of its own: every string arrives through props.
 */

const DefaultLink: ShellLinkComponent = (props) => <a {...props} />;

export interface PageHeaderProps {
  title: ReactNode;
  /** Id of the `h1`, for `aria-labelledby` on the page region. */
  titleId?: string;
  /** Status next to the title (a `StatusBadge`), e.g. Draft, Awaiting payment. */
  status?: ReactNode;
  /** One sentence: what the page is for. */
  description?: ReactNode;
  /** Small secondary facts under the title (record number, dates, owner …). */
  meta?: ReactNode;
  /** The page's main action (usually one primary `Button`). */
  primaryAction?: ReactNode;
  /** Other actions, shown before the primary one (secondary / ghost buttons, a menu). */
  actions?: ReactNode;
  /** Back link for record and form pages ("Invoices"). */
  back?: { label: string; href: string };
  /** Contextual navigation under the header (Tabs, SegmentedControl, filters). */
  children?: ReactNode;
  linkComponent?: ShellLinkComponent;
  className?: string;
}

export function PageHeader({
  title,
  titleId,
  status,
  description,
  meta,
  primaryAction,
  actions,
  back,
  children,
  linkComponent: Link = DefaultLink,
  className,
}: PageHeaderProps) {
  return (
    <header data-component="page-header" data-page-band="" className={cn("mb-9", className)}>
      {back ? (
        <Link
          href={back.href}
          data-page-back=""
          className="group mb-1.5 inline-flex items-center gap-1.5 rounded-sm text-sm font-medium text-fg-muted hover:text-fg"
        >
          <span
            aria-hidden="true"
            className="transition-transform duration-[var(--n9-motion-duration-base)] ease-enter group-hover:-translate-x-0.5 rtl:-scale-x-100"
          >
            ←
          </span>
          {back.label}
        </Link>
      ) : null}
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        {/* With little room left beside the title the actions go below it. */}
        <div className="min-w-[min(100%,15rem)] flex-1">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h1 id={titleId} className="page-title max-w-full break-words">
              {title}
            </h1>
            {status ? <span className="shrink-0">{status}</span> : null}
          </div>
          {meta ? (
            <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-fg-muted">
              {meta}
            </div>
          ) : null}
          {description ? (
            <p className="mt-1 max-w-3xl text-sm text-fg-muted">{description}</p>
          ) : null}
        </div>
        {primaryAction || actions ? (
          <div
            data-page-actions=""
            className="flex shrink-0 flex-wrap items-center gap-2 max-md:w-full max-md:[&>*]:flex-1"
          >
            {actions}
            {primaryAction}
          </div>
        ) : null}
      </div>
      {children ? <div className="mt-4">{children}</div> : null}
    </header>
  );
}

export interface PageSectionProps {
  title?: ReactNode;
  /** Heading level of the title (default 2). */
  level?: 2 | 3;
  description?: ReactNode;
  actions?: ReactNode;
  /**
   * `plain` (default): a titled block on the page background — most sections need no box.
   * `panel`: a bordered white surface, for content that is one object (a table, a summary).
   */
  variant?: "plain" | "panel";
  children: ReactNode;
  className?: string;
  id?: string;
}

/** A titled section of a page (Z-02-T03). Prefer `plain`: not every section is a card. */
export function PageSection({
  title,
  level = 2,
  description,
  actions,
  variant = "plain",
  children,
  className,
  id,
}: PageSectionProps) {
  const Heading = level === 2 ? "h2" : "h3";
  const headingId = id ? `${id}-title` : undefined;
  return (
    <section
      id={id}
      aria-labelledby={title && headingId ? headingId : undefined}
      data-component="page-section"
      data-variant={variant}
      className={cn(
        "min-w-0",
        variant === "panel" && "rounded-lg border border-border bg-surface",
        className,
      )}
    >
      {title || actions ? (
        <div
          className={cn(
            "flex flex-wrap items-end justify-between gap-x-4 gap-y-2",
            variant === "panel" ? "border-b border-border-subtle px-4 py-3" : "mb-3",
          )}
        >
          <div className="min-w-0">
            {title ? (
              <Heading
                id={headingId}
                className={cn(
                  "font-bold tracking-tight text-fg",
                  level === 2 ? "text-xl" : "text-base",
                )}
              >
                {title}
              </Heading>
            ) : null}
            {description ? <p className="mt-0.5 text-sm text-fg-muted">{description}</p> : null}
          </div>
          {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
        </div>
      ) : null}
      <div className={variant === "panel" ? "p-4" : undefined}>{children}</div>
    </section>
  );
}
