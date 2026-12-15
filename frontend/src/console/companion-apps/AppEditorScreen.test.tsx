import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { AppEditorScreen } from "./AppEditorScreen";
import { MANIFEST, registryDetail } from "./fixtures";
import { RegistryScreen } from "./RegistryScreen";

/**
 * W-02-T23 — Console › Companion apps: the Platform Owner approves a draft version from the UI,
 * the manifest editor shows the server's lint problems inline (a third-party publisher refused),
 * the kill switch sends its reason.
 */
describe("Console companion apps (W-02-T23)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("approves a draft version and switches the app off with a reason", async () => {
    let approved = false;
    const posts: { url: string; body: unknown }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url, init) => {
          if (url.endsWith("/installations")) return { body: { installations: [], active: 0 } };
          if (url.endsWith("/lint")) return { body: { problems: [] } };
          if (init?.method === "POST") {
            posts.push({ url, body: JSON.parse(String(init.body)) });
            if (url.endsWith("/approve")) approved = true;
            return { body: { ...registryDetail(!approved), disabled: url.endsWith("/kill") } };
          }
          return { body: registryDetail(!approved) };
        }),
      ),
    );
    const user = userEvent.setup();
    const { container } = renderWithIntl(<AppEditorScreen appKey="bank" />);
    const draft = await screen.findByText("1.1.0", { selector: "span" });
    const row = draft.closest("li") as HTMLElement;
    await user.click(within(row).getByRole("button", { name: "Approve version" }));
    await waitFor(() =>
      expect(
        screen.getByText(/Approved by Priya Shah/, { selector: "li[data-version='1.1.0'] span" }),
      ).toBeInTheDocument(),
    );
    expect(posts[0]?.url).toBe("/api/v1/platform/companion-apps/bank/versions/1.1.0/approve");
    await user.type(screen.getByLabelText("Reason (shown in the audit log)"), "Incident 42");
    await user.click(screen.getByRole("switch", { name: /Kill switch/ }));
    await waitFor(() => expect(posts).toHaveLength(2));
    expect(posts[1]).toEqual({
      url: "/api/v1/platform/companion-apps/bank/kill",
      body: { on: false, reason: "Incident 42" },
    });
    await expectNoAxeViolations(container);
  });

  it("lints the manifest as you type and lists problems by field", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url, init) => {
          if (url.endsWith("/lint")) {
            const sent = JSON.parse(String(init?.body)) as { manifest: { publisher?: string } };
            return {
              body: {
                problems:
                  sent.manifest.publisher === "numo9"
                    ? []
                    : [
                        {
                          field: "publisher",
                          code: "companion_apps.manifest.third_party",
                          message: "Only Numo9-owned apps can be registered.",
                        },
                      ],
              },
            };
          }
          return { body: { apps: [] } };
        }),
      ),
    );
    renderWithIntl(<RegistryScreen />);
    const field = await screen.findByLabelText("Manifest (JSON)");
    expect(
      await screen.findByText("The manifest passes every check.", {}, { timeout: 2000 }),
    ).toBeInTheDocument();
    fireEvent.change(field, {
      target: { value: JSON.stringify({ ...MANIFEST, publisher: "acme" }) },
    });
    expect(await screen.findByText("1 problem to fix", {}, { timeout: 2000 })).toBeInTheDocument();
    expect(screen.getByText("Only Numo9-owned apps can be registered.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Register manifest" })).toBeDisabled();
    fireEvent.change(field, { target: { value: "{ not json" } });
    expect(await screen.findByText("This isn't valid JSON yet.")).toBeInTheDocument();
  });
});
