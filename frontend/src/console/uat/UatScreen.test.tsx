import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { resetCsrfToken } from "@/auth/client";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { defectIssueUrl, runQuery, type UatRow, type UatRunDetail } from "./api";
import { UatScreen, filtersFor } from "./UatScreen";

/**
 * T-02-T04 — UAT sheet UI: rows grouped by component with progress rings, filters (My rows /
 * Failed / Blocked), a row opened in place with its script, evidence paste / upload / link and
 * the result buttons; "Create defect" opens a GitHub issue pre-filled with the row reference.
 * (Row rules — passed only with evidence, failed only with a defect link — are enforced and
 * tested by the API: backend/tests/test_uat_api.py.)
 */

const row = (overrides: Partial<UatRow> = {}): UatRow => ({
  id: "row-1",
  ref: "D-03b-AC1",
  component: "D",
  deliverable: "D-03b",
  kind: "criterion",
  criterion_source: "plan",
  criterion: "editing invoice 101 (CAD 1,130.00) to CAD 1,017.00 produces 101-1",
  script_ref: "uat/component-d.md#d-03b-invoice-revisions",
  steps: "1. Open invoice 101\n2. Edit the line to 900.00",
  test_data: "Invoice 101, CAD 1,130.00",
  expected: "Invoice 101-1 saved; 101 marked superseded",
  gap_refs: "",
  deep_link: "https://staging.numo9.ca/sales/invoices",
  status: "not_started",
  blocked_reason: "",
  tester: null,
  tested_at: null,
  defect_url: "",
  notes: "",
  evidence: [],
  automated: [],
  automated_summary: {
    passed: 0,
    failed: 0,
    skipped: 0,
    error: 0,
    green: false,
    run_url: "",
    commit: "",
    recorded_at: null,
  },
  ...overrides,
});

const gapRow = row({
  id: "row-2",
  ref: "gap-27",
  component: "GAP",
  deliverable: "",
  kind: "gap",
  criterion: "Bank module plan-locked → Never-locked accounts",
  status: "failed",
  defect_url: "https://github.com/obadahpip/numo9/issues/41",
  tester: { id: "u1", name: "Rana Tester" },
  tested_at: "2026-12-07T15:00:00Z",
  automated: [
    {
      runner: "playwright",
      test: "gap-27.spec.ts::new organisation spends from a new chequing account @gap-27",
      file: "frontend/e2e/gap-27.spec.ts",
      outcome: "passed",
      matched_by: "tag",
      run_url: "https://github.com/obadahpip/numo9/actions/runs/4242",
      commit: "abc1234def",
      recorded_at: "2026-12-07T15:00:00Z",
    },
  ],
  automated_summary: {
    passed: 1,
    failed: 0,
    skipped: 0,
    error: 0,
    green: true,
    run_url: "https://github.com/obadahpip/numo9/actions/runs/4242",
    commit: "abc1234def",
    recorded_at: "2026-12-07T15:00:00Z",
  },
});

const detail = (rows: UatRow[]): UatRunDetail => ({
  id: "run-1",
  name: "Phase 5 UAT",
  phase: 5,
  environment: "staging",
  environment_url: "https://staging.numo9.ca",
  status: "open",
  delivered_at: null,
  deemed_acceptance_on: null,
  signed_by: null,
  signed_name: "",
  signed_at: null,
  minor_defects: "",
  progress: { total: 2, not_started: 1, passed: 0, failed: 1, blocked: 0 },
  components: [
    { component: "D", total: 1, not_started: 1, passed: 0, failed: 0, blocked: 0 },
    { component: "GAP", total: 1, not_started: 0, passed: 0, failed: 1, blocked: 0 },
  ],
  rows,
  can_sign: false,
});

const calls: { url: string; method: string; body: unknown }[] = [];
let current: UatRow[] = [];

function serve() {
  calls.length = 0;
  current = [row(), gapRow];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      const raw = init?.body;
      const body = raw instanceof FormData ? raw : raw ? JSON.parse(String(raw)) : undefined;
      calls.push({ url, method, body });
      const json = (data: unknown, status = 200) =>
        new Response(JSON.stringify(data), {
          status,
          headers: { "Content-Type": "application/json" },
        });
      if (url.includes("auth/csrf")) return json({ csrfToken: "t" });
      if (url.endsWith("/platform/uat/runs")) return json({ runs: [detail([])] });
      if (url.includes("/platform/uat/runs/run-1")) {
        const failedOnly = url.includes("status=failed");
        return json(detail(failedOnly ? current.filter((r) => r.status === "failed") : current));
      }
      if (url.endsWith("/rows/row-1/evidence")) {
        const evidence =
          body instanceof FormData
            ? { id: "ev-2", kind: "file", filename: (body.get("file") as File).name }
            : { id: "ev-1", kind: "text", text: body.text, filename: "", url: "" };
        current = [row({ evidence: [evidence as never] }), gapRow];
        return json(
          { ...evidence, content_type: "", size: 1, created_at: "", created_by: null },
          201,
        );
      }
      if (url.endsWith("/rows/row-1") && method === "PATCH") {
        current = [
          row({
            ...current[0],
            status: body.status,
            tester: { id: "u1", name: "Rana Tester" },
            tested_at: "2026-12-07T15:00:00Z",
          }),
          gapRow,
        ];
        return json(current[0]);
      }
      return json({}, 404);
    }),
  );
}

beforeEach(() => {
  resetCsrfToken();
  serve();
});
afterEach(() => vi.unstubAllGlobals());

