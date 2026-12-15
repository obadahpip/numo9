import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { AppDetailPage } from "./AppDetailPage";
import { bankDetail, IDLE_ACTIVITY, ORG } from "./fixtures";

/**
 * W-02-T21 — uninstall in two clicks: the dialog lists what stops and what stays (the
 * statement lines already imported), confirming uninstalls, a toast says so and the app is
 * installable again. `U` opens the dialog.
 */
describe("Uninstall dialog (W-02-T21)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("uninstalls in two clicks and says what stays", async () => {
    let installed = true;
    const posts: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url, init) => {
          if (url.endsWith("/activity")) return { body: IDLE_ACTIVITY };
          if (init?.method === "POST") {
            posts.push(url);
            installed = false;
          }
          return { body: bankDetail(installed) };
        }),
      ),
    );
    const user = userEvent.setup();
    renderWithIntl(<AppDetailPage org={ORG} appKey="bank" />);
    await user.click(await screen.findByRole("button", { name: "Uninstall" })); // 1
    const dialog = await screen.findByRole("dialog", { name: "Uninstall Numo9 Bank?" });
    expect(within(dialog).getByRole("heading", { name: "What stops" })).toBeInTheDocument();
    expect(within(dialog).getByText(/imported statement lines/)).toBeInTheDocument();
    await expectNoAxeViolations(dialog);
    await user.click(within(dialog).getByRole("button", { name: "Uninstall now" })); // 2
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts).toEqual([`/api/v1/o/${ORG}/apps/bank/uninstall`]);
    expect(await screen.findByText("Numo9 Bank uninstalled")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Install" })).toBeInTheDocument();
  });

  it("opens with the U shortcut", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url) => ({
          body: url.endsWith("/activity") ? IDLE_ACTIVITY : bankDetail(true),
        })),
      ),
    );
    const user = userEvent.setup();
    renderWithIntl(<AppDetailPage org={ORG} appKey="bank" />);
    await screen.findByRole("button", { name: "Uninstall" });
    await user.keyboard("u");
    expect(
      await screen.findByRole("dialog", { name: "Uninstall Numo9 Bank?" }),
    ).toBeInTheDocument();
  });
});
