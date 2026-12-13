import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { AppsCatalogue } from "./AppsCatalogue";
import { BANK_TILE, COMMERCE_TILE, ORG, RECEIPTS_TILE } from "./fixtures";

/**
 * W-02-T19 — Settings › Numo9 apps: tiles state included / add-on with its price / coming soon /
 * installed explicitly; the planned Commerce tile is "Coming soon", not installable; arrow keys
 * move between tiles; no marketplace (every tile "By Numo9").
 */
function serve(apps: unknown[]) {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: { apps } }))));
}

describe("AppsCatalogue (W-02-T19)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows each tile's state and the coming-soon tile without an install path", async () => {
    serve([
      BANK_TILE,
      RECEIPTS_TILE,
      COMMERCE_TILE,
      {
        ...BANK_TILE,
        key: "other",
        name: "Other",
        state: "unavailable",
        installable: false,
        reason: "companion_apps.not_in_package",
        reason_text:
          "Other isn't included in your current package. Change your package or contact your accountant.",
      },
    ]);
    const { container } = renderWithIntl(<AppsCatalogue org={ORG} />);
    const list = await screen.findByRole("list", { name: /Numo9 apps/ });
    const tiles = within(list).getAllByRole("listitem");
    expect(tiles).toHaveLength(4);
    expect(within(tiles[0]!).getByText("Included in your package")).toBeInTheDocument();
    expect(within(tiles[1]!).getByText("Add-on — CAD 0.00/month")).toBeInTheDocument();
    const commerce = tiles[2]!;
    expect(within(commerce).getByText("Coming soon")).toBeInTheDocument();
    expect(within(commerce).queryByRole("button", { name: /install/i })).toBeNull();
    expect(
      within(commerce).getByRole("link", {
        name: "Coming soon — Numo9 Commerce. Tell us what you need",
      }),
    ).toBeInTheDocument();
    expect(
      within(tiles[3]!).getByText(/isn't included in your current package/),
    ).toBeInTheDocument();
    expect(screen.getAllByText("By Numo9")).toHaveLength(4);
    await expectNoAxeViolations(container);
  });

  it("moves between tiles with the arrow keys and filters installed apps", async () => {
    serve([
      BANK_TILE,
      {
        ...RECEIPTS_TILE,
        state: "installed",
        installation: { id: "i1", status: "installed", billing: "addon", pending_consent: true },
      },
    ]);
    const user = userEvent.setup();
    renderWithIntl(<AppsCatalogue org={ORG} />);
    const bank = await screen.findByRole("link", { name: "Open Numo9 Bank" });
    expect(bank).toHaveAttribute("href", `/o/${ORG}/settings/apps/bank`);
    bank.focus();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("link", { name: "Open Numo9 Receipts" })).toHaveFocus();
    await user.keyboard("{ArrowRight}");
    expect(bank).toHaveFocus();
    expect(screen.getByText("Needs your approval")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Installed" }));
    await waitFor(() => expect(screen.queryByRole("link", { name: "Open Numo9 Bank" })).toBeNull());
    expect(screen.getByRole("link", { name: "Open Numo9 Receipts" })).toBeInTheDocument();
  });

  it("explains an empty catalogue", async () => {
    serve([]);
    renderWithIntl(<AppsCatalogue org={ORG} />);
    expect(await screen.findByText("No Numo9 apps yet")).toBeInTheDocument();
  });
});
