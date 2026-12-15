import { screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { ActivityPanel } from "./ActivityPanel";
import { INSTALLATION, ORG } from "./fixtures";

/** W-02-T22 — installation activity: calls, webhook deliveries, a red health with the fix. */
const FAILING = {
  installation: INSTALLATION,
  health: {
    state: "failing",
    last_call_at: "2026-12-14T16:00:00Z",
    last_success_at: "2026-12-14T15:00:00Z",
    failure_count: 4,
    failing_since: "2026-12-14T15:30:00Z",
    message:
      "The app's last attempts failed. Review the errors below; if it continues, contact Numo9 support.",
  },
  calls: [
    {
      at: "2026-12-14T16:00:00Z",
      method: "GET",
      path: "/api/public/v1/tax-codes",
      status_code: 403,
      latency_ms: 12,
    },
  ],
  deliveries: [
    {
      at: "2026-12-14T16:01:00Z",
      event_type: "invoice.posted",
      attempt: 3,
      status: "failed",
      status_code: 500,
      error: "",
    },
  ],
};

describe("ActivityPanel (W-02-T22)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows a failing webhook as red health with the fix", async () => {
    vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: FAILING }))));
    const { container } = renderWithIntl(
      <ActivityPanel org={ORG} installation={INSTALLATION.id} />,
    );
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("Failing")).toBeInTheDocument();
    expect(alert).toHaveTextContent("contact Numo9 support");
    expect(container.querySelector("[data-calls]")).toHaveTextContent("/api/public/v1/tax-codes");
    expect(container.querySelector("[data-deliveries]")).toHaveTextContent("Failed500");
    await expectNoAxeViolations(container);
  });

  it("explains an app that hasn't called yet", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson(() => ({
          body: {
            ...FAILING,
            health: { ...FAILING.health, state: "idle", message: "" },
            calls: [],
            deliveries: [],
          },
        })),
      ),
    );
    renderWithIntl(<ActivityPanel org={ORG} installation={INSTALLATION.id} />);
    expect(await screen.findByText("No activity yet")).toBeInTheDocument();
    expect(screen.getByText("The app hasn't called Numo9 yet.")).toBeInTheDocument();
  });
});
