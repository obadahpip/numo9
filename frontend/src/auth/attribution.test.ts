import { beforeEach, describe, expect, it } from "vitest";

import {
  attributionFrom,
  currentAttribution,
  externalReferrer,
  FIRST_TOUCH_KEY,
  firstTouch,
  leadSource,
  rememberFirstTouch,
} from "./attribution";

describe("attributionFrom (U-08-T07)", () => {
  it("reads UTM parameters, referral source and promo code", () => {
    expect(
      attributionFrom(
        "?utm_source=newsletter&utm_medium=email&utm_campaign=founding-1000&ref=friend&promo=FOUNDING25",
        "https://numo9.ca/pricing",
      ),
    ).toEqual({
      utm_source: "newsletter",
      utm_medium: "email",
      utm_campaign: "founding-1000",
      referral_source: "friend",
      promo_code: "FOUNDING25",
      referrer: "https://numo9.ca/pricing",
    });
  });

  it("prefers the long parameter names and skips empty values", () => {
    expect(attributionFrom("?referral_source=CPA&ref=x&promo_code=A&utm_term=%20")).toEqual({
      referral_source: "CPA",
      promo_code: "A",
    });
  });

  it("returns nothing for a plain link", () => {
    expect(attributionFrom("", "")).toEqual({});
  });
});

describe("first touch, cookie-less (Q-02-T06)", () => {
  const setReferrer = (value: string) =>
    Object.defineProperty(document, "referrer", { value, configurable: true });

  beforeEach(() => {
    window.sessionStorage.clear();
    setReferrer("");
  });

  it("keeps referrers of other sites without query string; drops our own", () => {
    expect(externalReferrer("https://search.example/r?q=a%40b.ca#x", "https://numo9.ca")).toBe(
      "https://search.example/r",
    );
    expect(externalReferrer("https://numo9.ca/en/pricing", "https://numo9.ca")).toBe("");
    expect(externalReferrer("not a url", "https://numo9.ca")).toBe("");
  });

  it("stores the first page's source in sessionStorage only, and keeps it", () => {
    window.history.pushState({}, "", "/en/pricing?utm_source=google&utm_medium=cpc&ref=CPA-BC");
    setReferrer("https://search.example/results?q=books");
    expect(rememberFirstTouch()).toEqual({
      utm_source: "google",
      utm_medium: "cpc",
      referral_source: "CPA-BC",
      referrer: "https://search.example/results",
      landing_path: "/en/pricing",
    });
    // a later page of the visit: the first touch wins
    window.history.pushState({}, "", "/en/start/trial?utm_source=newsletter");
    setReferrer("http://localhost:3000/en/pricing");
    expect(rememberFirstTouch().utm_source).toBe("google");
    expect(currentAttribution()).toEqual({
      utm_source: "google",
      utm_medium: "cpc",
      referral_source: "CPA-BC",
      referrer: "https://search.example/results",
      landing_path: "/en/pricing",
    });
    expect(document.cookie).toBe("");
    expect(window.localStorage.length).toBe(0);
    expect(JSON.parse(window.sessionStorage.getItem(FIRST_TOUCH_KEY) ?? "{}").utm_source).toBe(
      "google",
    );
  });

  it("falls back to the current page without a stored first touch", () => {
    window.history.pushState({}, "", "/en/contact?utm_campaign=spring");
    expect(currentAttribution()).toEqual({ utm_campaign: "spring" });
    window.sessionStorage.setItem(FIRST_TOUCH_KEY, "{not json");
    expect(firstTouch()).toBeNull();
  });

  it("maps the attribution to the lead forms' hidden fields", () => {
    expect(
      leadSource({
        utm_source: "google",
        referral_source: "CPA-BC",
        promo_code: "FOUNDING25",
        landing_path: "/en/pricing",
      }),
    ).toEqual({ utm_source: "google", referral_code: "CPA-BC", landing_path: "/en/pricing" });
  });

  it("survives storage that throws", () => {
    const broken = {
      getItem: () => null,
      setItem: () => {
        throw new Error("quota");
      },
    } as unknown as Storage;
    window.history.pushState({}, "", "/en?utm_source=x");
    expect(rememberFirstTouch(broken)).toEqual({ utm_source: "x", landing_path: "/en" });
  });
});
