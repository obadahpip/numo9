import { fireEvent, screen } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { regenerateChoices, renditionsApi, type Rendition } from "./api";
import { DocumentRenditions } from "./DocumentRenditions";

/**
 * X-02-T24 — renditions of an issued document: "As issued" (the re-print language) and copies
 * made with "Regenerate in other language", each with its PDF; the original is kept.
 */

const REF = { org: "org-1", side: "sales" as const, kind: "invoice" as const, id: "inv-1" };
const ORIGINAL: Rendition = {
  rendition: 1,
  revision: 0,
  language: "en-ca",
  secondary_language: "",
  bilingual: false,
  source: "organisation",
  original: true,
  created_at: "2026-12-01T10:00:00Z",
};

afterEach(() => vi.unstubAllGlobals());

describe("regenerateChoices", () => {
  it("offers the other language and bilingual", () => {
    expect(regenerateChoices(ORIGINAL)).toEqual(["fr-ca", "bilingual"]);
    expect(regenerateChoices({ ...ORIGINAL, language: "fr-ca" })).toEqual(["en-ca", "bilingual"]);
    expect(
      regenerateChoices({ ...ORIGINAL, bilingual: true, secondary_language: "fr-ca" }),
    ).toEqual(["fr-ca"]);
    expect(regenerateChoices(undefined)).toEqual([]);
  });

  it("builds the rendition PDF address with the revision", () => {
    expect(renditionsApi.pdfUrl({ ...REF, revision: 1 }, 2)).toBe(
      "/api/v1/o/org-1/documents/sales/invoice/inv-1/renditions/2/pdf?revision=1",
    );
  });
});

describe("DocumentRenditions", () => {
  it("lists the issue language and regenerates in French, keeping the original", async () => {
    let rows: Rendition[] = [ORIGINAL];
    const fetcher = vi.fn(
      serveJson((url, init) => {
        if (url.endsWith("/regenerate") && init?.method === "POST") {
          const made: Rendition = {
            ...ORIGINAL,
            rendition: 2,
            language: "fr-ca",
            source: "regenerated",
            original: false,
          };
          rows = [...rows, made];
          return { status: 201, body: made };
        }
        return { body: { results: rows } };
      }),
    );
    vi.stubGlobal("fetch", fetcher);
    renderWithIntl(<DocumentRenditions documentRef={REF} />);
    expect(await screen.findByText("As issued")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Regenerate in French" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "A copy in French is ready. The original stays as issued.",
    );
    expect(await screen.findByText("Regenerated")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Open PDF" })[1]).toHaveAttribute(
      "href",
      "/api/v1/o/org-1/documents/sales/invoice/inv-1/renditions/2/pdf",
    );
  });

  it("says a draft prints in the contact's language", async () => {
    vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: { results: [] } }))));
    renderWithIntl(<DocumentRenditions documentRef={REF} />);
    expect(await screen.findByText(/Not issued yet/)).toBeInTheDocument();
  });
});
