import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { DocumentTemplatePreview } from "./DocumentTemplatePreview";

/**
 * X-02-T45 — template editor preview: the same template side by side in English (Toronto sample
 * customer) and French (Montréal sample customer), from the server's Canadian samples. Switching
 * the document reloads both.
 */
let requested: string[] = [];

beforeEach(() => {
  requested = [];
  let n = 0;
  URL.createObjectURL = vi.fn(() => `blob:pdf-${++n}`);
  URL.revokeObjectURL = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      requested.push(url);
      return new Response(new Blob(["%PDF"]), {
        status: url.includes("sample=nowhere") ? 404 : 200,
      });
    }),
  );
});

describe("DocumentTemplatePreview", () => {
  it("shows English and French side by side with Canadian samples", async () => {
    renderWithIntl(<DocumentTemplatePreview org="acme" />);
    expect(await screen.findByTitle("English preview of the invoice")).toBeInTheDocument();
    expect(await screen.findByTitle("French preview of the invoice")).toBeInTheDocument();
    expect(screen.getByText("English — sample customer in Toronto, Ontario")).toBeInTheDocument();
    expect(screen.getByText("French — sample customer in Montréal, Quebec")).toBeInTheDocument();
    expect(requested).toEqual([
      "/api/v1/o/acme/documents/templates/preview?kind=invoice&sample=toronto",
      "/api/v1/o/acme/documents/templates/preview?kind=invoice&sample=montreal",
    ]);
    expect(document.querySelector('[data-sample="montreal"]')).toHaveAttribute("lang", "fr-CA");
  });

  it("reloads both previews for the statement", async () => {
    renderWithIntl(<DocumentTemplatePreview org="acme" />);
    await screen.findByTitle("French preview of the invoice");
    await userEvent.click(screen.getByRole("radio", { name: "Statement" }));
    expect(await screen.findByTitle("French preview of the statement")).toBeInTheDocument();
    await waitFor(() =>
      expect(requested).toContain(
        "/api/v1/o/acme/documents/templates/preview?kind=statement&sample=montreal",
      ),
    );
  });
});
