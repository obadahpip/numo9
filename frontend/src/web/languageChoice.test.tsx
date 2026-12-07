import { act, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";

import enMessages from "../../messages/en-CA.json";
import frMessages from "../../messages/fr-CA.json";
import {
  chosenLanguage,
  rememberLanguage,
  suggestLanguage,
  translatedHref,
} from "./languageChoice";
import { LanguageSuggestion } from "./layout/LanguageSuggestion";
import { LanguageToggle } from "./layout/LanguageToggle";

let pathname = "/en/pricing";
vi.mock("next/navigation", () => ({ usePathname: () => pathname }));

/** X-03-T09 — language toggle, first-visit suggestion banner, cookie persistence. */
function clearCookies() {
  for (const part of document.cookie.split(";")) {
    const name = part.split("=")[0]?.trim();
    if (name) document.cookie = `${name}=; path=/; max-age=0`;
  }
}

function alternates(links: Record<string, string>) {
  for (const [code, href] of Object.entries(links)) {
    const link = document.createElement("link");
    link.rel = "alternate";
    link.hreflang = code;
    link.href = href;
    document.head.appendChild(link);
  }
}

const languages = (list: string[]) =>
  vi.spyOn(window.navigator, "languages", "get").mockReturnValue(list);

const wrap = (ui: React.ReactNode, locale: "en-CA" | "fr-CA" = "en-CA") =>
  render(
    <NextIntlClientProvider locale={locale} messages={locale === "fr-CA" ? frMessages : enMessages}>
      {ui}
    </NextIntlClientProvider>,
  );

beforeEach(() => {
  pathname = "/en/pricing";
  clearCookies();
  document.head.querySelectorAll('link[rel="alternate"]').forEach((l) => l.remove());
});
afterEach(() => vi.restoreAllMocks());

describe("language choice (X-03-T09)", () => {
  it("toggle lands on the translated equivalent: hreflang alternate first, else the slug map", () => {
    expect(translatedHref("/en/pricing", "fr")).toBe("/fr/tarifs");
    alternates({
      "en-CA": "https://www.numo9.ca/en/resources/gst-basics",
      "fr-CA": "https://www.numo9.ca/fr/ressources/tps-notions",
    });
    expect(translatedHref("/en/resources/gst-basics", "fr")).toBe("/fr/ressources/tps-notions");
    expect(translatedHref("/fr/ressources/tps-notions", "en")).toBe("/en/resources/gst-basics");
  });

  it("the toggle remembers the choice; the cookie then wins over Accept-Language", () => {
    pathname = "/en/products/payroll";
    wrap(<LanguageToggle segment="en" />);
    const toggle = screen.getByRole("link", { name: "Français" });
    expect(toggle).toHaveAttribute("href", "/fr/produits/paie");
    expect(toggle).toHaveAttribute("lang", "fr-CA");
    toggle.addEventListener("click", (e) => e.preventDefault());
    fireEvent.click(toggle);
    expect(chosenLanguage(document.cookie)).toBe("fr");
    expect(document.cookie).toContain("numo9_locale=fr-CA");
    // a browser asking for English no longer gets a suggestion: the choice stands
    expect(suggestLanguage({ page: "fr", languages: ["en-CA"], cookies: document.cookie })).toBe(
      null,
    );
  });

  it("suggests the browser's language only when it differs and nothing was chosen", () => {
    expect(suggestLanguage({ page: "en", languages: ["fr-CA", "en"], cookies: "" })).toBe("fr");
    expect(suggestLanguage({ page: "fr", languages: ["fr-FR"], cookies: "" })).toBeNull();
    expect(suggestLanguage({ page: "fr", languages: ["de", "en-GB"], cookies: "" })).toBe("en");
    expect(suggestLanguage({ page: "en", languages: ["de"], cookies: "" })).toBeNull();
    expect(
      suggestLanguage({ page: "en", languages: ["fr"], cookies: "a=1; numo9_locale=en-CA" }),
    ).toBeNull();
    rememberLanguage("en");
    expect(chosenLanguage(document.cookie)).toBe("en");
  });

  it("first visit: banner in the suggested language, dismissible, no redirect", async () => {
    languages(["fr-CA", "fr", "en"]);
    alternates({ "fr-CA": "/fr/tarifs" });
    wrap(<LanguageSuggestion segment="en" />);
    const banner = await screen.findByRole("complementary", { name: "Langue" });
    expect(banner).toHaveAttribute("lang", "fr-CA");
    expect(banner).toHaveTextContent("Ce site est aussi offert en français.");
    expect(screen.getByRole("link", { name: "Voir cette page en français" })).toHaveAttribute(
      "href",
      "/fr/tarifs",
    );
    expect(window.location.pathname).toBe("/"); // nothing navigated on its own
    act(() => {
      fireEvent.click(screen.getByRole("button", { name: "Rester en anglais" }));
    });
    expect(screen.queryByTestId("language-suggestion")).toBeNull();
    expect(chosenLanguage(document.cookie)).toBe("en"); // shown once: the choice is kept
  });

  it("no banner when the browser already reads the page's language or a choice exists", () => {
    languages(["en-CA"]);
    wrap(<LanguageSuggestion segment="en" />);
    expect(screen.queryByTestId("language-suggestion")).toBeNull();
  });

  it("French page, English browser: the banner speaks English", async () => {
    pathname = "/fr/tarifs";
    languages(["en-US"]);
    wrap(<LanguageSuggestion segment="fr" />, "fr-CA");
    const banner = await screen.findByRole("complementary", { name: "Language" });
    expect(banner).toHaveTextContent("This site is also available in English.");
    expect(screen.getByRole("link", { name: "View this page in English" })).toHaveAttribute(
      "href",
      "/en/pricing",
    );
    expect(screen.getByRole("button", { name: "Stay in French" })).toBeInTheDocument();
  });
});
