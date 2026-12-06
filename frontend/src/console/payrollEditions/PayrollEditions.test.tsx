import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { resetCsrfToken } from "@/auth/client";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { EditionDetail, EditionDiff, RowProblem } from "./api";
import { EditionDetailScreen } from "./EditionDetailScreen";
import { EditionsScreen } from "./EditionsScreen";

/**
 * N-12-T14 — console CRA payroll tables: upload (drop zone / picker) → row-level validation report
 * (unreadable file: parse errors, nothing stored; semantic problems: a draft with its report) →
 * edition review with the diff viewer (changed values only, change named in text) → activate
 * dialog with the effective date; two-person rule; whole flow well under 2 minutes.
 */
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: push }) }));

const ID = "7d4c1f0e-1111-4a2b-9c3d-0123456789ab";

function edition(overrides: Partial<EditionDetail> = {}): EditionDetail {
  return {
    id: ID,
    name: "T4127 July 2026",
    tax_year: 2026,
    effective_from: "2026-07-01",
    effective_until: null,
    status: "validated",
    status_label: "Validated",
    source_name: "t4127-2026-07.xlsx",
    source_format: "xlsx",
    checksum: "abc",
    confirmed: false,
    uploaded_by: { name: "Alex Platform", email: "alex@numo9.ca" },
    uploaded_at: "2026-06-20T14:00:00Z",
    validated_at: "2026-06-20T14:00:01Z",
    activated_by: null,
    activated_at: null,
    superseded_at: null,
    problems: 0,
    can_activate: true,
    uploaded_by_you: false,
    metadata: { source: "CRA T4127 (122nd edition)", notes: "July indexation" },
    validation_report: [],
    figures: { federalbracket: 5 },
    ...overrides,
  };
}

const diff: EditionDiff = {
  edition: edition(),
  previous: {
    id: "jan",
    name: "T4127 January 2026",
    tax_year: 2026,
    effective_from: "2026-01-01",
    effective_until: null,
    status: "active",
    status_label: "Active",
  },
  changes: [
    { section: "misc", key: "cea", field: "value", old: "1501", new: "1600", change: "changed" },
  ],
  counts: { changed: 1, added: 0, removed: 0 },
};

const parseErrors: RowProblem[] = [
  {
    sheet: "federal",
    row: 3,
    field: "rate",
    message: "Enter the rate as a fraction, e.g. 0.205 for 20.5 %.",
    code: "payroll.parse.rate",
  },
];

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve(options: { upload?: "parse" | "draft" | "ok"; detail?: EditionDetail } = {}) {
  const calls: Call[] = [];
  let current = options.detail ?? edition();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      const raw = init?.body;
      const body = typeof raw === "string" ? JSON.parse(raw) : raw;
      calls.push({ url, method, body });
      const json = (data: unknown, status = 200) =>
        new Response(status === 204 ? null : JSON.stringify(data), {
          status,
          headers: { "Content-Type": "application/json" },
        });
      if (url.includes("auth/csrf")) return json({ csrfToken: "t" });
      if (url.endsWith("/platform/payroll-editions") && method === "POST") {
        if (options.upload === "parse") {
          return json(
            {
              file: ["The file couldn't be read as an edition template: fix the rows listed."],
              code: "payroll.edition.parse",
              errors: parseErrors,
            },
            400,
          );
        }
        if (options.upload === "draft") {
          return json(
            edition({
              status: "draft",
              status_label: "Draft",
              problems: 1,
              can_activate: false,
              validation_report: [
                {
                  sheet: "statutory",
                  row: 5,
                  field: "value",
                  message: "CPP max_contribution should be 4,230.45, not 4,230.47.",
                  code: "payroll.validate.maximum",
                },
              ],
            }),
            201,
          );
        }
        return json(edition({ uploaded_by_you: true, can_activate: false }), 201);
      }
      if (url.endsWith("/platform/payroll-editions")) {
        return json({
          editions: [
            edition(),
            edition({
              id: "jan",
              name: "T4127 January 2026",
              status: "active",
              status_label: "Active",
              effective_from: "2026-01-01",
              confirmed: true,
              uploaded_by: null,
            }),
          ],
        });
      }
      if (url.endsWith("/diff")) return json(diff);
      if (url.endsWith("/activate")) {
        current = edition({
          status: "active",
          status_label: "Active",
          activated_by: { name: "Blair Platform", email: "blair@numo9.ca" },
          activated_at: "2026-06-21T10:00:00Z",
          can_activate: false,
          superseded: [diff.previous!],
        });
        return json(current);
      }
      if (url.endsWith("/validate")) return json(current);
      if (method === "DELETE") return json(null, 204);
      if (url.includes("/platform/payroll-editions/")) return json(current);
      return json({}, 404);
    }),
  );
  return calls;
}

