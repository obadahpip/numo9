import { SAMPLE } from "../pricing/testCatalogue";
import { webPath } from "../locale";
import { breadcrumbList, faqPage, organization, softwareApplication } from "./jsonld";

/**
 * X-03-T05 — French structured data: the JSON-LD of the French home and pricing pages, checked
 * against the properties Google's rich-result documentation requires (the Rich Results Test is an
 * online tool, run on the live French pages — runbook).
 */
const ORIGIN = "https://www.numo9.ca";
type Json = Record<string, unknown>;
const json = (value: unknown) => JSON.parse(JSON.stringify(value)) as Json;

const frenchApp = () =>
  json(
    softwareApplication({
      catalogue: SAMPLE,
      path: webPath("fr", "/pricing"),
      description: "Vos livres, vos taxes et votre paie canadiens, au même endroit.",
      language: "fr-CA",
      origin: ORIGIN,
    }),
  );

describe("French JSON-LD (X-03-T05)", () => {
  it("Organization on the French home: French home URL, both languages, same @id", () => {
    const fr = json(organization({ origin: ORIGIN, language: "fr-CA" }));
    const en = json(organization({ origin: ORIGIN }));
    expect(fr["@type"]).toBe("Organization");
    expect(fr.url).toBe("https://www.numo9.ca/fr");
    expect(en.url).toBe("https://www.numo9.ca/en");
    expect(fr["@id"]).toBe(en["@id"]);
    expect(fr.knowsLanguage).toEqual(["en-CA", "fr-CA"]);
    for (const key of ["name", "url", "logo"]) expect(fr[key], key).toBeTruthy();
  });

  it("SoftwareApplication in fr-CA with one Offer per package and interval, priced in CAD", () => {
    const app = frenchApp();
    expect(app.inLanguage).toBe("fr-CA");
    expect(app.url).toBe("https://www.numo9.ca/fr/tarifs");
    for (const key of ["name", "applicationCategory", "operatingSystem", "offers"]) {
      expect(app[key], key).toBeTruthy();
    }
    const offers = app.offers as Json[];
    expect(offers.length).toBeGreaterThan(0);
    for (const offer of offers) {
      expect(offer["@type"]).toBe("Offer");
      expect(offer.priceCurrency).toBe("CAD");
      expect(offer.price).toMatch(/^\d+\.\d\d$/); // schema.org decimal, never "49,00"
      expect(offer.url).toBe("https://www.numo9.ca/fr/tarifs");
      expect(offer.name).toMatch(/\((mensuel|annuel)\)$/);
      const spec = offer.priceSpecification as Json;
      expect(spec.priceCurrency).toBe("CAD");
      expect(spec.valueAddedTaxIncluded).toBe(false);
    }
    // prices identical to English: only the wording differs
    const en = json(
      softwareApplication({
        catalogue: SAMPLE,
        path: "/en/pricing",
        description: "x",
        language: "en-CA",
        origin: ORIGIN,
      }),
    );
    expect(offers.map((o) => [o.sku, o.price])).toEqual(
      (en.offers as Json[]).map((o) => [o.sku, o.price]),
    );
  });

  it("FAQPage and BreadcrumbList on the French pricing page", () => {
    const faq = json(
      faqPage([{ question: "Les comptables paient-ils ?", answer: "<p>Non.</p>" }], "fr-CA"),
    );
    expect(faq.inLanguage).toBe("fr-CA");
    expect((faq.mainEntity as Json[])[0]).toMatchObject({ name: "Les comptables paient-ils ?" });
    const crumbs = json(
      breadcrumbList(
        [
          { name: "Numo9", path: webPath("fr", "/") },
          { name: "Forfaits et tarifs", path: webPath("fr", "/pricing") },
        ],
        ORIGIN,
      ),
    );
    expect((crumbs.itemListElement as Json[]).map((i) => i.item)).toEqual([
      "https://www.numo9.ca/fr",
      "https://www.numo9.ca/fr/tarifs",
    ]);
  });
});
