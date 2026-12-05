import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { ConstantsInUsePanel } from "./ConstantsInUsePanel";
import { constantsUrl, refusalMessage } from "./constantsApi";
import { ontarioJuly, quebecJuly } from "./fixtures";

/**
 * N-01-T07 — the "Constants in use" panel: the edition and the key CPP / EI / tax figures for the
 * chosen pay date and province; Quebec shows QPP and QPIP; a refusal is shown as worded by the
 * API; in run review (`fixed`) the pickers are hidden.
 */
afterEach(() => vi.unstubAllGlobals());

function serve() {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        if (url.includes("province=QC")) return { body: quebecJuly() };
        if (url.includes("date=2025-12-31")) {
          return {
            status: 400,
            body: {
              pay_date: ["No payroll tables are in force on 2025-12-31."],
              code: "payroll.edition.none",
            },
          };
        }
        return { body: ontarioJuly() };
      }),
    ),
  );
  return urls;
}

it("shows the edition and the key figures, and follows the pickers", async () => {
  const urls = serve();
  const { container } = renderWithIntl(<ConstantsInUsePanel org="acme" payDate="2026-07-17" />);
  expect(await screen.findByText(/T4127 July 2026, in force from July 1, 2026/)).toHaveTextContent(
    "(tax year 2026)",
  );
  expect(urls[0]).toBe("/api/v1/o/acme/payroll/constants?date=2026-07-17");
  const pension = screen.getByRole("heading", { name: "CPP (pension plan)" });
  expect(pension).toBeInTheDocument();
  expect(screen.getByText("5.95%")).toBeInTheDocument();
  expect(screen.getByText("$74,600.00")).toBeInTheDocument();
  expect(screen.getByText("$4,230.45")).toBeInTheDocument();
  expect(screen.getByText("1.63%")).toBeInTheDocument();
  expect(screen.getByText("1.4 × the employee premium")).toBeInTheDocument();
  expect(screen.getByText("ON basic personal amount")).toBeInTheDocument();
  expect(screen.queryByText("Quebec Parental Insurance Plan (QPIP)")).not.toBeInTheDocument();
  await expectNoAxeViolations(container);

  await userEvent.selectOptions(screen.getByLabelText("Province or territory of employment"), "QC");
  expect(await screen.findByRole("heading", { name: "QPP (pension plan)" })).toBeInTheDocument();
  expect(
    screen.getByRole("heading", { name: "Quebec Parental Insurance Plan (QPIP)" }),
  ).toBeVisible();
  expect(screen.getByText("6.3%")).toBeInTheDocument();
  expect(urls.at(-1)).toBe("/api/v1/o/acme/payroll/constants?date=2026-07-17&province=QC");
});

it("shows the API's refusal when no tables are in force", async () => {
  serve();
  renderWithIntl(<ConstantsInUsePanel org="acme" payDate="2025-12-31" province="ON" />);
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent(
      "No payroll tables are in force on 2025-12-31.",
    ),
  );
});

it("hides the pickers in run review", async () => {
  serve();
  renderWithIntl(<ConstantsInUsePanel org="acme" payDate="2026-07-17" province="ON" fixed />);
  await screen.findByText(/T4127 July 2026/);
  expect(screen.queryByLabelText("Pay date")).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Province or territory of employment")).not.toBeInTheDocument();
});

it("builds the URL and reads refusals", () => {
  expect(constantsUrl("acme", "", "")).toBe("/api/v1/o/acme/payroll/constants");
  expect(refusalMessage({ province: ["Choose…"], code: "x" })).toBe("Choose…");
  expect(refusalMessage({ detail: "Nope" })).toBe("Nope");
  expect(refusalMessage(null)).toBe("");
});
