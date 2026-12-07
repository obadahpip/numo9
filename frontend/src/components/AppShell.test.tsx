import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { vi } from "vitest";

import { AppShell } from "./AppShell";
import { appQueryClient } from "@/entitlements/store";
import { ACCOUNTING_FEATURES, entitlementsBody, entitlementsFetch } from "@/test/entitlements";
import { renderWithIntl } from "@/test/intl";

vi.mock("next/navigation", () => ({
  usePathname: () => "/p/firm/staff",
  useRouter: () => ({ push: vi.fn() }),
}));

beforeEach(() => {
  // The org switcher loads the user's organisations; these tests don't need the list.
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => undefined)),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  appQueryClient().clear();
});

describe("AppShell entitlements (U-03-T10…T12)", () => {
  it("locks gated modules in the navigation and keeps their links", async () => {
    const features = ACCOUNTING_FEATURES.filter((f) => !f.startsWith("accounting.contacts"));
    vi.stubGlobal("fetch", entitlementsFetch(entitlementsBody({ features })));
    renderWithIntl(
      <AppShell org="acme" modulePath="home">
        <h1>Home</h1>
      </AppShell>,
    );
    const nav = screen.getByRole("navigation", { name: "Main" });
    const contacts = await within(nav).findByRole("link", {
      name: /^Contacts ?: Accounting isn't in this organisation's package$/,
    });
    expect(contacts).toHaveAttribute("href", "/o/acme/contacts");
    expect(within(nav).getByRole("link", { name: "Documents" })).not.toHaveAttribute("data-locked");
  });

  it("shows the read-only notice under the top navigation", async () => {
    vi.stubGlobal(
      "fetch",
      entitlementsFetch(
        entitlementsBody({
          mode: "read_only",
          reason: "trial_ended",
          since: "2026-11-20T15:00:00+00:00",
        }),
      ),
    );
    renderWithIntl(
      <AppShell org="acme" modulePath="home">
        <h1>Home</h1>
      </AppShell>,
    );
    const notice = await screen.findByRole("region", { name: "Organisation status" });
    expect(notice).toHaveTextContent("read-only since 20 Nov 2026: the free trial ended.");
    expect(notice.closest('[data-shell="banner"]')).not.toBeNull();
  });
});