beforeEach(() => resetCsrfToken());
afterEach(() => {
  vi.unstubAllGlobals();
  push.mockReset();
});

it("lists the editions with status chips and periods in force", async () => {
  serve();
  const { container } = renderWithIntl(<EditionsScreen canManage />);
  const row = await screen.findByRole("row", { name: /T4127 January 2026/ });
  expect(within(row).getByText("Active")).toBeInTheDocument();
  expect(within(row).getByText("From January 1, 2026")).toBeInTheDocument();
  expect(within(row).getByText("the system (fixture load)")).toBeInTheDocument();
  const july = screen.getByRole("row", { name: /T4127 July 2026/ });
  expect(within(july).getByText("Not yet — planned from July 1, 2026")).toBeInTheDocument();
  expect(within(july).getByText("Figures not confirmed")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Download the template (XLSX)" })).toHaveAttribute(
    "href",
    "/api/v1/platform/payroll-editions/template?kind=xlsx",
  );
  await expectNoAxeViolations(container);
});

it("an unreadable file shows the row-level report and stores nothing", async () => {
  const calls = serve({ upload: "parse" });
  renderWithIntl(<EditionsScreen canManage />);
  await screen.findByRole("row", { name: /T4127 January 2026/ });
  await userEvent.upload(
    screen.getByLabelText("Choose a file"),
    new File(["x"], "edition.xlsx", { type: "application/octet-stream" }),
  );
  expect(await screen.findByText(/couldn't be read as an edition template/)).toBeInTheDocument();
  const report = screen.getByRole("region", { name: "Validation report" });
  expect(within(report).getByText("1 problem to fix")).toBeInTheDocument();
  const line = within(report).getAllByRole("row")[1]!;
  expect(within(line).getByText("federal")).toBeInTheDocument();
  expect(within(line).getByText("3")).toBeInTheDocument();
  expect(within(line).getByText("rate")).toBeInTheDocument();
  expect(within(line).getByText(/fraction/)).toBeInTheDocument();
  const upload = calls.find((c) => c.method === "POST" && c.url.endsWith("/payroll-editions"));
  expect(upload?.body).toBeInstanceOf(FormData);
});

it("a file with problems becomes a draft with its report", async () => {
  serve({ upload: "draft" });
  renderWithIntl(<EditionsScreen canManage />);
  await screen.findByRole("row", { name: /T4127 January 2026/ });
  await userEvent.upload(screen.getByLabelText("Choose a file"), new File(["{}"], "e.json"));
  expect(await screen.findByText(/saved as a draft with 1 problem/)).toBeInTheDocument();
  expect(screen.getByText(/should be 4,230.45/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Open T4127 July 2026" })).toHaveAttribute(
    "href",
    `/console/payroll-editions/${ID}`,
  );
});

it("support (no manage permission) sees the list without the upload", async () => {
  serve();
  renderWithIntl(<EditionsScreen canManage={false} />);
  await screen.findByRole("row", { name: /T4127 January 2026/ });
  expect(screen.queryByText("Drop the filled template here")).not.toBeInTheDocument();
});

it("review: diff viewer and activation from an effective date, in well under 2 minutes", async () => {
  const started = performance.now();
  const calls = serve();
  const { container } = renderWithIntl(<EditionDetailScreen id={ID} canManage />);
  expect(await screen.findByRole("heading", { name: "T4127 July 2026" })).toBeInTheDocument();
  expect(screen.getByText("CRA T4127 (122nd edition)")).toBeInTheDocument();
  expect(screen.getByText("No problems: every check passed.")).toBeInTheDocument();
  const viewer = screen.getByRole("region", { name: "Changes" });
  expect(
    within(viewer).getByText("Compared with T4127 January 2026, the edition in force before it."),
  ).toBeInTheDocument();
  expect(within(viewer).getByText("1 value changed · 0 added · 0 removed")).toBeInTheDocument();
  const changed = within(viewer).getAllByRole("row")[1]!;
  expect(changed).toHaveAttribute("data-change", "changed");
  expect(within(changed).getByText("Federal figures")).toBeInTheDocument();
  expect(within(changed).getByText("1501").tagName).toBe("DEL");
  expect(within(changed).getByText("1600")).toBeInTheDocument();
  expect(within(changed).getByText("Changed")).toBeInTheDocument();
  await expectNoAxeViolations(container);

  await userEvent.click(screen.getByRole("button", { name: "Activate…" }));
  const dialog = await screen.findByRole("dialog", { name: "Activate T4127 July 2026" });
  expect(
    within(dialog).getByText("T4127 January 2026 stays in force for pay dates before this day."),
  ).toBeInTheDocument();
  const date = within(dialog).getByLabelText("Effective date");
  expect(date).toHaveValue("2026-07-01");
  await userEvent.clear(date);
  await userEvent.type(date, "2026-07-02");
  await userEvent.click(within(dialog).getByRole("button", { name: "Activate from July 2, 2026" }));
  expect(await screen.findByText(/T4127 July 2026 is active from/)).toBeInTheDocument();
  const activation = calls.find((c) => c.url.endsWith("/activate"));
  expect(activation?.method).toBe("POST");
  expect(activation?.body).toEqual({ effective_from: "2026-07-02" });
  await waitFor(() => expect(screen.getAllByText("Active").length).toBeGreaterThan(0));
  expect(performance.now() - started).toBeLessThan(120_000);
});

it("the uploader can't activate: the button is off and the note says why", async () => {
  serve({ detail: edition({ uploaded_by_you: true, can_activate: false }) });
  renderWithIntl(<EditionDetailScreen id={ID} canManage />);
  expect(await screen.findByRole("button", { name: "Activate…" })).toBeDisabled();
  expect(screen.getByText(/You uploaded this edition/)).toBeInTheDocument();
});

it("a draft shows its report, validates again and can be deleted", async () => {
  const draft = edition({
    status: "draft",
    status_label: "Draft",
    problems: 1,
    can_activate: false,
    validation_report: [
      {
        sheet: "statutory",
        row: null,
        field: "code",
        message: "QPIP max_employer is missing.",
        code: "payroll.validate.required",
      },
    ],
  });
  const calls = serve({ detail: draft });
  renderWithIntl(<EditionDetailScreen id={ID} canManage />);
  expect(await screen.findByText("QPIP max_employer is missing.")).toBeInTheDocument();
  expect(screen.getByText("Whole sheet")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Activate…" })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Validate again" }));
  expect(await screen.findByText("Validated again: Draft.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Delete draft" }));
  const dialog = await screen.findByRole("dialog", { name: "Delete T4127 July 2026?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Delete draft" }));
  await waitFor(() => expect(push).toHaveBeenCalledWith("/console/payroll-editions"));
  expect(calls.some((c) => c.method === "DELETE")).toBe(true);
});

it("an unknown edition shows the not-found panel", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify({ detail: "Not found." }), { status: 404 })),
  );
  renderWithIntl(<EditionDetailScreen id={ID} canManage />);
  expect(await screen.findByText("We can't find that edition")).toBeInTheDocument();
});
