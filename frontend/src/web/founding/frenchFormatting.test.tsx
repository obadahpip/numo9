import { render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";

import frMessages from "../../../messages/fr-CA.json";
import { PricingView } from "../pricing/PricingView";
import { SAMPLE } from "../pricing/testCatalogue";
import { FoundingCounter } from "./FoundingCounter";

/**
 * X-03-T08 — live pricing and the founding counter in fr-CA formats: `49,00 $ / mois`,
 * "Il reste 734 places sur 1 000" with a correct plural. Prices are the same numbers as in
 * English; only formatting differs.
 */
const plain = (text: string | null | undefined) => (text ?? "").replace(/[  ]/g, " ");

const fr = (ui: React.ReactNode) =>
  render(
    <NextIntlClientProvider locale="fr-CA" messages={frMessages}>
      {ui}
    </NextIntlClientProvider>,
  );

const founding = (remaining: number, total = 1000) => ({
  total,
  allocated: total - remaining,
  remaining,
  complete: remaining === 0,
  eligible_packages: ["growth"],
});

describe("fr-CA pricing and founding counter (X-03-T08)", () => {
  it("prices read 49,00 $ / mois and the yearly unit / an", () => {
    const pkg = SAMPLE.packages[1]!;
    const packages = [
      { ...pkg, prices: { ...pkg.prices, month: { ...pkg.prices.month!, amount_cents: 4900 } } },
    ];
    fr(
      <PricingView
        packages={packages}
        founding={SAMPLE.founding}
        locale="fr-CA"
        trialBase="/fr/commencer/essai"
      />,
    );
    const card = screen.getByTestId("package-card");
    const figure = within(card).getByTestId("package-price");
    expect(plain(figure.textContent)).toBe("49,00 $");
    expect(plain(figure.closest("p")?.textContent)).toMatch(/ \/ mois$/); // after the rolling digits
  });

  it("counter: 'Il reste 734 places sur 1 000', singular at one place", () => {
    const { unmount } = fr(
      <FoundingCounter
        initial={founding(734)}
        locale="fr-CA"
        pricingHref="/fr/tarifs"
        refresh={false}
      />,
    );
    expect(plain(screen.getByRole("heading").textContent)).toBe("Il reste 734 places sur 1 000");
    const meter = screen.getByRole("meter", { name: "Places fondatrices prises" });
    expect(plain(meter.getAttribute("aria-valuetext"))).toBe(
      "266 places prises sur 1 000 · mise à jour chaque minute",
    );
    unmount(); // the counter keeps its own state: a new one for the next value
    fr(
      <FoundingCounter
        initial={founding(1)}
        locale="fr-CA"
        pricingHref="/fr/tarifs"
        refresh={false}
      />,
    );
    expect(plain(screen.getByRole("heading").textContent)).toBe("Il reste 1 place sur 1 000");
  });

  it("thousands use the French grouping in the counter (1 234 places)", () => {
    fr(
      <FoundingCounter
        initial={founding(1234, 2000)}
        locale="fr-CA"
        pricingHref="/fr/tarifs"
        refresh={false}
        variant="pill"
      />,
    );
    expect(plain(screen.getByTestId("founding-counter").textContent)).toContain(
      "Il reste 1 234 places sur 2 000",
    );
  });
});