describe("Numo9 AppShell (A-10-T05)", () => {
  it("shows the organisation's primary navigation with the current module marked", () => {
    renderWithIntl(
      <AppShell org="acme" modulePath="accounting/journals">
        <h1>Journals</h1>
      </AppShell>,
    );
    const nav = screen.getByRole("navigation", { name: "Main" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual([
      "Home",
      "Contacts",
      "Accounting",
      "Banking",
      "Projects",
      "Inventory",
      "Finance",
      "Reports",
      "Documents",
      "Settings",
    ]);
    expect(within(nav).getByRole("link", { name: "Accounting" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(nav).getByRole("link", { name: "Settings" })).toHaveAttribute(
      "href",
      "/o/acme/settings/general",
    );
  });

  it("builds breadcrumbs from the organisation and the module", () => {
    renderWithIntl(
      <AppShell org="acme" modulePath="accounting/journals">
        <p>body</p>
      </AppShell>,
    );
    const trail = screen.getByRole("navigation", { name: "Breadcrumbs" });
    expect(within(trail).getByRole("link", { name: "acme" })).toHaveAttribute(
      "href",
      "/o/acme/home",
    );
    expect(within(trail).getByText("Journals")).toHaveAttribute("aria-current", "page");
  });

  it("reads Organisation / Settings / <section> on a settings page (A-05-T10)", () => {
    renderWithIntl(
      <AppShell org="acme" modulePath="settings/lock-dates">
        <p>body</p>
      </AppShell>,
    );
    const trail = screen.getByRole("navigation", { name: "Breadcrumbs" });
    expect(
      within(trail)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual(["acme", "Settings", "Lock dates"]);
    expect(within(trail).getByRole("link", { name: "Settings" })).toHaveAttribute(
      "href",
      "/o/acme/settings/general",
    );
    expect(within(trail).getByText("Lock dates")).toHaveAttribute("aria-current", "page");
    // A settings page is not a module: no gear.
    expect(screen.queryByRole("link", { name: /settings$/ })).toBeNull();
  });

  it.each([
    ["contacts", "Contacts settings", "/o/acme/settings/custom-fields"],
    ["accounting/chart-of-accounts", "Chart of accounts settings", "/o/acme/settings/general"],
    ["accounting/journals", "Journals settings", "/o/acme/settings/lock-dates"],
  ])("the %s gear opens its own settings section (gap-03)", (modulePath, name, href) => {
    renderWithIntl(
      <AppShell org="acme" modulePath={modulePath}>
        <p>body</p>
      </AppShell>,
    );
    expect(screen.getByRole("link", { name })).toHaveAttribute("href", href);
  });

  it("shows no gear on a module without a settings section", () => {
    renderWithIntl(
      <AppShell org="acme" modulePath="home">
        <p>body</p>
      </AppShell>,
    );
    expect(document.querySelector("[data-module-settings]")).toBeNull();
  });

  it("labels every control from the en-CA catalogue", async () => {
    const user = userEvent.setup();
    renderWithIntl(
      <AppShell org="acme" modulePath="home">
        <p>body</p>
      </AppShell>,
    );
    expect(screen.getByRole("link", { name: "Skip to content" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Numo9 home" })).toHaveAttribute(
      "href",
      "/o/acme/home",
    );
    expect(screen.getByRole("button", { name: "Notifications" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open navigation" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Account menu" }));
    expect(screen.getByRole("menuitem", { name: "Organisation settings" })).toHaveAttribute(
      "href",
      "/o/acme/settings/general",
    );
    // Q-04-T12: the status page, through /status (redirects to NUMO9_STATUS_URL)
    expect(screen.getByRole("menuitem", { name: "System status" })).toHaveAttribute(
      "href",
      "/status",
    );
  });

  it("outside an organisation renders the shell without module links", () => {
    renderWithIntl(
      <AppShell>
        <p>body</p>
      </AppShell>,
    );
    expect(within(screen.getByRole("navigation", { name: "Main" })).queryAllByRole("link")).toEqual(
      [],
    );
    expect(screen.getByRole("link", { name: "Numo9 home" })).toHaveAttribute("href", "/");
  });
});

describe("AppShell impersonation bar (U-06-T11)", () => {
  const session = {
    id: "s-1",
    actor: { id: "a", name: "Sam Support", email: "sam@numo9.ca" },
    user: { id: "u", name: "Dana Lee", email: "dana@maple.ca" },
    organisation: { id: "org-1", name: "Maple Leaf Supply" },
    reason: "Ticket #42",
    started_at: new Date(Date.now() - 60_000).toISOString(),
    expires_at: new Date(Date.now() + 20 * 60_000).toISOString(),
    ended_at: null,
    end_reason: "",
  };

  it.each([
    ["an organisation page", { org: "org-1", modulePath: "home" }],
    ["a page outside an organisation", { section: "Profile" }],
  ])("is visible on %s while a session is open", async (_name, props) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) =>
        String(input).includes("/platform/impersonation/current")
          ? new Response(JSON.stringify({ session, ended: null }), {
              headers: { "Content-Type": "application/json" },
            })
          : new Promise<Response>(() => undefined),
      ),
    );
    renderWithIntl(
      <AppShell {...props}>
        <h1>Page</h1>
      </AppShell>,
    );
    const bar = await screen.findByRole("region", { name: "Support session" });
    expect(bar).toHaveTextContent("You're signed in as Dana Lee in Maple Leaf Supply");
    expect(within(bar).getByRole("button", { name: "End session" })).toBeVisible();
  });
});
