import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";

import messages from "../../../messages/fr-CA.json";
import { SAMPLE } from "../pricing/testCatalogue";
import { AccountantFunnel } from "./accountantSteps";
import { TrialFunnel } from "./trialSteps";

/**
 * X-03-T10 — the French sign-up funnels (accountant, organisation trial) run in French and send
 * `locale: "fr-ca"` to account creation; on success the French choice is remembered (cookie) so
 * the verify / sign-in pages and the first app screen open in French.
 */
const authRequest = vi.fn();
vi.mock("@/auth/client", async (original) => ({
  ...(await original<typeof import("@/auth/client")>()),
  authRequest: (...args: unknown[]) => authRequest(...args),
}));

const pending = {
  status: 401,
  body: { data: { flows: [{ id: "verify_email", is_pending: true }] } },
};
const wrap = (ui: React.ReactNode) =>
  render(
    <NextIntlClientProvider locale="fr-CA" messages={messages}>
      {ui}
    </NextIntlClientProvider>,
  );

async function account(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Votre nom"), "Élise Tremblay");
  await user.type(screen.getByLabelText("Courriel"), "elise@cabinet.ca");
  await user.type(screen.getByLabelText("Mot de passe"), "correct horse battery 42");
  await user.click(screen.getByRole("button", { name: "Continuer" }));
}

describe("French sign-up funnels (X-03-T10)", () => {
  beforeEach(() => {
    authRequest.mockReset();
    document.cookie = "numo9_locale=; path=/; max-age=0";
  });

  it("accountant funnel in French sends locale fr-ca and remembers French", async () => {
    authRequest.mockResolvedValue(pending);
    const user = userEvent.setup();
    wrap(<AccountantFunnel locale="fr-CA" />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Créez votre compte gratuit",
    );
    await account(user);
    await user.type(screen.getByLabelText("Nom du cabinet"), "Cabinet Tremblay CPA");
    await user.selectOptions(screen.getByLabelText("Province ou territoire"), "QC");
    await user.click(screen.getByRole("button", { name: "Créer mon cabinet" }));
    expect(authRequest).toHaveBeenCalledTimes(1);
    expect(authRequest.mock.calls[0]![1].body).toMatchObject({
      path: "accountant",
      practice_name: "Cabinet Tremblay CPA",
      province: "QC",
      locale: "fr-ca",
    });
    expect(screen.getByTestId("funnel-sent")).toHaveTextContent("elise@cabinet.ca");
    expect(document.cookie).toContain("numo9_locale=fr-CA");
  });

  it("organisation trial funnel in French sends locale fr-ca", async () => {
    authRequest.mockResolvedValue(pending);
    const user = userEvent.setup();
    wrap(
      <TrialFunnel
        packages={SAMPLE.packages}
        locale="fr-CA"
        initialPackage=""
        initialInterval="month"
        subscribe={false}
      />,
    );
    await account(user);
    await user.type(screen.getByLabelText("Nom de l'entreprise"), "Boulangerie Laval inc.");
    await user.selectOptions(screen.getByLabelText("Province ou territoire"), "QC");
    await user.click(screen.getByRole("button", { name: "Continuer" }));
    await user.click(screen.getByRole("button", { name: "Commencer mon essai" }));
    expect(authRequest.mock.calls[0]![1].body).toMatchObject({
      path: "organisation",
      organisation_name: "Boulangerie Laval inc.",
      locale: "fr-ca",
    });
    expect(document.cookie).toContain("numo9_locale=fr-CA");
  });

  it("a failed sign-up remembers nothing", async () => {
    authRequest.mockResolvedValue({ status: 500, body: {} });
    const user = userEvent.setup();
    wrap(<AccountantFunnel locale="fr-CA" />);
    await account(user);
    await user.type(screen.getByLabelText("Nom du cabinet"), "Cabinet Tremblay CPA");
    await user.selectOptions(screen.getByLabelText("Province ou territoire"), "QC");
    await user.click(screen.getByRole("button", { name: "Créer mon cabinet" }));
    expect(document.cookie).not.toContain("numo9_locale=fr-CA");
  });
});
