import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { Filing, Overview, SlipGrid } from "./hubApi";
import { YearEndHubScreen } from "./YearEndHubScreen";

/**
 * N-08-T21 — year-end hub: readiness cards with icon + word and fix links, Generate disabled with
 * the reason while a red card remains, review grid with the Summary totals row and masked SIN,
 * mark as reviewed → generate, validation results with the mapped problems and the XML download,
 * the change dialog after generation (amended slip with a required reason) and the amended return.
 */
afterEach(() => vi.unstubAllGlobals());

const TYPE = {
  label: "T4",
  slip_count: 2,
  amended: 0,
  cancelled: 0,
  totals: { "14": "120000.00" },
  latest_filing: null,
  unfiled_changes: 0,
  can_build: false,
};

function overview(overrides: Partial<Overview> = {}): Overview {
  return {
    tax_year: 2026,
    exists: true,
    status: "open",
    due_date: "2027-03-01",
    rz_account: "",
    reviewed_at: null,
    generated_at: null,
    schema_installed: false,
    readiness: [
      {
        key: "transmitter",
        status: "blocked",
        count: 1,
        message: "Transmitter details are missing: contact_email.",
        fix: "payroll/settings",
      },
      { key: "t4", status: "ready", count: 2, message: "2 T4 slips ready.", fix: "" },
      {
        key: "schema",
        status: "attention",
        count: 0,
        message: "The CRA schema of 2026 is not installed yet.",
        fix: "",
      },
    ],
    types: {
      t4: TYPE,
      t4a: { ...TYPE, label: "T4A", slip_count: 0, totals: {}, can_build: true },
      t5: { ...TYPE, label: "T5", slip_count: 0, totals: {}, can_build: true },
    },
    ...overrides,
  };
}

const GRID: SlipGrid = {
  slip_type: "t4",
  results: [
    {
      id: "s-luc",
      slip_type: "t4",
      report_type: "original",
      report_type_code: "O",
      is_current: true,
      holder: { kind: "worker", name: "Luc Tremblay", identifier: "*** *** 544" },
      province: "QC",
      boxes: { "14": "52000.00", "18": "686.40" },
      box_labels: {},
      details: {},
      reason: "",
      replaces: null,
      created_at: null,
      problems: [{ code: "no_dental_code", message: "Box 45 dental benefits code missing." }],
    },
    {
      id: "s-maya",
      slip_type: "t4",
      report_type: "original",
      report_type_code: "O",
      is_current: true,
      holder: { kind: "worker", name: "Maya Chen", identifier: "*** *** 286" },
      province: "ON",
      boxes: { "14": "68000.00", "16": "4034.10" },
      box_labels: {},
      details: {},
      reason: "",
      replaces: null,
      created_at: null,
      problems: [],
    },
  ],
  summary: {
    slip_count: 2,
    totals: { "14": "120000.00" },
    lines: {},
    remittances: null,
    difference: null,
  },
};

const FILING: Filing = {
  id: "f-1",
  slip_type: "t4",
  report_type: "original",
  reference: "N9000001",
  file_name: "T4-2026-O-N9000001.xml",
  slip_count: 2,
  created_at: "2027-01-10T10:00:00Z",
  valid: false,
  validated_at: "2027-01-10T10:00:00Z",
  schema_version: "1-27-1",
  issues: [
    {
      slip_type: "t4",
      slip: "s-luc",
      holder: "Luc Tremblay",
      box: "14",
      element: "empt_incamt",
      part: "slip",
      message:
        "T4 slip of Luc Tremblay — box 14 (Employment income): '52,000.00' is not a valid amount.",
    },
  ],
  warnings: [],
};

function serve(
  state: { overview: Overview; filings: Filing[] },
  handler?: (
    url: string,
    method: string,
    body: unknown,
  ) => { status?: number; body: unknown } | null,
) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? (JSON.parse(String(init.body)) as unknown) : null;
        calls.push({ url, method, body });
        const special = handler?.(url, method, body);
        if (special) return special;
        if (url.includes("/slips?type=")) return { body: GRID };
        if (url.endsWith("/filings")) return { body: { results: state.filings } };
        if (url.endsWith("/year-end/2026")) return { body: state.overview };
        return { body: {} };
      }),
    ),
  );
  return calls;
}

