import type { Meta, StoryObj } from "@storybook/react";

import { OrgSwitcher } from "../org-switcher/OrgSwitcher";
import { sampleOrganisations, switcherLabels } from "../org-switcher/fixtures";
import { AppShell } from "./AppShell";
import { sampleSections, sampleShell, sampleShellLabels } from "./fixtures";

/**
 * Application shell (A-10-T05, sidebar layout Z-02-T02) with the real org switcher (A-01-T14).
 * Slots shown with stand-ins: search and quick create (A-09), job tray (A-08). Use the viewport
 * toolbar to check 360 / 768 / 1024 / 1440 px, and the theme toolbar for dark.
 */
const ShellOrgSwitcher = () => (
  <OrgSwitcher
    labels={switcherLabels}
    active={sampleOrganisations[0]!}
    organisations={sampleOrganisations}
    recentIds={sampleOrganisations.map((org) => org.id)}
    hrefFor={(org) => `/o/${org.id}/home`}
    onNavigate={() => undefined}
    directoryHref="/p/abuodeh-cpa/directory"
  />
);

const SearchStandIn = () => (
  <button
    type="button"
    className="flex h-9 w-64 items-center rounded-md border border-border bg-surface-subtle px-3 text-sm text-fg-subtle"
  >
    Search or jump to… Ctrl+K
  </button>
);

const JobTrayStandIn = () => (
  <button
    type="button"
    aria-label="Background jobs, 1 running"
    className="inline-flex size-touch-target items-center justify-center rounded-md text-fg-muted hover:bg-surface-muted"
  >
    <span aria-hidden="true">⧗</span>
  </button>
);

const TrialChip = () => (
  <span className="rounded-full border border-yellow-600 bg-surface-accent-subtle px-3 py-0.5 text-xs font-semibold text-fg-accent-strong">
    Trial — 23 days left
  </span>
);

const meta: Meta<typeof AppShell> = {
  title: "Layout/AppShell",
  component: AppShell,
  parameters: { layout: "fullscreen" },
  args: {
    ...sampleShell,
    labels: sampleShellLabels,
    navSections: sampleSections,
    favourites: [
      { id: "fav-journals", label: "Journals", href: "/o/maple-leaf/accounting/journals" },
    ],
    recent: [{ id: "recent-bills", label: "Bills", href: "/o/maple-leaf/purchases/bills" }],
    pageFavourite: {
      active: false,
      label: "Add Invoices to favourites",
      onToggle: () => undefined,
    },
    orgSwitcher: <ShellOrgSwitcher />,
    search: <SearchStandIn />,
    jobTray: <JobTrayStandIn />,
    status: <TrialChip />,
    children: (
      <>
        <h1 className="text-2xl font-bold">Home</h1>
        <p className="mt-2 text-fg-muted">Page content goes here.</p>
      </>
    ),
  },
};
export default meta;

type Story = StoryObj<typeof AppShell>;

export const Organisation: Story = {};

/** Z-02-T02: the sidebar folded into the icon rail (≥ 1024 px). */
export const CollapsedSidebar: Story = {
  name: "Collapsed sidebar (icon rail)",
  args: { collapsed: true },
};

/** Z-02-T02: the flat navigation (practice pages, console) still renders as one list. */
export const FlatNavigation: Story = {
  args: { navSections: undefined, favourites: [], recent: [], pageFavourite: undefined },
};

/** U-03-T11/T12: a gated module keeps its place with a lock glyph; the read-only notice slot. */
export const LockedModuleAndReadOnly: Story = {
  name: "Locked module + read-only notice",
  args: {
    navSections: undefined,
    nav: [
      ...sampleShell.nav,
      {
        id: "payroll",
        label: "Payroll",
        href: "/o/maple-leaf/payroll",
        locked: { label: "Payroll isn't in this organisation's package" },
      },
    ],
    banner: (
      <section
        aria-label="Organisation status"
        className="border-b border-border bg-surface-warning-subtle px-4 py-3 text-sm text-fg md:px-6"
      >
        <strong>
          This organisation has been read-only since 20 Nov 2026: the payment failed and the grace
          period ended.
        </strong>{" "}
        You can still see and export everything.{" "}
        <a href="#subscription" className="font-semibold underline">
          Reactivate the subscription
        </a>
      </section>
    ),
  },
};

export const OrganisationWithoutPractice: Story = {
  args: { practiceNav: undefined, status: undefined },
};

export const EmptySlots: Story = {
  args: {
    orgSwitcher: undefined,
    search: undefined,
    jobTray: undefined,
    status: undefined,
    practiceNav: undefined,
    notifications: { label: "Notifications" },
    user: { label: "Account menu", items: [] },
  },
};

export const Phone: Story = {
  parameters: { viewport: { defaultViewport: "sm" } },
};

export const Tablet: Story = {
  parameters: { viewport: { defaultViewport: "md" } },
};
