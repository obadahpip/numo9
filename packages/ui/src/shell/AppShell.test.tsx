import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { AppShell, Breadcrumbs, type ShellNavSection } from "./AppShell";
import { sampleShell } from "./fixtures";

function renderShell(overrides: Partial<typeof sampleShell> = {}) {
  return render(
    <AppShell {...sampleShell} {...overrides}>
      <h1>Home</h1>
    </AppShell>,
  );
}

describe("AppShell regions (A-10-T05)", () => {
  it("renders banner, main navigation, practice navigation, breadcrumbs and main", () => {
    renderShell({ orgSwitcher: <span>Maple Leaf Supply Ltd.</span>, jobTray: <span>Jobs</span> });

    expect(screen.getByRole("banner")).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Practice" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Breadcrumbs" })).toBeInTheDocument();
    expect(screen.getByRole("main")).toHaveAttribute("id", "main-content");
    expect(screen.getByText("Maple Leaf Supply Ltd.", { selector: "span" })).toBeInTheDocument();
    expect(screen.getByText("Jobs")).toBeInTheDocument();
  });

  it("links the brand mark and the skip link", () => {
    renderShell();
    expect(screen.getByRole("link", { name: "Numo9 — Home" })).toHaveAttribute(
      "href",
      "/o/maple-leaf/home",
    );
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute(
      "href",
      "#main-content",
    );
  });

  it("marks the current module with aria-current=page", () => {
    renderShell();
    const main = screen.getByRole("navigation", { name: "Main" });
    expect(within(main).getByRole("link", { name: "Home" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(main).getByRole("link", { name: "Contacts" })).not.toHaveAttribute(
      "aria-current",
    );
  });

  it("keeps a locked module in the navigation with a lock glyph and its explanation (U-03-T11)", async () => {
    const locked = { label: "Payroll isn't in this organisation's package" };
    renderShell({
      nav: [
        ...sampleShell.nav,
        { id: "payroll", label: "Payroll", href: "/o/maple-leaf/payroll", locked },
      ],
    });
    const main = screen.getByRole("navigation", { name: "Main" });
    // jsdom's accessible-name algorithm adds a space before the visually hidden part.
    const link = within(main).getByRole("link", {
      name: /^Payroll ?: Payroll isn't in this organisation's package$/,
    });
    expect(link).toHaveAttribute("href", "/o/maple-leaf/payroll"); // never removed or redirected
    expect(link).toHaveAttribute("data-locked", "true");
    expect(link.querySelector('[data-icon="lock"]')).not.toBeNull();
    expect(within(main).getByRole("link", { name: "Home" })).not.toHaveAttribute("data-locked");
    await userEvent.hover(link);
    expect(await screen.findByRole("tooltip")).toHaveTextContent(locked.label);
  });

  it("shows a navigation item's attention badge, read out, hidden at zero (K-09-T24)", () => {
    const badge = { count: 3, label: "3 assurance findings need attention" };
    const { rerender } = render(
      <AppShell
        {...sampleShell}
        nav={sampleShell.nav.map((item) => (item.id === "contacts" ? { ...item, badge } : item))}
      >
        <h1>Home</h1>
      </AppShell>,
    );
    const main = screen.getByRole("navigation", { name: "Main" });
    const link = within(main).getByRole("link", { name: /Contacts ?3 assurance findings/ });
    expect(link.querySelector("[data-nav-badge]")).toHaveTextContent("3");
    rerender(
      <AppShell
        {...sampleShell}
        nav={sampleShell.nav.map((item) =>
          item.id === "contacts" ? { ...item, badge: { ...badge, count: 0 } } : item,
        )}
      >
        <h1>Home</h1>
      </AppShell>,
    );
    expect(document.querySelector("[data-nav-badge]")).toBeNull();
  });

  it("renders the banner slot under the top navigation", () => {
    renderShell({ banner: <p role="status">Read-only</p> });
    const slot = document.querySelector('[data-shell="banner"]');
    expect(slot).not.toBeNull();
    expect(slot).toHaveTextContent("Read-only");
  });

  it("omits empty slots", () => {
    renderShell({ practiceNav: undefined, breadcrumbs: [] });
    expect(screen.queryByRole("navigation", { name: "Practice" })).toBeNull();
    expect(screen.queryByRole("navigation", { name: "Breadcrumbs" })).toBeNull();
    expect(document.querySelector('[data-shell="org-switcher"]')).toBeNull();
    expect(document.querySelector('[data-shell="job-tray"]')).toBeNull();
    expect(document.querySelector('[data-shell="banner"]')).toBeNull();
  });

  it("uses the supplied link component for every link", () => {
    const Link = ({
      href,
      ...props
    }: { href: string } & React.AnchorHTMLAttributes<HTMLAnchorElement>) => (
      <a data-router-link="" href={href} {...props} />
    );
    renderShell({ linkComponent: Link });
    const main = screen.getByRole("navigation", { name: "Main" });
    for (const link of within(main).getAllByRole("link")) {
      expect(link).toHaveAttribute("data-router-link");
    }
  });
});

