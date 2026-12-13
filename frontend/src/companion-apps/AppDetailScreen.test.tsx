import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { AppDetailScreen } from "./AppDetailScreen";
import { bankDetail, INSTALLATION, ORG, SCOPES } from "./fixtures";

/**
 * W-02-T20 — app detail and install consent: the ScopeList names every scope with read / write,
 * the billing summary shows, Install (or `I`) opens the consent dialog, the confirm button needs
 * the consent box, Ctrl+Enter confirms, the request carries exactly the scopes shown, an explicit
 * error (402) is shown in the dialog; a pending upgrade asks for re-consent.
 */
function serve(
  handler: (url: string, method: string, body: unknown) => { status?: number; body: unknown },
) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        return handler(url, method, body);
      }),
    ),
  );
  return calls;
}

describe("AppDetailScreen (W-02-T20)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("installs with consent to exactly the listed scopes", async () => {
    const calls = serve((url, method) =>
      method === "POST" && url.endsWith("/apps/bank/install")
        ? { status: 201, body: bankDetail(true) }
        : { body: bankDetail(false) },
    );
    const user = userEvent.setup();
    const { container } = renderWithIntl(<AppDetailScreen org={ORG} appKey="bank" />);
    expect(
      await screen.findByRole("heading", { level: 1, name: "Numo9 Bank" }),
    ).toBeInTheDocument();
    const scopes = screen.getByRole("heading", { name: "What Numo9 Bank can do" });
    expect(scopes).toBeInTheDocument();
    const write = container.querySelector('[data-scope="bank_statements:write"]') as HTMLElement;
    expect(within(write).getByText("write")).toBeInTheDocument();
    expect(
      screen.getByText("Included in your package: no change to your bill."),
    ).toBeInTheDocument();
    await expectNoAxeViolations(container);

    await user.keyboard("i");
    const dialog = await screen.findByRole("dialog", { name: "Install Numo9 Bank?" });
    const confirm = within(dialog).getByRole("button", { name: "Install app" });
    expect(confirm).toBeDisabled();
    await user.click(within(dialog).getByRole("checkbox", { name: /I allow Numo9 Bank/ }));
    expect(confirm).toBeEnabled();
    await user.keyboard("{Control>}{Enter}{/Control}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const install = calls.find((c) => c.method === "POST");
    expect(install?.body).toEqual({ consent: SCOPES.map((s) => s.name) });
    expect(await screen.findByText(/Installed by Dana Lee on/)).toBeInTheDocument();
    expect(screen.getByText("Numo9 Bank installed")).toBeInTheDocument();
  });

  it("shows the explicit reason when the install is refused", async () => {
    serve((url, method) =>
      method === "POST"
        ? {
            status: 402,
            body: {
              code: "companion_apps.billing_blocked",
              detail:
                "Apps can't be installed while the subscription is read-only or waiting for a payment. Update the payment method in Settings › Subscription, then install Numo9 Bank.",
            },
          }
        : { body: bankDetail(false) },
    );
    const user = userEvent.setup();
    renderWithIntl(<AppDetailScreen org={ORG} appKey="bank" />);
    await user.click(await screen.findByRole("button", { name: "Install" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("checkbox"));
    await user.click(within(dialog).getByRole("button", { name: "Install app" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Settings › Subscription");
  });

  it("asks to re-consent when a new version adds a scope", async () => {
    const added = {
      name: "tax:read",
      label: "Tax — read",
      description: "Read tax codes",
      access: "read" as const,
    };
    const pending = bankDetail(true, {
      current: {
        ...INSTALLATION,
        pending_upgrade: {
          version: "1.1.0",
          scopes: [...SCOPES, added],
          added_scopes: [added],
          deadline: "2027-01-13T00:00:00Z",
        },
      },
    });
    const calls = serve((url, method) =>
      method === "POST" ? { body: bankDetail(true) } : { body: pending },
    );
    const user = userEvent.setup();
    renderWithIntl(<AppDetailScreen org={ORG} appKey="bank" />);
    expect(await screen.findByText("Numo9 Bank needs one new permission")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Review" }));
    const dialog = await screen.findByRole("dialog", { name: "New permissions for Numo9 Bank" });
    await user.click(within(dialog).getByRole("checkbox"));
    await user.click(within(dialog).getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls.find((c) => c.method === "POST")?.url).toContain("/apps/bank/accept-upgrade");
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      consent: ["accounting:read", "bank_statements:write", "tax:read"],
    });
  });

  it("says when an app is coming soon and offers no install", async () => {
    serve(() => ({
      body: {
        ...bankDetail(false),
        key: "commerce",
        name: "Numo9 Commerce",
        state: "coming_soon",
        installable: false,
        billing_summary: "",
      },
    }));
    renderWithIntl(<AppDetailScreen org={ORG} appKey="commerce" />);
    expect(await screen.findByText(/Numo9 Commerce is coming soon/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Install" })).toBeNull();
  });
});
