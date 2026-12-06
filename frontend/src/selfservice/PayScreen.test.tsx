import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import frCA from "../../messages/fr-CA.json";
import { earlierStub, latestStub, me, meFr, ORG, stubDetail } from "./fixtures";
import { PayStubsScreen } from "./PayScreen";
import { HomeCards } from "./SelfServiceHome";

/**
 * M-06-T07 — self-service pay stubs: the list of your posted stubs (take-home pay, period,
 * "Corrected" for a re-issued one), the viewer with take-home pay first, sections with the
 * statutory names, the totals = the register's line figures, year to date, the masked account and
 * Download PDF through the signed link; another employee's stub id → "isn't in your
 * self-service"; empty state; the home "Latest pay" card opens the stub; axe clean; French.
 */
afterEach(() => vi.unstubAllGlobals());

const OTHER = "00000000-0000-4000-8000-0000000009f9";

function serve(who = me(), results = [latestStub, earlierStub]) {
  const urls: string[] = [];
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        if (url.endsWith(`/api/v1/o/${ORG}/me`)) return { body: who };
        if (url.includes("/me/pay-stubs/") && url.includes("/pdf"))
          return {
            body: {
              url: "https://files.test/stub.pdf?sig=1",
              expires_at: "2026-12-06T10:05:00Z",
              name: "Pay-stub-2026-11-27-Maya-Chen.pdf",
              version: 1,
            },
          };
        if (url.endsWith(`/me/pay-stubs/${OTHER}`))
          return { status: 404, body: { code: "self_service.not_found", detail: "Not found" } };
        if (url.endsWith(`/me/pay-stubs/${latestStub.id}`)) return { body: stubDetail() };
        if (url.includes("/me/pay-stubs"))
          return { body: { years: results.length ? [2026] : [], results } };
        return { body: {} };
      }),
    ),
  );
  return { urls, assign };
}

it("lists your stubs and opens one: take-home first, register figures, YTD, PDF", async () => {
  const { urls, assign } = serve();
  const { container } = renderWithIntl(<PayStubsScreen org={ORG} />);
  expect(await screen.findByRole("heading", { name: "Your pay stubs" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Pay stubs" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("link", { name: "Tax slips" })).toHaveAttribute(
    "href",
    `/o/${ORG}/me/slips`,
  );
  const rows = within(container.querySelector("[data-stub-list]") as HTMLElement).getAllByRole(
    "button",
  );
  expect(rows).toHaveLength(2);
  expect(rows[1]).toHaveTextContent("Corrected");
  await userEvent.click(screen.getByRole("button", { name: /27 Nov 2026.*\$1,698\.42/ }));
  const view = await screen.findByRole("article");
  expect(within(view).getByRole("heading", { name: "Pay of 27 Nov 2026" })).toBeInTheDocument();
  expect(view.querySelector("[data-stub-net]")).toHaveTextContent("$1,698.42");
  expect(within(view).getByText(/Deposited to •••• 4521/)).toBeInTheDocument();
  // statutory names, not codes; hours × rate
  for (const name of ["CPP", "EI", "Income tax", "Union dues", "Salary"])
    expect(within(view).getAllByText(name).length).toBeGreaterThan(0);
  expect(within(view).getByText(/80 × \$28\.85/)).toBeInTheDocument();
  // totals = the register's line figures (gross, deductions, net)
  expect(view.querySelector("[data-total='Gross pay']")).toHaveTextContent("$2,307.69");
  expect(view.querySelector("[data-total='Total deductions']")).toHaveTextContent("$609.27");
  expect(view.querySelector("[data-total='Net pay']")).toHaveTextContent("$1,698.42");
  expect(
    within(view.querySelector("[data-ytd]") as HTMLElement).getByText("$40,762.08"),
  ).toBeInTheDocument();
  await userEvent.click(within(view).getByRole("button", { name: "Download PDF" }));
  await waitFor(() => expect(assign).toHaveBeenCalledWith("https://files.test/stub.pdf?sig=1"));
  expect(urls.some((u) => u.endsWith(`/pay-stubs/${latestStub.id}/pdf?download=1`))).toBe(true);
  await expectNoAxeViolations(container);
});

it("hides Download PDF until the stub is made and shows a re-issue notice", async () => {
  serve();
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        if (url.endsWith(`/api/v1/o/${ORG}/me`)) return { body: me() };
        if (url.endsWith(`/me/pay-stubs/${latestStub.id}`))
          return {
            body: stubDetail({
              pdf_available: false,
              stub: { ...earlierStub.stub!, reason: "Overtime of 6 November was missing" },
            }),
          };
        return { body: { years: [2026], results: [latestStub] } };
      }),
    ),
  );
  renderWithIntl(<PayStubsScreen org={ORG} initialStub={latestStub.id} />);
  const view = await screen.findByRole("article");
  expect(within(view).queryByRole("button", { name: "Download PDF" })).toBeNull();
  expect(within(view).getByRole("note")).toHaveTextContent(
    "Corrected stub (version 2). Reason: Overtime of 6 November was missing",
  );
});

it("another employee's stub id is not shown; no stubs yet explains when they come", async () => {
  serve(me(), []);
  renderWithIntl(<PayStubsScreen org={ORG} initialStub={OTHER} />);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "This document isn't in your self-service.",
  );
  expect(screen.getByText("No pay stubs yet")).toBeInTheDocument();
});

it("the home Latest pay card opens the stub", () => {
  renderWithIntl(<HomeCards org={ORG} me={me()} />);
  expect(document.querySelector("[data-card='latest-pay']")).toHaveAttribute(
    "href",
    `/o/${ORG}/me/pay?stub=${latestStub.id}`,
  );
});

it("in French", async () => {
  serve(meFr());
  renderWithIntl(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <PayStubsScreen org={ORG} initialStub={latestStub.id} />
    </IntlWrapper>,
  );
  const view = await screen.findByRole("article");
  expect(within(view).getByText("Salaire net à recevoir")).toBeInTheDocument();
  expect(within(view).getByRole("button", { name: "Télécharger le PDF" })).toBeInTheDocument();
});