it("shows readiness, the grid with the Summary row and why Generate is off", async () => {
  serve({ overview: overview(), filings: [] });
  const { container } = renderWithIntl(<YearEndHubScreen org="acme" year={2026} />);
  expect(await screen.findByRole("heading", { name: "Year-end · 2026" })).toBeInTheDocument();
  expect(screen.getByText(/Slips and Summaries due March 1, 2027/)).toBeInTheDocument();
  const transmitter = container.querySelector('[data-card="transmitter"]') as HTMLElement;
  expect(within(transmitter).getByText("Fix")).toBeInTheDocument();
  expect(within(transmitter).getByRole("link", { name: "Open" })).toHaveAttribute(
    "href",
    "/o/acme/payroll/settings",
  );
  const generate = screen.getByRole("button", { name: "Generate XML returns" });
  expect(generate).toBeDisabled();
  expect(screen.getByText("Mark the slips as reviewed before generating.")).toBeInTheDocument();
  const table = await screen.findByRole("table");
  expect(within(table).getByText("*** *** 286")).toBeInTheDocument();
  expect(within(table).getByText("Box 45 dental benefits code missing.")).toBeInTheDocument();
  expect(within(table).getByText(/Summary \(2 slips\)/)).toBeInTheDocument();
  expect(within(table).getByText("$120,000.00")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "PDF copy of Maya Chen" })).toHaveAttribute(
    "href",
    "/api/v1/o/acme/payroll/year-end/2026/slips/s-maya/pdf",
  );
  expect(
    screen.getByText("No XML return yet: it is written when you generate."),
  ).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("marks as reviewed, then shows the blocked reason and the validation results", async () => {
  const state = { overview: overview(), filings: [] as Filing[] };
  const calls = serve(state, (url, method) => {
    if (url.endsWith("/review") && method === "POST") {
      state.overview = overview({ status: "reviewed" });
      return { body: state.overview };
    }
    return null;
  });
  renderWithIntl(<YearEndHubScreen org="acme" year={2026} />);
  await userEvent.click(await screen.findByRole("button", { name: "Mark as reviewed" }));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Done."));
  expect(calls.some((c) => c.url.endsWith("/review") && c.method === "POST")).toBe(true);
  expect(screen.getByRole("button", { name: "Generate XML returns" })).toBeDisabled();
  expect(
    screen.getByText(/Fix the red items first: Transmitter details are missing: contact_email\./),
  ).toBeInTheDocument();
});

