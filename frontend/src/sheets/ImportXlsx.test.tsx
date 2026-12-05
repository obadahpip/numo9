import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { FakeSheetsServer, NEW_WORKBOOK_ID, ORG } from "./fixtures";
import { ImportXlsx } from "./ImportXlsx";

function serve(server: FakeSheetsServer) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/csrf"))
        return new Response(JSON.stringify({ csrfToken: "t" }));
      const form = init?.body instanceof FormData;
      const answer = server.handle(
        init?.method ?? "GET",
        url,
        init?.body && !form ? JSON.parse(String(init.body)) : undefined,
      );
      return new Response(JSON.stringify(answer.body), {
        status: answer.status,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
}
afterEach(() => vi.unstubAllGlobals());

const xlsx = (name = "Lead schedule FY2026.xlsx", size = 2048) =>
  new File([new Uint8Array(size)], name, {
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  });

/** L-04-T05 — Excel import: drop zone, report dialog. */
describe("ImportXlsx", () => {
  it("imports a dropped workbook and shows the report of unsupported formulas", async () => {
    const server = new FakeSheetsServer();
    serve(server);
    const { baseElement } = renderWithIntl(<ImportXlsx org={ORG} />);
    const zone = screen.getByRole("group", { name: "Import an Excel file" });
    fireEvent.drop(zone, { dataTransfer: { files: [xlsx()] } });
    const dialog = await screen.findByRole("dialog", { name: "Imported: Lead schedule FY2026" });
    expect(dialog).toHaveTextContent(
      "2 formulas can't be calculated in Numo9: the values Excel showed were kept",
    );
    const rows = within(dialog).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent)).toEqual([
      "Lead schedule!G2=INDEX(B2:B3,1)Functions Numo9 doesn't have: INDEX",
      "Lead schedule!H2=SUM(B:B)Formula Numo9 can't read (e.g. whole columns, other workbooks, names)",
    ]);
    expect(within(dialog).getByRole("link", { name: "Open the sheet" })).toHaveAttribute(
      "href",
      `/o/${ORG}/accounting/sheets/${NEW_WORKBOOK_ID}`,
    );
    await expectNoAxeViolations(baseElement);
    expect(server.imports).toBe(1);
  });

  it("refuses other files and files over 25 MB before uploading", async () => {
    const server = new FakeSheetsServer();
    serve(server);
    const user = userEvent.setup({ applyAccept: false });
    renderWithIntl(<ImportXlsx org={ORG} />);
    await user.upload(screen.getByLabelText("Excel file to import"), xlsx("notes.pdf"));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "notes.pdf isn't an Excel workbook (.xlsx).",
    );
    await user.upload(
      screen.getByLabelText("Excel file to import"),
      xlsx("big.xlsx", 26 * 1024 * 1024),
    );
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("big.xlsx is larger than 25 MB."),
    );
    expect(server.imports).toBe(0);
  });

  it("an import with nothing left out says so", async () => {
    const server = new FakeSheetsServer();
    server.importReport = { unsupported: [], truncated: [] };
    serve(server);
    const user = userEvent.setup();
    renderWithIntl(<ImportXlsx org={ORG} />);
    await user.upload(screen.getByLabelText("Excel file to import"), xlsx());
    expect(await screen.findByText("Every value and formula was imported.")).toBeInTheDocument();
  });
});
