import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";

import frCA from "../../../messages/fr-CA.json";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { GST_ID, obligationDetail, obligationList } from "./fixtures";
import { TaxPaymentsPage } from "./TaxPaymentsPage";

/**
 * G-09-T34 — i18n (CRA / RQ terms in French: TPS/TVH, versement, acompte provisionnel, ARC) and
 * the a11y pass: keyboard through the tabs, the whole page with the review drawer open (focus
 * inside the dialog, axe 0 violations in English and French).
 */
afterEach(() => vi.unstubAllGlobals());

function serve() {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) =>
        url.includes(`/obligations/${GST_ID}`)
          ? { body: obligationDetail() }
          : { body: obligationList() },
      ),
    ),
  );
}

it("keyboard: arrows move between the tabs; the review drawer takes focus; axe on the whole page", async () => {
  serve();
  const { baseElement } = renderWithIntl(<TaxPaymentsPage org="org-1" />);
  const owing = await screen.findByRole("tab", { name: /Owing/ });
  owing.focus();
  await userEvent.keyboard("{ArrowRight}");
  expect(screen.getByRole("tab", { name: /Scheduled/ })).toHaveFocus();
  await userEvent.keyboard("{ArrowLeft}");
  await userEvent.click(screen.getAllByRole("button", { name: "Pay $1,234.56" })[0] as HTMLElement);
  const dialog = await screen.findByRole("dialog");
  await within(dialog).findByRole("heading", { name: "Before you pay" });
  expect(dialog.contains(document.activeElement)).toBe(true);
  expect(within(dialog).getByRole("link", { name: /opens in a new tab/ })).toBeInTheDocument();
  await expectNoAxeViolations(baseElement);
});

it("French: CRA / RQ terms and amounts in fr-CA; axe", async () => {
  serve();
  const { container } = render(<TaxPaymentsPage org="org-1" />, {
    wrapper: ({ children }) => (
      <IntlWrapper locale="fr-CA" messages={frCA as Record<string, unknown>}>
        {children}
      </IntlWrapper>
    ),
  });
  await screen.findByRole("heading", { name: "Paiements fiscaux", level: 1 });
  expect(screen.getByRole("tab", { name: /À payer/ })).toBeInTheDocument();
  expect(screen.getAllByText(/TPS\/TVH · Agence du revenu du Canada/).length).toBeGreaterThan(0);
  expect(screen.getAllByText(/Versement des retenues à la source/).length).toBeGreaterThan(0);
  expect(
    screen.getByRole("option", { name: "Acompte provisionnel d’impôt des sociétés" }),
  ).toBeInTheDocument();
  expect(screen.getByText(/Total à payer : 2\s776,46\s\$/)).toBeInTheDocument();
  await expectNoAxeViolations(container);
});
