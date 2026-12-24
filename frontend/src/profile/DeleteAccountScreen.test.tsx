/** Profile › Delete my account (Y-04-T08): the web page of the Play listing's deletion URL. */
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { ACCOUNT_DELETION_URL, DeleteAccountScreen } from "./DeleteAccountScreen";

const apiRequest = vi.fn();
vi.mock("@/auth/client", () => ({ apiRequest: (...args: unknown[]) => apiRequest(...args) }));

const SENT = {
  id: "r-1",
  number: 1202,
  status: "received",
  reported_at: "2026-12-16T15:00:00Z",
  email: "e@example.ca",
};

beforeEach(() => apiRequest.mockReset());

describe("DeleteAccountScreen", () => {
  it("explains, sends the request with the reason, shows the number and the email", async () => {
    apiRequest
      .mockResolvedValueOnce({ status: 404, body: { code: "support.account_deletion.none" } })
      .mockResolvedValueOnce({ status: 201, body: SENT });
    const user = userEvent.setup();
    renderWithIntl(<DeleteAccountScreen />);
    await screen.findByRole("heading", { name: "Delete your Numo9 account" });
    expect(screen.getByText(/within 30 days/)).toBeInTheDocument();
    expect(screen.getByText(/stay with that organisation/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Why are you leaving? (optional)"), "Sold it");
    await user.click(screen.getByRole("button", { name: "Request account deletion" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Request #1202 received on 2026-12-16. We sent a confirmation to e@example.ca",
    );
    expect(apiRequest).toHaveBeenLastCalledWith(ACCOUNT_DELETION_URL, {
      method: "POST",
      body: { reason: "Sold it", context: { route: "/account/delete" } },
    });
  });

  it("an open request is shown instead of the form", async () => {
    apiRequest.mockResolvedValueOnce({ status: 200, body: SENT });
    renderWithIntl(<DeleteAccountScreen />);
    // (the loading region is a status too: wait for the request's own line)
    expect(await screen.findByText(/Request #1202/)).toHaveAttribute("role", "status");
    expect(screen.queryByRole("button", { name: "Request account deletion" })).toBeNull();
  });

  it("a failure says so and keeps the form", async () => {
    apiRequest
      .mockResolvedValueOnce({ status: 404, body: {} })
      .mockResolvedValueOnce({ status: 0, body: null });
    const user = userEvent.setup();
    renderWithIntl(<DeleteAccountScreen />);
    await user.click(await screen.findByRole("button", { name: "Request account deletion" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("couldn't be sent");
  });
});
