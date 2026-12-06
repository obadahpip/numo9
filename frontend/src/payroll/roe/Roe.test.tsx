import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { prefill, reference, ROE_ID, roeDetail, roeList, validation, WORKER_ID } from "./fixtures";
import { RoeFormScreen } from "./RoeFormScreen";
import { RoeListScreen } from "./RoeListScreen";
import { RoeNewScreen } from "./RoeNewScreen";
import { roeUrl } from "./roeApi";

/**
 * N-09-T09 — ROE form UI: list (status chips, validation, bulk export of complete ROEs, start an
 * ROE for a terminated employee — the offboarding entry point), the new-ROE form prefilled block
 * by block with where each block came from, the ROE form with a validation chip per section and
 * the block messages, save (blocks + 15C + 17/19 lines), mark ready, record the submission, the
 * export disabled with its reason; axe.
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve(
  handler: (url: string, method: string, body: unknown) => { status?: number; body: unknown },
) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body: unknown = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        return handler(url, method, body);
      }),
    ),
  );
  return calls;
}

const WORKERS = {
  count: 1,
  next_offset: null,
  counts: { employee: 1, contractor: 0 },
  results: [
    {
      id: WORKER_ID,
      display_name: "Maya Chen",
      termination_date: "2026-11-13",
    },
  ],
};

it("list: status chips, validation, bulk export of complete ROEs, start an ROE for an employee", async () => {
  serve((url) => (url.includes("/people/workers") ? { body: WORKERS } : { body: roeList() }));
  const { container } = renderWithIntl(<RoeListScreen org="org-1" />);
  await screen.findByRole("heading", { name: "Records of Employment" });
  const rows = within(screen.getByRole("table")).getAllByRole("row");
  expect(rows).toHaveLength(3);
  const [, maya, omar] = rows as [HTMLElement, HTMLElement, HTMLElement];
  expect(within(maya).getByRole("link", { name: "Maya Chen" })).toHaveAttribute(
    "href",
    `/o/org-1/payroll/roe/${ROE_ID}`,
  );
  expect(within(maya).getByText("Draft")).toBeInTheDocument();
  expect(within(maya).getByText("1 to fix")).toBeInTheDocument();
  expect(within(maya).queryByRole("checkbox")).toBeNull(); // incomplete: not exportable
  expect(within(omar).getByText("Submitted")).toBeInTheDocument();
  expect(within(omar).getByText("W12345678")).toBeInTheDocument();
  await userEvent.click(
    within(omar).getByRole("checkbox", { name: "Select Omar Haddad for export" }),
  );
  expect(screen.getByRole("link", { name: "Export selected for ROE Web" })).toHaveAttribute(
    "href",
    roeUrl("org-1", "export.xml?ids=9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b"),
  );
  await userEvent.selectOptions(await screen.findByLabelText("Employee"), WORKER_ID);
  expect(screen.getByRole("link", { name: "Start ROE" })).toHaveAttribute(
    "href",
    `/o/org-1/payroll/roe/new?worker=${WORKER_ID}`,
  );
  await expectNoAxeViolations(container);
});

it("new ROE: blocks prefilled with their source, reason chosen, draft created", async () => {
  const calls = serve((url, method) => {
    if (url.includes("/prefill")) return { body: prefill() };
    if (url.endsWith("/reference")) return { body: reference() };
    if (method === "POST") return { status: 201, body: roeDetail() };
    return { body: {} };
  });
  const { container } = renderWithIntl(<RoeNewScreen org="org-1" worker={WORKER_ID} />);
  await screen.findByRole("heading", { name: "New Record of Employment — Maya Chen" });
  expect(screen.getByLabelText("Occupation (block 13)")).toHaveValue("Warehouse associate");
  expect(screen.getByText("Prefilled from the employee's position")).toBeInTheDocument();
  expect(screen.getByText("Prefilled from the pay schedule")).toBeInTheDocument();
  expect(screen.getByText(/aren't filled from pay runs yet/)).toBeInTheDocument();
  const create = screen.getByRole("button", { name: "Create ROE" });
  expect(create).toBeDisabled();
  await userEvent.selectOptions(screen.getByLabelText("Reason for issuing (block 16)"), "A00");
  const end = screen.getByLabelText("Final pay period ending date (block 12)");
  await userEvent.clear(end);
  await userEvent.type(end, "2026-11-20");
  await userEvent.click(create);
  await screen.findByText("ROE created.");
  expect(screen.getByRole("link", { name: "Open the ROE" })).toHaveAttribute(
    "href",
    `/o/org-1/payroll/roe/${ROE_ID}`,
  );
  const post = calls.find((c) => c.method === "POST");
  expect(post?.body).toMatchObject({
    worker: WORKER_ID,
    reason: "A00",
    pay_period_type: "B",
    final_pay_period_end: "2026-11-20",
    occupation: "Warehouse associate",
    recall_code: "U",
  });
  await expectNoAxeViolations(container);
});

it("ROE form: validation chips per section, block messages, save with 15C, export disabled with its reason", async () => {
  const saved = roeDetail({
    validation: validation(),
    errors: 0,
    warnings: 0,
    pay_periods: [{ period_number: 1, amount: "2000.00" }],
    fields: { ...roeDetail().fields, insurable_earnings: "2000.00" },
  });
  const calls = serve((url, method) => {
    if (url.endsWith("/reference")) return { body: reference() };
    if (method === "GET") return { body: roeDetail() };
    return { body: saved };
  });
  const { container } = renderWithIntl(<RoeFormScreen org="org-1" id={ROE_ID} />);
  await screen.findByRole("heading", { name: "Record of Employment — Maya Chen" });
  expect(screen.getByText("Fix before continuing: 1 problem")).toBeInTheDocument();
  const insurable = container.querySelector('[data-section="insurable"]') as HTMLElement;
  expect(within(insurable).getByText("Fix")).toBeInTheDocument();
  expect(
    within(insurable).getByText(/Enter the insurable earnings of pay period 1/),
  ).toBeInTheDocument();
  expect(within(insurable).getByText("Block 15C")).toBeInTheDocument();
  const employee = container.querySelector('[data-section="employee"]') as HTMLElement;
  expect(within(employee).getByText("Review")).toBeInTheDocument();
  expect(within(employee).getByText("*** *** 286")).toBeInTheDocument();
  const employer = container.querySelector('[data-section="employer"]') as HTMLElement;
  expect(within(employer).getByText("Complete")).toBeInTheDocument();
  expect(within(employer).getByText("123456782 RP 0001")).toBeInTheDocument();
  const exportButton = screen.getByRole("button", { name: "Export for ROE Web (XML)" });
  expect(exportButton).toBeDisabled();
  expect(exportButton).toHaveAccessibleDescription("Fix the problems listed before exporting.");
  await expectNoAxeViolations(container);

  await userEvent.click(within(insurable).getByRole("button", { name: "Add pay period" }));
  const amount = within(insurable).getByLabelText("Amount of pay period 1");
  await userEvent.clear(amount);
  await userEvent.type(amount, "2000.00");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await screen.findByText("Saved. The validation below is up to date.");
  const writes = calls.filter((c) => c.method !== "GET");
  expect(writes.map((c) => [c.method, c.url.split("/").pop()])).toEqual([
    ["PATCH", ROE_ID],
    ["PUT", "pay-periods"],
    ["PUT", "payments"],
  ]);
  expect(writes[1]?.body).toEqual({ pay_periods: [{ period_number: 1, amount: "2000.00" }] });
  expect(screen.getByText(/Every block passes validation/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Export for ROE Web (XML)" })).toHaveAttribute(
    "href",
    roeUrl("org-1", `${ROE_ID}/export.xml`),
  );
  expect(screen.getByRole("link", { name: "Download summary (PDF)" })).toHaveAttribute(
    "href",
    roeUrl("org-1", `${ROE_ID}/summary.pdf`),
  );
});

it("ROE form: mark ready, record the submission with the serial number", async () => {
  const ready = roeDetail({
    status: "ready",
    validation: validation(),
    errors: 0,
    warnings: 0,
    can: { ...roeDetail().can, edit: false, ready: false, draft: true, submit: true },
  });
  const submitted = roeDetail({
    status: "submitted",
    serial_number: "W12345678",
    validation: validation(),
    can: { ...ready.can, draft: false, submit: false, amend: true },
  });
  let current = roeDetail({ validation: validation(), errors: 0, warnings: 0 });
  const calls = serve((url) => {
    if (url.endsWith("/reference")) return { body: reference() };
    if (url.endsWith("/ready")) current = ready;
    if (url.endsWith("/submit")) current = submitted;
    return { body: current };
  });
  renderWithIntl(<RoeFormScreen org="org-1" id={ROE_ID} />);
  await screen.findByRole("heading", { name: "Record of Employment — Maya Chen" });
  await userEvent.click(screen.getByRole("button", { name: "Mark ready" }));
  await screen.findByText(/Marked ready/);
  expect(screen.getByText("Ready")).toBeInTheDocument();
  expect(screen.getByText(/can't be changed now/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Record submission…" }));
  const dialog = await screen.findByRole("dialog", { name: "Record the ROE Web submission" });
  await userEvent.type(within(dialog).getByLabelText("Serial number"), "w12345678");
  await userEvent.click(within(dialog).getByRole("button", { name: "Record submission" }));
  await screen.findByText("Submission recorded with serial number W12345678.");
  await waitFor(() =>
    expect(calls.find((c) => c.url.endsWith("/submit"))?.body).toEqual({
      serial_number: "w12345678",
    }),
  );
  expect(screen.getByRole("button", { name: "Start amended ROE" })).toBeInTheDocument();
});
