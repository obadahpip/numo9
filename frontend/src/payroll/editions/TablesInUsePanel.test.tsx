import { fireEvent, screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { editionsUrl, type TablesInUse } from "./editionsApi";
import { TablesInUsePanel } from "./TablesInUsePanel";

/**
 * N-12-T15 — "Tables in use" panel of payroll settings: the edition per jurisdiction on the pay
 * date with its effective dates — the July edition after 1 July, January before — and the
 * editions over time (in use / applies later); no tables in force is said plainly.
 */
afterEach(() => vi.unstubAllGlobals());

const JURISDICTIONS: [string, string][] = [
  ["FED", "Federal"],
  ["AB", "Alberta"],
  ["BC", "British Columbia"],
  ["MB", "Manitoba"],
  ["NB", "New Brunswick"],
  ["NL", "Newfoundland and Labrador"],
  ["NS", "Nova Scotia"],
  ["NT", "Northwest Territories"],
  ["NU", "Nunavut"],
  ["ON", "Ontario"],
  ["PE", "Prince Edward Island"],
  ["QC", "Quebec"],
  ["SK", "Saskatchewan"],
  ["YT", "Yukon"],
];

const january = {
  id: "jan",
  name: "T4127 January 2026",
  tax_year: 2026,
  effective_from: "2026-01-01",
  effective_until: "2026-07-01",
  status: "superseded" as const,
  status_label: "Superseded",
};
const july = {
  id: "jul",
  name: "T4127 July 2026",
  tax_year: 2026,
  effective_from: "2026-07-01",
  effective_until: null,
  status: "active" as const,
  status_label: "Active",
};

function answer(date: string): TablesInUse {
  const current = date >= "2026-07-01" ? july : date >= "2026-01-01" ? january : null;
  return {
    date,
    in_use: JURISDICTIONS.map(([jurisdiction, jurisdiction_label]) => ({
      jurisdiction,
      jurisdiction_label,
      edition: current,
    })),
    editions: [
      { ...july, in_use: current === july },
      { ...january, in_use: current === january },
    ],
  };
}

function serve() {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        if (url.includes("fail")) return { status: 500, body: {} };
        const date = new URL(url, "http://x").searchParams.get("date") ?? "2026-07-17";
        return { body: answer(date) };
      }),
    ),
  );
  return urls;
}

it("shows the July edition per jurisdiction after 1 July", async () => {
  const urls = serve();
  const { container } = renderWithIntl(<TablesInUsePanel org="acme" date="2026-07-17" />);
  const quebec = await screen.findByRole("row", { name: /Quebec/ });
  expect(within(quebec).getByText("T4127 July 2026")).toBeInTheDocument();
  expect(within(quebec).getByText("July 1, 2026")).toBeInTheDocument();
  expect(within(quebec).getByText("Until a new edition")).toBeInTheDocument();
  expect(screen.getAllByRole("row")).toHaveLength(15); // header + federal + 13
  expect(screen.getByRole("rowheader", { name: "Federal" })).toBeInTheDocument();
  expect(urls[0]).toBe("/api/v1/o/acme/payroll/editions?date=2026-07-17");
  const history = screen.getByRole("heading", { name: "Editions over time" }).parentElement!;
  expect(within(history).getByText("In use on July 17, 2026")).toBeInTheDocument();
  expect(within(history).getByText("January 1, 2026 to June 30, 2026")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("before 1 July the January edition is in use and July is announced", async () => {
  serve();
  renderWithIntl(<TablesInUsePanel org="acme" date="2026-06-30" />);
  const ontario = await screen.findByRole("row", { name: /Ontario/ });
  expect(within(ontario).getByText("T4127 January 2026")).toBeInTheDocument();
  expect(within(ontario).getByText("June 30, 2026")).toBeInTheDocument(); // last day
  expect(screen.getByText("Applies from July 1, 2026")).toBeInTheDocument();
});

it("follows the date picker and says when no tables are in force", async () => {
  const urls = serve();
  renderWithIntl(<TablesInUsePanel org="acme" date="2026-07-17" />);
  await screen.findByRole("row", { name: /Quebec/ });
  const picker = screen.getByLabelText("Pay date");
  fireEvent.change(picker, { target: { value: "2025-12-31" } });
  expect(await screen.findByText(/No CRA tables are in force on December 31, 2025/)).toBeVisible();
  expect(urls.at(-1)).toBe("/api/v1/o/acme/payroll/editions?date=2025-12-31");
  expect(screen.queryByRole("row", { name: /Quebec/ })).not.toBeInTheDocument();
});

it("an API failure is said plainly", async () => {
  serve();
  renderWithIntl(<TablesInUsePanel org="fail" date="2026-07-17" />);
  expect(await screen.findByRole("alert")).toHaveTextContent("can't be shown right now");
});

it("builds the URL with or without a date", () => {
  expect(editionsUrl("acme", "")).toBe("/api/v1/o/acme/payroll/editions");
  expect(editionsUrl("a b", "2026-07-01")).toBe("/api/v1/o/a%20b/payroll/editions?date=2026-07-01");
});
