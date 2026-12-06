import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import type { HealthCard } from "./api";
import { cards, ORG } from "./fixtures";
import { OnlinePaymentsCard, OnlinePaymentsCardView } from "./OnlinePaymentsCard";

/**
 * P-01-T15 — the online-payments status card in its five states (wireframe 603): not connected
 * (set up), onboarding (first requirement, finish setup), active (30-day volume, pending payout,
 * failed, last webhook), restricted (what is paused, fix in settings), unreachable (since when,
 * the figures kept, retry, incident). Loading, gated (402 → explicit gate), hidden (403), axe.
 */
afterEach(() => vi.unstubAllGlobals());

const STATES: [keyof typeof cards, string, string][] = [
  ["not_connected", "Not connected", "Set up online payments"],
  ["onboarding", "Onboarding", "Finish setup"],
  ["active", "Active", "View settings"],
  ["restricted", "Restricted", "Fix in settings"],
  ["unreachable", "Unreachable", "Retry now"],
];

it.each(STATES)("renders the %s state", async (key, chip, action) => {
  const { container } = renderWithIntl(
    <OnlinePaymentsCardView org={ORG} card={cards[key] as HealthCard} onRetry={() => undefined} />,
  );
  const card = container.querySelector("[data-card='online-payments']") as HTMLElement;
  expect(card).toHaveAttribute("data-card-state", key);
  expect(screen.getByText(chip)).toBeInTheDocument();
  expect(screen.getByText(action)).toBeInTheDocument();
  if (key === "active" || key === "unreachable") {
    expect(card).toHaveTextContent("$12,480.00");
    expect(card).toHaveTextContent("37 payments");
    expect(card).toHaveTextContent("$1,017.00");
  }
  if (key === "onboarding") expect(card).toHaveTextContent("date of birth");
  if (key === "restricted") expect(card).toHaveTextContent("Stripe has paused payouts");
  if (key === "unreachable") {
    expect(card).toHaveTextContent("Stripe unreachable since 09:58, retrying.");
    expect(card).toHaveTextContent("Incident INC-7Q2F");
  }
  await expectNoAxeViolations(container);
});

it("loads from /payments/health; unreachable retry refreshes then reloads", async () => {
  const urls: string[] = [];
  let body: HealthCard = cards.unreachable;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        if (url.endsWith("/gateway/refresh")) body = cards.active;
        return { body };
      }),
    ),
  );
  renderWithIntl(<OnlinePaymentsCard org={ORG} />);
  await userEvent.click(await screen.findByRole("button", { name: "Retry now" }));
  expect(await screen.findByText("Active")).toBeInTheDocument();
  expect(urls.filter((u) => u.endsWith("/payments/health"))).toHaveLength(2);
  expect(urls.some((u) => u.endsWith("/payments/gateway/refresh"))).toBe(true);
});

it("shows an explicit gate on 402 and nothing on 403", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ status: 402, body: {} }))));
  const gated = renderWithIntl(<OnlinePaymentsCard org={ORG} />);
  expect(await screen.findByText("Included in the Accounting product.")).toBeInTheDocument();
  gated.unmount();
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ status: 403, body: {} }))));
  const { container } = renderWithIntl(<OnlinePaymentsCard org={ORG} />);
  await waitFor(() => expect(container.querySelector("[data-card='online-payments']")).toBeNull());
});
