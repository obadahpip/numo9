import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { vi } from "vitest";

import { AppShell } from "./AppShell";
import { appQueryClient } from "@/entitlements/store";
import { ACCOUNTING_FEATURES, entitlementsBody, entitlementsFetch } from "@/test/entitlements";
import { MY_ORGANISATIONS_URL, resetMyOrganisations } from "@/org/myOrganisations";
import { renderWithIntl } from "@/test/intl";

/** `GET /me/organisations` answers with Acme; every other call stays pending. */
function organisationsFetch() {
  return vi.fn((url: string) =>
    String(url) === MY_ORGANISATIONS_URL
      ? Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "acme",
                name: "Acme Ltd.",
                status: "active",
                time_zone: "America/Toronto",
                membership: { role: "owner" },
                via_practices: [],
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        )
      : new Promise(() => undefined),
  );
}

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
  resetMyOrganisations();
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
    // Z-02-T02: Documents is a closed sidebar section; its pages are in the DOM, hidden.
    expect(
      within(nav).getByRole("link", { name: "Document library", hidden: true }),
    ).not.toHaveAttribute("data-locked");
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
  it("shows the organisation's sidebar with the current page marked (Z-02-T02)", () => {
    renderWithIntl(
      <AppShell org="acme" modulePath="accounting/journals">
        <h1>Journals</h1>
      </AppShell>,
    );
    const nav = screen.getByRole("navigation", { name: "Main" });
    // Module groups are disclosure buttons; one-page modules are plain links.
    expect(
      within(nav)
        .getAllByRole("button")
        .map((button) => button.textContent),
    ).toEqual([
      "Home",
      "Sales",
      "Purchases",
      "Banking",
      "Accounting",
      "Tax",
      "Inventory",
      "Payroll",
      "People",
      "My workspace",
      "Projects",
      "Finance",
      "Reports",
      "Documents",
    ]);
    expect(within(nav).getByRole("button", { name: "Accounting" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(within(nav).getByRole("button", { name: "Sales" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    expect(within(nav).getByRole("link", { name: "Journals" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(nav).getByRole("link", { name: "Contacts" })).toHaveAttribute(
      "href",
      "/o/acme/contacts",
    );
    expect(within(nav).getByRole("link", { name: "Settings" })).toHaveAttribute(
      "href",
      "/o/acme/settings/general",
    );
  });

  it("stars the current page into the organisation's favourites (Z-02-T02)", async () => {
    const user = userEvent.setup();
    window.localStorage.clear();
    renderWithIntl(
      <AppShell org="acme" modulePath="accounting/journals">
        <h1>Journals</h1>
      </AppShell>,
    );
    const star = screen.getByRole("button", { name: "Add Journals to favourites" });
    await user.click(star);
    expect(screen.getByRole("button", { name: "Remove Journals from favourites" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    const favourites = screen.getByRole("region", { name: "Favourites" });
    expect(within(favourites).getByRole("link", { name: "Journals" })).toHaveAttribute(
      "href",
      "/o/acme/accounting/journals",
    );
    // Stored per organisation: another organisation starts empty.
    expect(
      JSON.parse(window.localStorage.getItem("numo9.shell.v1.org.acme") ?? "{}"),
    ).toMatchObject({ favourites: ["accounting-journals"] });
    expect(window.localStorage.getItem("numo9.shell.v1.org.other")).toBeNull();
  });

  it("switches the appearance from the account menu (Z-02-T02)", async () => {
    const user = userEvent.setup();
    window.localStorage.clear();
    renderWithIntl(
      <AppShell org="acme" modulePath="home">
        <h1>Home</h1>
      </AppShell>,
    );
    await user.click(screen.getByRole("button", { name: "Account menu" }));
    await user.click(screen.getByRole("menuitemradio", { name: "Dark" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(window.localStorage.getItem("numo9.appearance")).toBe("dark");
    await user.click(screen.getByRole("menuitemradio", { name: "Light" }));
    expect(document.documentElement.dataset.theme).toBeUndefined();
  });

  it("signs out from the account menu and opens the sign-in page (Z-02-T08)", async () => {
    const user = userEvent.setup();
    // The CSRF token first, then the session DELETE answers 401: signed out.
    const fetchMock = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>((url) =>
      Promise.resolve(
        String(url) === "/api/v1/auth/csrf"
          ? new Response(JSON.stringify({ csrfToken: "token" }), {
              status: 200,
              headers: { "Content-Type": "application/json" },
            })
          : new Response(JSON.stringify({ status: 401, meta: { is_authenticated: false } }), {
              status: 401,
              headers: { "Content-Type": "application/json" },
            }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const assign = vi.fn();
    const original = window.location;
    Object.defineProperty(window, "location", {
      configurable: true,
      value: { ...original, assign },
    });
    try {
      renderWithIntl(
        <AppShell org="acme" modulePath="home">
          <h1>Home</h1>
        </AppShell>,
      );
      await user.click(screen.getByRole("button", { name: "Account menu" }));
      await user.click(screen.getByRole("menuitem", { name: "Sign out" }));
      await vi.waitFor(() => expect(assign).toHaveBeenCalledWith("/login"));
      expect(
        fetchMock.mock.calls.some(
          ([url, init]) =>
            String(url).endsWith("/_allauth/browser/v1/auth/session") && init?.method === "DELETE",
        ),
      ).toBe(true);
    } finally {
      Object.defineProperty(window, "location", { configurable: true, value: original });
    }
  });

  it("builds breadcrumbs from the organisation's name and the module", async () => {
    vi.stubGlobal("fetch", organisationsFetch());
    renderWithIntl(
      <AppShell org="acme" modulePath="accounting/journals">
        <p>body</p>
      </AppShell>,
    );
    const trail = screen.getByRole("navigation", { name: "Breadcrumbs" });
    expect(await within(trail).findByRole("link", { name: "Acme Ltd." })).toHaveAttribute(
      "href",
      "/o/acme/home",
    );
    expect(within(trail).getByText("Journals")).toHaveAttribute("aria-current", "page");
  });

  it("reads Organisation / Settings / <section> on a settings page (A-05-T10)", async () => {
    vi.stubGlobal("fetch", organisationsFetch());
    renderWithIntl(
      <AppShell org="acme" modulePath="settings/lock-dates">
        <p>body</p>
      </AppShell>,
    );
    const trail = screen.getByRole("navigation", { name: "Breadcrumbs" });
    await within(trail).findByText("Acme Ltd.");
    expect(
      within(trail)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual(["Acme Ltd.", "Settings", "Lock dates"]);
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