it("lists the filings with mapped problems, changes a filed slip and files the amendment", async () => {
  const state = {
    overview: overview({
      status: "generated",
      readiness: [],
      types: { ...overview().types, t4: { ...TYPE, unfiled_changes: 0 } },
    }),
    filings: [FILING],
  };
  const calls = serve(state, (url, method) => {
    if (url.endsWith("/slips/s-maya") && method === "PATCH") {
      state.overview = {
        ...state.overview,
        status: "amended",
        types: { ...state.overview.types, t4: { ...TYPE, unfiled_changes: 1 } },
      };
      return { body: { ...GRID.results[1], report_type: "amended" } };
    }
    if (url.endsWith("/amendments") && method === "POST")
      return { status: 201, body: { ...FILING, id: "f-2", report_type: "amended" } };
    return null;
  });
  const { container } = renderWithIntl(<YearEndHubScreen org="acme" year={2026} />);
  expect(await screen.findByText("1 problem")).toBeInTheDocument();
  expect(screen.getByText(/'52,000\.00' is not a valid amount/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Download T4-2026-O-N9000001.xml" })).toHaveAttribute(
    "href",
    "/api/v1/o/acme/payroll/year-end/2026/filings/f-1/xml",
  );
  expect(screen.getByText(/The CRA schema of 2026 is not installed yet/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Change the slip of Maya Chen" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByText(/saving makes an amended slip \(A\)/)).toBeInTheDocument();
  const box14 = within(dialog).getByLabelText("Box 14");
  await userEvent.clear(box14);
  await userEvent.type(box14, "68500.00");
  await userEvent.type(within(dialog).getByLabelText(/Reason/), "Bonus missed");
  await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
  await waitFor(() =>
    expect(calls.find((c) => c.method === "PATCH")).toMatchObject({
      url: "/api/v1/o/acme/payroll/year-end/2026/slips/s-maya",
      body: { boxes: { "14": "68500.00", "16": "4034.10" }, reason: "Bonus missed" },
    }),
  );
  const file = await screen.findByRole("button", { name: "File the amended T4 return (1 change)" });
  await userEvent.click(file);
  await waitFor(() =>
    expect(calls.find((c) => c.url.endsWith("/amendments"))?.body).toEqual({
      type: "t4",
      note: "",
    }),
  );
  await expectNoAxeViolations(container);
});

it("50 employees: review → generate → valid return, in one short flow", async () => {
  const started = Date.now();
  const many: SlipGrid = {
    ...GRID,
    results: Array.from({ length: 50 }, (_, i) => ({
      ...GRID.results[1]!,
      id: `s-${i}`,
      holder: { kind: "worker", name: `Employee ${i + 1}`, identifier: "*** *** 286" },
    })),
    summary: { ...GRID.summary, slip_count: 50 },
  };
  const ready = overview({ readiness: [] });
  const state = { overview: ready, filings: [] as Filing[] };
  const calls = serve(state, (url, method) => {
    if (url.includes("/slips?type=")) return { body: many };
    if (url.endsWith("/review") && method === "POST") {
      state.overview = { ...ready, status: "reviewed" };
      return { body: state.overview };
    }
    if (url.endsWith("/generate") && method === "POST") {
      state.overview = { ...ready, status: "generated" };
      state.filings = [{ ...FILING, slip_count: 50, valid: true, issues: [] }];
      return { body: state.overview };
    }
    return null;
  });
  renderWithIntl(<YearEndHubScreen org="acme" year={2026} />);
  const table = await screen.findByRole("table");
  expect(within(table).getAllByRole("row")).toHaveLength(52);
  await userEvent.click(screen.getByRole("button", { name: "Mark as reviewed" }));
  const generate = await screen.findByRole("button", { name: "Generate XML returns" });
  await waitFor(() => expect(generate).toBeEnabled());
  await userEvent.click(generate);
  expect(await screen.findByText("Valid")).toBeInTheDocument();
  expect(calls.filter((c) => c.method === "POST").map((c) => c.url.split("/").pop())).toEqual([
    "review",
    "generate",
  ]);
  expect(Date.now() - started).toBeLessThan(10 * 60 * 1000);
});

it("shows the e-file notice past five slips of a type", async () => {
  const base = overview();
  serve({
    overview: {
      ...base,
      types: { ...base.types, t4: { ...TYPE, slip_count: 6, efile_required: true } },
    },
    filings: [],
  });
  const { container } = renderWithIntl(<YearEndHubScreen org="acme" year={2026} />);
  await screen.findByRole("heading", { name: "Year-end · 2026" });
  expect(container.querySelector("[data-efile]")).toHaveTextContent(
    "More than 5 T4 slips: the CRA requires you to file them over the Internet.",
  );
});

it("issues the generated slips to employees and shows what was issued (N-08-T18)", async () => {
  const issue = { can_issue: true, issued: 0, employees: 0, emailed: 0, to_issue: 2, last: null };
  const generated = overview({ status: "generated", readiness: [], issue });
  const state = { overview: generated, filings: [{ ...FILING, valid: true, issues: [] }] };
  const calls = serve(state, (url, method) => {
    if (url.endsWith("/issue") && method === "POST") {
      state.overview = {
        ...generated,
        issue: { ...issue, issued: 2, employees: 2, emailed: 2, to_issue: 0 },
      };
      return {
        body: {
          ...state.overview,
          result: { issued: 2, by_type: { t4: 2 }, withdrawn: 0, employees: 2, emailed: 2 },
        },
      };
    }
    return null;
  });
  const { container } = renderWithIntl(<YearEndHubScreen org="acme" year={2026} />);
  expect(await screen.findByText("2 slips not issued yet.")).toBeInTheDocument();
  expect(screen.getByRole("listitem", { current: "step" })).toHaveTextContent(
    "3 Issue to employees",
  );
  await userEvent.click(screen.getByRole("button", { name: "Issue to employees" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("Issued 2 slips; 2 emails sent."),
  );
  expect(calls.filter((c) => c.method === "POST").map((c) => c.url.split("/").pop())).toEqual([
    "issue",
  ]);
  expect(container.querySelector("[data-issue]")).toHaveTextContent(
    "2 slips issued to 2 employees (2 by email).",
  );
  expect(screen.getByText("3 Issue to employees (done)")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});
