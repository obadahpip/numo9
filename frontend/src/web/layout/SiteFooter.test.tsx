import { render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";

import messages from "../../../messages/en-CA.json";

import type { FormatMessage } from "@/i18n";

import { SiteFooter, statusUrl } from "./SiteFooter";

const fm: FormatMessage = (descriptor, values) =>
  descriptor.defaultMessage.replace(/\{(\w+)\}/g, (_m, key: string) => String(values?.[key] ?? ""));

describe("SiteFooter (Q-01-T08)", () => {
  it("lists the products, the five legal pages and the status page", () => {
    render(
      <NextIntlClientProvider locale="en-CA" messages={messages}>
        <SiteFooter segment="fr" fm={fm} year={2026} status="https://status.numo9.example" />
      </NextIntlClientProvider>,
    );
    expect(screen.getByRole("link", { name: "Payroll" })).toHaveAttribute(
      "href",
      "/fr/produits/paie",
    );
    // French addresses use the localised slugs (X-03-T02)
    for (const path of [
      "conditions-utilisation",
      "confidentialite",
      "utilisation-acceptable",
      "temoins",
      "securite",
    ]) {
      expect(document.querySelector(`a[href="/fr/juridique/${path}"]`)).not.toBeNull();
    }
    expect(screen.getByRole("link", { name: "System status" })).toHaveAttribute(
      "href",
      "https://status.numo9.example",
    );
    expect(screen.getByText(/© 2026 Numo9/)).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Site" })).toBeInTheDocument();
    // the language toggle (X-03-T09): the same page in English
    expect(screen.getByTestId("language-toggle")).toHaveAttribute("hreflang", "en-CA");
  });

  it("links the status page only for an https URL", () => {
    expect(statusUrl({ NUMO9_STATUS_URL: "https://status.example" })).toBe(
      "https://status.example",
    );
    expect(statusUrl({ NUMO9_STATUS_URL: "http://status.example" })).toBeNull();
    expect(statusUrl({ NUMO9_STATUS_URL: "javascript:alert(1)" })).toBeNull();
    expect(statusUrl({})).toBeNull();
    render(
      <NextIntlClientProvider locale="en-CA" messages={messages}>
        <SiteFooter segment="en" fm={fm} year={2026} status={null} />
      </NextIntlClientProvider>,
    );
    expect(screen.queryByRole("link", { name: "System status" })).toBeNull();
  });
});
