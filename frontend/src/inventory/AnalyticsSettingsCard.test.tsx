import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { AnalyticsSettingsCard } from "./AnalyticsSettingsCard";
import type { AnalyticsSettings } from "./movementCoverApi";

/** H-10-T09 — the analytics card of the inventory settings: ABC and movement thresholds, the
 * default window and stock-out option, the refusal beside its field, the audited save. */
const ORG = "acme";
const DEFAULTS: AnalyticsSettings = {
  id: null,
  abc_a: "80.00",
  abc_b: "15.00",
  abc_c: "5.00",
  dead_days: 180,
  slow_cover_days: 180,
  fast_cover_days: 30,
  window: 90,
  exclude_stockouts: false,
};

describe("AnalyticsSettingsCard (H-10-T09)", () => {
  it("saves the thresholds and shows a refusal beside its field", async () => {
    const puts: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url, init) => {
          if (init?.method !== "PUT") return { body: DEFAULTS };
          const sent = JSON.parse(String(init.body)) as Record<string, unknown>;
          puts.push(sent);
          if (Number(sent.fast_cover_days) >= Number(sent.slow_cover_days))
            return {
              status: 400,
              body: {
                code: "inventory.analytics.movement_thresholds",
                field: "fast_cover_days",
                detail: "Fast (200 days) must be below Slow (180 days).",
              },
            };
          return { body: { ...DEFAULTS, ...sent, id: "s-1", abc_c: "5.00" } };
        }),
      ),
    );
    const user = userEvent.setup();
    const { container } = renderWithIntl(<AnalyticsSettingsCard org={ORG} />);
    const card = await screen.findByRole("region", { name: "Analytics" });
    expect(within(card).getByTestId("abc-c")).toHaveTextContent("Class C %: 5 (the rest)");
    const fast = within(card).getByLabelText("Fast: cover at most (days, while selling)");
    await user.clear(fast);
    await user.type(fast, "200");
    await user.click(within(card).getByRole("button", { name: "Save" }));
    expect(await within(card).findByRole("alert")).toHaveTextContent(
      "Fast (200 days) must be below Slow (180 days).",
    );
    expect(fast).toHaveAttribute("aria-invalid", "true");
    await expectNoAxeViolations(container);

    await user.clear(fast);
    await user.type(fast, "20");
    const dead = within(card).getByLabelText("Dead: no sale for (days, while stock is on hand)");
    await user.clear(dead);
    await user.type(dead, "120");
    await user.click(within(card).getByRole("radio", { name: "30 days" }));
    await user.click(
      within(card).getByRole("checkbox", { name: "Exclude stock-out days by default" }),
    );
    await user.click(within(card).getByRole("button", { name: "Save" }));
    expect(await within(card).findByRole("status")).toHaveTextContent(
      "Saved. The change is in the audit log.",
    );
    expect(puts.at(-1)).toEqual({
      abc_a: "80.00",
      abc_b: "15.00",
      dead_days: 120,
      slow_cover_days: 180,
      fast_cover_days: 20,
      window: 30,
      exclude_stockouts: true,
    });
    // The settings row now exists: its audit history opens from the card.
    expect(within(card).getByRole("button", { name: "History" })).toBeInTheDocument();
  });
});
