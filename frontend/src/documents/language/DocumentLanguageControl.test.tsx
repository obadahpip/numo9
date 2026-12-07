import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { DocumentLanguageControl } from "./DocumentLanguageControl";

/**
 * X-02-T25 — LanguageChip + "Change for this document" in the document editors: a draft's
 * language can be changed for that document; an issued one shows its renditions; a new
 * document or a bill shows the contact's language, read-only.
 */

const REF = { org: "org-1", side: "sales" as const, kind: "invoice" as const, id: "inv-1" };

afterEach(() => vi.unstubAllGlobals());

describe("DocumentLanguageControl", () => {
  it("changes a draft's language for this document only", async () => {
    let state = {
      effective: { primary: "en-ca", secondary: "", source: "organisation" },
      issued: false,
      chosen: "",
    };
    const fetcher = vi.fn(
      serveJson((url, init) => {
        if (url.endsWith("/language") && init?.method === "POST") {
          state = {
            effective: { primary: "fr-ca", secondary: "", source: "document" },
            issued: false,
            chosen: "fr-ca",
          };
        }
        return { body: state };
      }),
    );
    vi.stubGlobal("fetch", fetcher);
    renderWithIntl(<DocumentLanguageControl org="org-1" documentRef={REF} />);
    const chip = await screen.findByRole("button", { name: "Document language: English" });
    expect(chip).toHaveTextContent("EN");
    fireEvent.click(chip);
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Change for this document")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("radio", { name: "French" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Apply" }));
    expect(await within(dialog).findByRole("status")).toHaveTextContent(
      "Language changed for this document.",
    );
    expect(screen.getByRole("button", { name: "Document language: French" })).toHaveTextContent(
      "FR",
    );
    const post = fetcher.mock.calls.find(([, init]) => init?.method === "POST");
    expect(post?.[0]).toBe("/api/v1/o/org-1/documents/sales/invoice/inv-1/language");
  });

  it("shows an issued document's renditions instead", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url) =>
          url.endsWith("/language")
            ? {
                body: {
                  effective: { primary: "fr-ca", secondary: "", source: "quebec" },
                  issued: true,
                  chosen: "",
                },
              }
            : { body: { results: [] } },
        ),
      ),
    );
    renderWithIntl(<DocumentLanguageControl org="org-1" documentRef={REF} />);
    fireEvent.click(await screen.findByRole("button", { name: "Document language: French" }));
    expect(
      await screen.findByText(/Not issued yet|Languages of this document/),
    ).toBeInTheDocument();
  });

  it("is a read-only chip with the contact's language for a bill", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson(() => ({
          body: {
            id: "c-1",
            document_language_effective: { primary: "fr-ca", source: "quebec" },
          },
        })),
      ),
    );
    renderWithIntl(
      <DocumentLanguageControl org="org-1" documentRef={null} contactId="c-1" readOnly />,
    );
    const chip = await screen.findByLabelText("Document language: French");
    expect(chip.tagName).toBe("SPAN");
    expect(screen.queryByRole("button", { name: /Document language/ })).toBeNull();
  });
});
