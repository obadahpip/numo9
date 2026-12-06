import { screen } from "@testing-library/react";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import enCA from "../../messages/en-CA.json";
import frCA from "../../messages/fr-CA.json";
import { me, meFr, ORG } from "./fixtures";
import { appLocale, applyEmployeeLocale, employeeLocale } from "./language";
import { SelfServiceHome } from "./SelfServiceHome";

/**
 * M-06-T12 — i18n and the employee language default: self-service opens in the worker's
 * language (EN / FR) unless the person already chose one (the numo9_locale cookie); every
 * self-service message exists in en-CA and fr-CA and the French isn't the English placeholder.
 */
afterEach(() => vi.unstubAllGlobals());

describe("employee language default", () => {
  it("maps the worker's language to the app's locale", () => {
    expect(appLocale("fr-ca")).toBe("fr-CA");
    expect(appLocale("en-ca")).toBe("en-CA");
  });

  it("switches only when nothing was chosen and the language differs", () => {
    expect(employeeLocale("fr-ca", "en-CA", "")).toBe("fr-CA");
    expect(employeeLocale("fr-ca", "en-CA", "other=1; numo9_locale=en-CA")).toBeNull();
    expect(employeeLocale("fr-ca", "fr-CA", "")).toBeNull();
    expect(employeeLocale("en-ca", "en-CA", "")).toBeNull();
    expect(employeeLocale(undefined, "en-CA", "")).toBeNull();
  });

  it("writes the cookie once and reloads", () => {
    const doc = { cookie: "" };
    const reload = vi.fn();
    expect(applyEmployeeLocale("fr-ca", "en-CA", doc, reload)).toBe(true);
    expect(doc.cookie).toBe("numo9_locale=fr-CA; path=/; max-age=31536000; samesite=lax");
    expect(reload).toHaveBeenCalledTimes(1);
    expect(applyEmployeeLocale("fr-ca", "en-CA", { cookie: "numo9_locale=fr-CA" }, reload)).toBe(
      false,
    );
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("the home of an English employee in English stays as it is", async () => {
    vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: me() }))));
    renderWithIntl(<SelfServiceHome org={ORG} />);
    expect(await screen.findByRole("heading", { name: "Hi Maya" })).toBeInTheDocument();
    expect(document.cookie).not.toContain("numo9_locale");
    expect(meFr().worker.language).toBe("fr-ca");
  });
});

type Tree = { [key: string]: string | Tree };

function flat(tree: Tree, prefix = ""): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(tree)) {
    if (typeof value === "string") out[`${prefix}${key}`] = value;
    else Object.assign(out, flat(value, `${prefix}${key}.`));
  }
  return out;
}

describe("self-service catalogues", () => {
  const en = flat((enCA as unknown as Tree).selfService as Tree);
  const fr = flat((frCA as unknown as Tree).selfService as Tree);

  it("has every key in both languages, French translated", () => {
    expect(Object.keys(en).length).toBeGreaterThan(60);
    expect(Object.keys(fr).sort()).toEqual(Object.keys(en).sort());
    // "Documents" and "Description" are the French words too
    const same = new Set(["home.documents", "slips.boxName"]);
    const placeholders = Object.keys(en).filter(
      (key) =>
        !same.has(key) &&
        en[key] === fr[key] &&
        /[a-z]{3}/i.test(en[key]!.replace(/\{[^}]*\}/g, "")),
    );
    expect(placeholders).toEqual([]);
  });

  it("uses Canadian terms (vacation, never annual leave)", () => {
    const text = Object.values(en).join(" ").toLowerCase();
    expect(text).not.toContain("annual leave");
    expect(text).toContain("vacation");
  });
});