test("filters map to the API query", () => {
  expect(runQuery(filtersFor("failed", "D", ""))).toBe("?component=D&status=failed");
  expect(runQuery(filtersFor("mine", "", "101"))).toBe("?mine=1&q=101");
  expect(runQuery(filtersFor("all", "", ""))).toBe("");
});

test("the defect link pre-fills the GitHub issue template with the row reference", () => {
  const url = new URL(defectIssueUrl({ name: "Phase 5 UAT" }, row()));
  expect(url.pathname).toBe("/obadahpip/numo9/issues/new");
  expect(url.searchParams.get("template")).toBe("uat-defect.yml");
  expect(url.searchParams.get("row_ref")).toBe("D-03b-AC1");
  expect(url.searchParams.get("title")).toBe("[UAT D-03b-AC1] ");
  expect(url.searchParams.get("run")).toBe("Phase 5 UAT");
});

test("rows grouped by component with progress rings; Failed filter", async () => {
  const user = userEvent.setup();
  const { container } = renderWithIntl(<UatScreen />);
  expect(await screen.findByRole("heading", { name: "Component D" })).toBeVisible();
  expect(screen.getByRole("heading", { name: "Gap rows (Xero gap closure)" })).toBeVisible();
  expect(screen.getByRole("img", { name: "D: 0 of 1 passed" })).toBeVisible();
  expect(screen.getByText(/0 of 2 passed · 1 failed · 0 blocked · 1 not started/)).toBeVisible();
  await expectNoAxeViolations(container);

  await user.click(screen.getByRole("button", { name: "Failed" }));
  await waitFor(() =>
    expect(screen.queryByRole("heading", { name: "Component D" })).not.toBeInTheDocument(),
  );
  expect(calls.some((c) => c.url.includes("status=failed"))).toBe(true);
  expect(screen.getByRole("button", { name: "Open gap-27" })).toBeVisible();
});

test("one row: open, paste text evidence, upload a file, pass (Flow C)", async () => {
  const user = userEvent.setup();
  renderWithIntl(<UatScreen />);
  await user.click(await screen.findByRole("button", { name: "Open D-03b-AC1" }));
  const panel = document.querySelector('[data-row-panel="D-03b-AC1"]') as HTMLElement;
  expect(within(panel).getByText(/Edit the line to 900.00/)).toBeVisible();
  expect(within(panel).getByRole("link", { name: "Open in the environment" })).toHaveAttribute(
    "href",
    "https://staging.numo9.ca/sales/invoices",
  );
  const create = within(panel).getByRole("link", { name: "Create defect for D-03b-AC1" });
  expect(create.getAttribute("href")).toContain("row_ref=D-03b-AC1");

  await user.type(within(panel).getByLabelText("Paste a screenshot or text"), "AR −113.00");
  await user.click(within(panel).getByRole("button", { name: "Add text" }));
  await waitFor(() => expect(within(panel).getByText("AR −113.00")).toBeVisible());
  const evidenceCall = calls.find((c) => c.url.endsWith("/rows/row-1/evidence"));
  expect(evidenceCall?.body).toEqual({ text: "AR −113.00" });

  const file = new File(["%PDF-1.4"], "invoice-101-1.pdf", { type: "application/pdf" });
  await user.upload(within(panel).getByLabelText(/Upload a file/), file);
  await waitFor(() =>
    expect(
      calls.filter((c) => c.url.endsWith("/evidence") && c.body instanceof FormData),
    ).toHaveLength(1),
  );

  await user.click(within(panel).getByRole("button", { name: "Pass" }));
  await waitFor(() =>
    expect(calls.find((c) => c.method === "PATCH")?.body).toMatchObject({ status: "passed" }),
  );
  expect(await screen.findByText(/Passed by Rana Tester/)).toBeVisible();
});

test("a pasted screenshot is uploaded as a file named after the row", async () => {
  const user = userEvent.setup();
  renderWithIntl(<UatScreen />);
  await user.click(await screen.findByRole("button", { name: "Open D-03b-AC1" }));
  const box = screen.getByLabelText("Paste a screenshot or text");
  const image = new File(["png"], "image.png", { type: "image/png" });
  fireEvent.paste(box, { clipboardData: { files: [image], getData: () => "" } });
  await waitFor(() => {
    const upload = calls.find((c) => c.body instanceof FormData);
    expect((upload?.body as FormData | undefined)?.get("file")).toBeTruthy();
  });
  const upload = calls.find((c) => c.body instanceof FormData)?.body as FormData;
  expect((upload.get("file") as File).name).toMatch(/^D-03b-AC1-.*\.png$/);
});

test("rows show their linked CI run (evidence pull, T-02-T28)", async () => {
  const user = userEvent.setup();
  renderWithIntl(<UatScreen />);
  expect(await screen.findByText("CI green")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Open gap-27" }));
  const panel = document.querySelector('[data-row-panel="gap-27"]') as HTMLElement;
  expect(within(panel).getByText(/1 passed · 0 failed · 0 skipped — commit abc1234/)).toBeVisible();
  expect(within(panel).getByRole("link", { name: "Open the CI run" })).toHaveAttribute(
    "href",
    "https://github.com/obadahpip/numo9/actions/runs/4242",
  );
  await user.click(screen.getByRole("button", { name: "Open D-03b-AC1" }));
  expect(screen.getByText("No automated test is linked to this row yet.")).toBeVisible();
});