describe("notification bell", () => {
  it("is named by the app label and shows the count", async () => {
    const onOpen = vi.fn();
    renderShell({ notifications: { label: "Notifications, 3 unread", count: 3, onOpen } });
    const bell = screen.getByRole("button", { name: "Notifications, 3 unread" });
    expect(bell).toHaveTextContent("3");
    await userEvent.click(bell);
    expect(onOpen).toHaveBeenCalledOnce();
  });

  it("caps the badge at 99+ and hides it at zero", () => {
    const { rerender } = renderShell({ notifications: { label: "Notifications", count: 120 } });
    expect(screen.getByRole("button", { name: "Notifications" })).toHaveTextContent("99+");
    rerender(
      <AppShell {...sampleShell} notifications={{ label: "Notifications", count: 0 }}>
        <p>x</p>
      </AppShell>,
    );
    expect(screen.getByRole("button", { name: "Notifications" })).toHaveTextContent("");
  });
});

describe("mobile navigation drawer", () => {
  it("opens and closes with the menu button; Escape returns focus", async () => {
    const user = userEvent.setup();
    renderShell();
    const toggle = screen.getByRole("button", { name: "Open navigation" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    await user.click(toggle);
    const dialog = screen.getByRole("dialog", { name: "Navigation" });
    // The top-bar toggle (aria-expanded) and the drawer's own close button share the name.
    const toggles = screen
      .getAllByRole("button", { name: "Close navigation" })
      .filter((button) => button.hasAttribute("aria-expanded"));
    expect(toggles).toHaveLength(1);
    expect(toggles[0]).toHaveAttribute("aria-expanded", "true");
    expect(within(dialog).getByRole("link", { name: "Home" })).toHaveFocus();
    expect(within(dialog).getByRole("link", { name: "Directory" })).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("button", { name: "Open navigation" })).toHaveFocus();
  });

  it("closes after a link is chosen", async () => {
    const user = userEvent.setup();
    renderShell({
      linkComponent: ({ href, onClick, ...p }) => (
        <a
          href={href}
          {...p}
          onClick={(e) => {
            e.preventDefault();
            onClick?.(e);
          }}
        />
      ),
    });
    await user.click(screen.getByRole("button", { name: "Open navigation" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("link", { name: "Contacts" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("user menu", () => {
  it("opens, moves with arrow keys, closes with Escape", async () => {
    const user = userEvent.setup();
    renderShell();
    const button = screen.getByRole("button", { name: "Account menu: Dana Lee" });
    expect(button).toHaveAttribute("aria-haspopup", "menu");

    await user.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    const menu = screen.getByRole("menu", { name: "Account menu: Dana Lee" });
    expect(within(menu).getByText("Dana Lee")).toBeInTheDocument();
    const items = within(menu).getAllByRole("menuitem");
    expect(items.map((i) => i.textContent)).toEqual(["Profile", "Preferences", "Log out"]);
    expect(items[0]).toHaveFocus();

    await user.keyboard("{ArrowDown}");
    expect(items[1]).toHaveFocus();
    await user.keyboard("{ArrowUp}{ArrowUp}");
    expect(items[2]).toHaveFocus(); // wraps
    await user.keyboard("{Home}");
    expect(items[0]).toHaveFocus();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).toBeNull();
    expect(button).toHaveFocus();
  });

  it("runs an action item and closes on outside click", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    renderShell({
      user: { ...sampleShell.user, items: [{ id: "logout", label: "Log out", onSelect }] },
    });

    await user.click(screen.getByRole("button", { name: "Account menu: Dana Lee" }));
    await user.click(screen.getByRole("menuitem", { name: "Log out" }));
    expect(onSelect).toHaveBeenCalledOnce();
    expect(screen.queryByRole("menu")).toBeNull();

    await user.click(screen.getByRole("button", { name: "Account menu: Dana Lee" }));
    await user.click(screen.getByRole("main"));
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("draws the brand mark and initials as decoration, outside the accessible names", () => {
    renderShell();
    const home = screen.getByRole("link", { name: "Numo9 — Home" });
    expect(home).toHaveTextContent(/^$/);
    expect(home.querySelector("[data-mark='N9']")).toHaveAttribute("aria-hidden", "true");
    const account = screen.getByRole("button", { name: "Account menu: Dana Lee" });
    expect(account).toHaveTextContent(/^$/);
    expect(account.querySelector("[data-initials]")).toHaveAttribute("aria-hidden", "true");
  });

  it("falls back to an icon when there are no initials", () => {
    renderShell({ user: { label: "Account menu", items: [] } });
    const button = screen.getByRole("button", { name: "Account menu" });
    expect(button.querySelector("svg")).not.toBeNull();
  });
});

describe("Breadcrumbs", () => {
  it("links every crumb but the last, which is the current page", () => {
    render(
      <Breadcrumbs
        label="Breadcrumbs"
        crumbs={[
          { label: "Maple Leaf Supply Ltd.", href: "/o/maple-leaf/home" },
          { label: "Accounting", href: "/o/maple-leaf/accounting/chart-of-accounts" },
          { label: "Chart of accounts" },
        ]}
      />,
    );
    expect(screen.getByRole("link", { name: "Maple Leaf Supply Ltd." })).toBeInTheDocument();
    expect(screen.getByText("Chart of accounts")).toHaveAttribute("aria-current", "page");
    expect(screen.queryByRole("link", { name: "Chart of accounts" })).toBeNull();
  });

  it("shows only the current page below 768 px (Z-02-T02)", () => {
    render(
      <Breadcrumbs
        label="Breadcrumbs"
        crumbs={[{ label: "A", href: "/a" }, { label: "B", href: "/b" }, { label: "C" }]}
      />,
    );
    const items = [...document.querySelectorAll("nav ol > li")];
    expect(items).toHaveLength(3);
    expect(items[0]).toHaveClass("hidden", "md:flex"); // leading crumbs: wide screens only
    expect(items[1]).toHaveClass("max-md:hidden");
    expect(items[2]).toHaveClass("flex");
    expect(items[2]).not.toHaveClass("max-md:hidden"); // the current page always shows
  });
});

describe("sidebar sections (Z-02-T02)", () => {
  const sections: ShellNavSection[] = [
    {
      id: "home",
      label: "Home",
      icon: "home",
      items: [{ id: "home", label: "Dashboard", href: "/o/maple-leaf/home" }],
    },
    {
      id: "sales",
      label: "Sales",
      icon: "sales",
      items: [
        { id: "sales-overview", label: "Sales overview", href: "/o/maple-leaf/sales" },
        {
          id: "sales-invoices",
          label: "Invoices",
          href: "/o/maple-leaf/sales/invoices",
          current: true,
        },
      ],
    },
    {
      id: "accounting",
      label: "Accounting",
      icon: "accounting",
      items: [
        {
          id: "coa",
          label: "Chart of accounts",
          href: "/o/maple-leaf/accounting/chart-of-accounts",
        },
        {
          id: "assurance",
          label: "Assurance",
          href: "/o/maple-leaf/accounting/assurance",
          badge: { count: 2, label: "2 findings need attention" },
        },
      ],
    },
  ];
  const labels = {
    ...sampleShell.labels,
    collapseSidebar: "Collapse sidebar",
    expandSidebar: "Expand sidebar",
    favourites: "Favourites",
    recent: "Recent",
  };

  it("opens the section of the current page and toggles the others", async () => {
    const user = userEvent.setup();
    renderShell({ navSections: sections, labels });
    const main = screen.getByRole("navigation", { name: "Main" });
    const sales = within(main).getByRole("button", { name: "Sales" });
    expect(sales).toHaveAttribute("aria-expanded", "true");
    expect(within(main).getByRole("link", { name: "Invoices" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    const accounting = within(main).getByRole("button", { name: /^Accounting/ });
    expect(accounting).toHaveAttribute("aria-expanded", "false");
    // A closed section shows the attention of its pages.
    expect(accounting.querySelector("[data-nav-badge]")).toHaveTextContent("2");
    await user.click(accounting);
    expect(accounting).toHaveAttribute("aria-expanded", "true");
    expect(within(main).getByRole("link", { name: /Assurance/ })).toBeVisible();
    // A one-page module is a plain link.
    expect(within(main).getByRole("link", { name: "Dashboard" })).toBeInTheDocument();
  });

  it("folds into the icon rail and unfolds into a picked section", async () => {
    const user = userEvent.setup();
    const onCollapsedChange = vi.fn();
    renderShell({ navSections: sections, labels, onCollapsedChange });
    await user.click(screen.getByRole("button", { name: "Collapse sidebar" }));
    expect(onCollapsedChange).toHaveBeenLastCalledWith(true);
    expect(document.querySelector('[data-shell="sidebar"]')).toHaveAttribute(
      "data-collapsed",
      "true",
    );
    const main = screen.getByRole("navigation", { name: "Main" });
    // Rail: section icons named by their label.
    await user.click(within(main).getByRole("button", { name: "Accounting" }));
    expect(onCollapsedChange).toHaveBeenLastCalledWith(false);
    expect(within(main).getByRole("button", { name: /^Accounting/ })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
  });

  it("lists favourites and recent pages, and toggles the page favourite", async () => {
    const user = userEvent.setup();
    const onToggle = vi.fn();
    renderShell({
      navSections: sections,
      labels,
      favourites: [
        {
          id: "fav-coa",
          label: "Chart of accounts",
          href: "/o/maple-leaf/accounting/chart-of-accounts",
        },
      ],
      recent: [{ id: "recent-invoices", label: "Invoices", href: "/o/maple-leaf/sales/invoices" }],
      pageFavourite: { active: false, label: "Add Invoices to favourites", onToggle },
    });
    const favourites = screen.getByRole("region", { name: "Favourites" });
    expect(within(favourites).getByRole("link", { name: "Chart of accounts" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Recent" })).toBeInTheDocument();
    const star = screen.getByRole("button", { name: "Add Invoices to favourites" });
    expect(star).toHaveAttribute("aria-pressed", "false");
    await user.click(star);
    expect(onToggle).toHaveBeenCalledOnce();
  });
});

describe("appearance (Z-02-T02)", () => {
  it("offers light, dark and system as radio items in the account menu", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    renderShell({
      user: {
        ...sampleShell.user,
        appearance: {
          label: "Appearance",
          value: "system",
          options: [
            { value: "light", label: "Light" },
            { value: "dark", label: "Dark" },
            { value: "system", label: "Match my device" },
          ],
          onChange,
        },
      },
    });
    await user.click(screen.getByRole("button", { name: "Account menu: Dana Lee" }));
    const group = screen.getByRole("group", { name: "Appearance" });
    expect(within(group).getByRole("menuitemradio", { name: "Match my device" })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    // Arrow keys reach the radios after the regular items.
    await user.keyboard("{End}");
    expect(within(group).getByRole("menuitemradio", { name: "Match my device" })).toHaveFocus();
    await user.click(within(group).getByRole("menuitemradio", { name: "Dark" }));
    expect(onChange).toHaveBeenCalledWith("dark");
  });
});
