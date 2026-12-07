import { render } from "@testing-library/react";

import { SAMPLE } from "../pricing/testCatalogue";
import { JsonLd } from "./JsonLd";
import {
  article,
  breadcrumbList,
  faqPage,
  organization,
  plainText,
  priceText,
  serializeJsonLd,
  softwareApplication,
} from "./jsonld";

/**
 * Q-04-T07 — JSON-LD generators (schema-dts typed). Each generated object is checked against the
 * properties Google's rich-result documentation requires for its type (the "validator" here; the
 * Rich Results Test itself is an online tool, run on the live pages — runbook).
 */
const ORIGIN = "https://www.numo9.ca";
type Json = Record<string, unknown>;
const json = (value: unknown) => JSON.parse(JSON.stringify(value)) as Json;

function requireKeys(value: Json, keys: string[]): void {
  for (const key of keys) expect(value[key], key).toBeTruthy();
}

describe("JSON-LD (Q-04-T07)", () => {
  it("Organization: name, url, logo (absolute), @id for other nodes", () => {
    const org = json(organization({ origin: ORIGIN, email: "hello@numo9.ca" }));
    expect(org["@context"]).toBe("https://schema.org");
    expect(org["@type"]).toBe("Organization");
    requireKeys(org, ["name", "url", "logo", "@id"]);
    expect(org.logo).toBe("https://www.numo9.ca/icon.svg");
    expect((org.contactPoint as Json).email).toBe("hello@numo9.ca");
    expect(json(organization({ origin: ORIGIN })).contactPoint).toBeUndefined();
  });

  it("SoftwareApplication: one Offer per package and interval from the live prices", () => {
    const app = json(
      softwareApplication({
        catalogue: SAMPLE,
        path: "/en/pricing",
        description: "Canadian books",
        language: "en-CA",
        origin: ORIGIN,
      }),
    );
    requireKeys(app, ["name", "applicationCategory", "operatingSystem", "offers"]);
    const offers = app.offers as Json[];
    const expected = SAMPLE.packages.flatMap((p) =>
      (["month", "year"] as const)
        .filter((i) => p.prices[i])
        .map((i) => ({ sku: `${p.code}-${i}`, price: priceText(p.prices[i]!.amount_cents) })),
    );
    expect(offers.map((o) => ({ sku: o.sku, price: o.price }))).toEqual(expected);
    for (const offer of offers) {
      requireKeys(offer, ["price", "priceCurrency", "url"]);
      expect(offer.price).toMatch(/^\d+\.\d\d$/);
      expect(offer.priceCurrency).toBe("CAD");
      const spec = offer.priceSpecification as Json;
      expect(spec.valueAddedTaxIncluded).toBe(false); // prices before GST/HST
      expect(["MON", "ANN"]).toContain(spec.unitCode);
    }
    expect(app.aggregateRating).toBeUndefined(); // never invented
    expect(app.review).toBeUndefined();
  });

  it("FAQPage: Question.name + acceptedAnswer.text as plain text", () => {
    const faq = json(
      faqPage([{ question: "Is it <b>free</b>?", answer: "<p>Yes &amp; always.</p>" }]),
    );
    const [question] = faq.mainEntity as Json[];
    expect(question).toEqual({
      "@type": "Question",
      name: "Is it free ?",
      acceptedAnswer: { "@type": "Answer", text: "Yes & always." },
    });
    expect(plainText(" a <br/> b ")).toBe("a b");
  });

  it("BreadcrumbList: positions from 1, names and absolute items", () => {
    const crumbs = json(
      breadcrumbList(
        [
          { name: "Numo9", path: "/en" },
          { name: "Products", path: "/en/products" },
        ],
        ORIGIN,
      ),
    );
    expect(crumbs.itemListElement).toEqual([
      { "@type": "ListItem", position: 1, name: "Numo9", item: "https://www.numo9.ca/en" },
      {
        "@type": "ListItem",
        position: 2,
        name: "Products",
        item: "https://www.numo9.ca/en/products",
      },
    ]);
  });

  it("Article: headline ≤ 110, dates, author, image, language", () => {
    const post = json(
      article({
        title: "x".repeat(130),
        path: "/fr/resources/tps",
        language: "fr-CA",
        publishedAt: "2026-11-30T15:00:00Z",
        author: "Dana Lee",
        image: "/api/public/v1/cms/media/abc/",
        origin: ORIGIN,
      }),
    );
    expect(post["@type"]).toBe("BlogPosting");
    requireKeys(post, ["headline", "datePublished", "author", "image", "mainEntityOfPage"]);
    expect((post.headline as string).length).toBeLessThanOrEqual(110);
    expect(post.author).toEqual({ "@type": "Person", name: "Dana Lee" });
    expect(post.image).toBe("https://www.numo9.ca/api/public/v1/cms/media/abc/");
    const anonymous = json(
      article({
        title: "T",
        path: "/en/resources/t",
        language: "en-CA",
        publishedAt: null,
        author: "",
      }),
    );
    expect(anonymous.author).toEqual({ "@type": "Organization", name: "Numo9" });
    expect(anonymous.datePublished).toBeUndefined();
  });

  it("serialised safely: text can never close the script element", () => {
    const text = serializeJsonLd({ name: "</script><script>alert(1)</script>" });
    expect(text).not.toContain("</script>");
    expect(JSON.parse(text).name).toBe("</script><script>alert(1)</script>");
    const { container } = render(<JsonLd data={[organization({ origin: ORIGIN })]} />);
    const script = container.querySelector('script[type="application/ld+json"]')!;
    expect(JSON.parse(script.textContent!)[0]["@type"]).toBe("Organization");
  });
});
