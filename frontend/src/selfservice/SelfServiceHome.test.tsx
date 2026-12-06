import { screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import frCA from "../../messages/fr-CA.json";
import { me, meFr, ORG } from "./fixtures";
import { SelfServiceHome } from "./SelfServiceHome";

/**
 * M-06-T06 — the self-service home: the five cards (Latest pay with take-home first, Vacation
 * balance with pending, Documents, Submit claim, Timesheet) from ONE request (the < 1.5 s load
 * budget: one round trip); hidden cards for sections the package lacks; the not-linked state;
 * the employment-ended notice; axe clean; French.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(body: unknown, status = 200): string[] {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        return { status, body };
      }),
    ),
  );
  return urls;
}

describe("SelfServiceHome", () => {
  it("shows the five cards from one request", async () => {
    const urls = serve(me());
    const { container } = renderWithIntl(<SelfServiceHome org={ORG} />);
    expect(await screen.findByRole("heading", { name: "Hi Maya" })).toBeInTheDocument();
    const pay = container.querySelector("[data-card='latest-pay']") as HTMLElement;
    expect(within(pay).getByText("$1,698.42")).toBeInTheDocument();
    expect(pay).toHaveTextContent("Paid 27 Nov 2026 · net pay · gross $2,307.69");
    const vacation = screen.getByRole("link", { name: /Vacation balance/ });
    expect(vacation).toHaveAttribute("href", `/o/${ORG}/me/leave`);
    expect(vacation).toHaveTextContent("7.5 days");
    expect(vacation).toHaveTextContent("1 day pending approval");
    const documents = container.querySelector("[data-card='documents']") as HTMLElement;
    expect(documents).toHaveTextContent("2 tax slips");
    expect(documents).toHaveTextContent("Latest: 2025");
    expect(documents).toHaveTextContent("1 policy to read and acknowledge");
    const claim = screen.getByRole("link", { name: /Submit claim/ });
    expect(claim).toHaveAttribute("href", `/o/${ORG}/me/claims/new`);
    expect(claim).toHaveTextContent("Snap a receipt");
    expect(claim).toHaveTextContent("1 submitted · 1 draft");
    const time = screen.getByRole("link", { name: /Timesheet/ });
    expect(time).toHaveTextContent("31:30 this week");
    expect(time).toHaveTextContent("4 entries to submit");
    expect(urls.filter((u) => !u.endsWith("/csrf"))).toEqual([`/api/v1/o/${ORG}/me`]);
    const nav = screen.getByRole("navigation", { name: "Self-service" });
    expect(within(nav).getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
    await expectNoAxeViolations(container);
  });

  it("hides the cards of sections the package doesn't include", async () => {
    serve(
      me({
        sections: {
          pay: true,
          leave: true,
          claims: false,
          timesheets: false,
          documents: true,
          profile: true,
        },
      }),
    );
    const { container } = renderWithIntl(<SelfServiceHome org={ORG} />);
    await screen.findByRole("heading", { name: "Hi Maya" });
    expect(container.querySelector("[data-card='claim']")).toBeNull();
    expect(container.querySelector("[data-card='timesheet']")).toBeNull();
    const nav = screen.getByRole("navigation", { name: "Self-service" });
    expect(within(nav).queryByRole("link", { name: "Claims" })).toBeNull();
    expect(screen.queryByText(/isn't in this organisation's package/)).toBeNull();
  });

  it("explains the first payday and a missing vacation policy", async () => {
    serve(me({ cards: { latest_pay: null, vacation: null, documents: { slips: 0 } } }));
    renderWithIntl(<SelfServiceHome org={ORG} />);
    expect(
      await screen.findByText("Your first pay stub appears here after your first payday."),
    ).toBeInTheDocument();
    expect(screen.getByText("No vacation policy applies to you yet.")).toBeInTheDocument();
    expect(screen.getByText("No tax slips yet")).toBeInTheDocument();
  });

  it("tells an unlinked person to ask HR", async () => {
    serve({ code: "self_service.not_linked", detail: "…" }, 404);
    renderWithIntl(<SelfServiceHome org={ORG} />);
    expect(
      await screen.findByText("Self-service isn't set up for you here yet"),
    ).toBeInTheDocument();
    expect(screen.getByText(/Ask HR to invite you to self-service/)).toBeInTheDocument();
  });

  it("shows a terminated employee until when stubs and slips stay", async () => {
    serve(
      me({
        access: "read_only",
        access_until: "2027-03-31",
        worker: { ...me().worker, status: "terminated", termination_date: "2026-12-31" },
        sections: {
          pay: true,
          leave: false,
          claims: false,
          timesheets: false,
          documents: true,
          profile: false,
        },
      }),
    );
    renderWithIntl(<SelfServiceHome org={ORG} />);
    expect(
      await screen.findByText(
        "Your employment ended on 31 Dec 2026. Your pay stubs and tax slips stay available until 31 Mar 2027.",
      ),
    ).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("link", { name: /Vacation/ })).toBeNull());
  });

  it("reads in French", async () => {
    serve(meFr());
    renderWithIntl(
      <IntlWrapper locale="fr-CA" messages={frCA}>
        <SelfServiceHome org={ORG} />
      </IntlWrapper>,
    );
    expect(await screen.findByRole("heading", { name: "Bonjour Maya" })).toBeInTheDocument();
    expect(screen.getByText("Solde de vacances")).toBeInTheDocument();
    expect(screen.getByText(/1 698,42/)).toBeInTheDocument();
  });
});
