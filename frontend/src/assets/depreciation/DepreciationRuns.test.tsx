import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { GATED } from "@/sales/credit-notes/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { DepreciationRuns } from "./DepreciationRuns";
import { LOCKED, ORG, PREVIEW, run, runList } from "./fixtures";

/**
 * I-02-T12 — the run wizard: period → preview (totals by type, per-asset grid, catch-up badge) →
 * Post (one click, success links the journal); the GL lock refusal shown with the API's message;
 * the history with "Roll back…" on the latest run only and a required reason; the auto-run switch;
 * the gated panel on a 402.
 */
afterEach(() => vi.unstubAllGlobals());

type Handler = (url: URL, init?: RequestInit) => { status?: number; body: unknown } | undefined;

function serve(handler?: Handler) {
  const calls: { url: URL; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
        return handler?.(url, init) ?? { body: runList() };
      }),
    ),
  );
  return calls;
}

it("previews, posts once and links the journal", async () => {
  const user = userEvent.setup();
  let posted = false;
  const calls = serve((url, init) => {
    if (url.pathname.endsWith("/preview")) return { body: PREVIEW };
    if (url.pathname.endsWith("/post")) {
      posted = true;
      return {
        status: 201,
        body: run({
          id: "r2",
          period_end: "2026-11-30",
          journal: { id: "j-419", number: "JNL-0419", date: "2026-11-30" },
          total: "1261.91",
        }),
      };
    }
    if (posted && init?.method !== "POST") {
      const last = run({
        id: "r2",
        period_end: "2026-11-30",
        journal: { id: "j-419", number: "JNL-0419", date: "2026-11-30" },
      });
      return { body: runList({ results: [last, run({ can_roll_back: false })], last_run: last }) };
    }
    return undefined;
  });
  const { container } = renderWithIntl(<DepreciationRuns org={ORG} />);
  expect(await screen.findByText("Last run: 31 Oct 2026 · JNL-0412")).toBeInTheDocument();
  expect(screen.getByLabelText("Run depreciation to")).toHaveValue("2026-11-30");
  await user.click(screen.getByRole("button", { name: "Preview" }));
  expect(
    await screen.findByRole("heading", { name: /Preview to 30 Nov 2026 · 2 assets/ }),
  ).toBeInTheDocument();
  const byType = screen.getByTestId("dep-by-type");
  expect(within(byType).getByText("Furniture and fixtures")).toBeInTheDocument();
  expect(within(byType).getByText("6500 / 1641")).toBeInTheDocument();
  expect(screen.getByTestId("dep-total")).toHaveTextContent("$1,261.91");
  expect(screen.getAllByText("Catch-up")).toHaveLength(2);
  expect(screen.getByRole("grid", { name: "Charge per asset" })).toBeInTheDocument();
  await expectNoAxeViolations(container);
  await user.click(screen.getByRole("button", { name: "Post $1,261.91" }));
  expect(await screen.findByRole("status")).toHaveTextContent("✓ Posted JNL-0419 — $1,261.91");
  expect(screen.getByRole("link", { name: "View journal" })).toHaveAttribute(
    "href",
    "/o/maple/accounting/journals/j-419",
  );
  expect(calls.filter((c) => c.url.pathname.endsWith("/post"))).toHaveLength(1);
  expect(calls.find((c) => c.url.pathname.endsWith("/post"))?.body).toEqual({
    period_end: "2026-11-30",
  });
  await waitFor(() =>
    expect(screen.getByTestId("dep-last-run")).toHaveTextContent("30 Nov 2026 · JNL-0419"),
  );
});

it("shows the GL lock refusal with its message and posts nothing", async () => {
  const user = userEvent.setup();
  const calls = serve((url) =>
    url.pathname.endsWith("/preview") ? { status: 409, body: LOCKED } : undefined,
  );
  renderWithIntl(<DepreciationRuns org={ORG} />);
  const field = await screen.findByLabelText("Run depreciation to");
  await user.clear(field);
  await user.type(field, "2026-06-30");
  await user.click(screen.getByRole("button", { name: "Preview" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("✕ GL locked to 30 Jun 2026");
  expect(calls.some((c) => c.url.pathname.endsWith("/post"))).toBe(false);
});

it("rolls back the latest run only, with a reason", async () => {
  const user = userEvent.setup();
  const calls = serve((url) => {
    if (url.pathname.endsWith("/rollback"))
      return {
        body: run({
          status: "rolled_back",
          reversal_journal: { id: "j-420", number: "JNL-0420", date: "2026-10-31" },
          can_roll_back: false,
        }),
      };
    return {
      body: runList({
        results: [run(), run({ id: "older", period_end: "2026-09-30", can_roll_back: false })],
      }),
    };
  });
  renderWithIntl(<DepreciationRuns org={ORG} />);
  const history = await screen.findByTestId("dep-history");
  const buttons = within(history).getAllByRole("button", { name: "Roll back…" });
  expect(buttons).toHaveLength(1);
  await user.click(buttons[0]!);
  const dialog = await screen.findByRole("dialog", { name: "Roll back the 31 Oct 2026 run?" });
  const confirm = within(dialog).getByRole("button", { name: "Roll back run" });
  expect(confirm).toBeDisabled();
  await user.type(within(dialog).getByLabelText("Reason (required)"), "Wrong life on the desk");
  expect(confirm).toBeEnabled();
  await user.click(confirm);
  expect(await screen.findByRole("status")).toHaveTextContent(
    "The 31 Oct 2026 run is rolled back (JNL-0420).",
  );
  expect(calls.find((c) => c.url.pathname.endsWith("/rollback"))?.body).toEqual({
    reason: "Wrong life on the desk",
  });
});

it("turns the monthly auto-run on", async () => {
  const user = userEvent.setup();
  const calls = serve((url, init) =>
    url.pathname.endsWith("/settings") && init?.method === "PATCH"
      ? { body: { auto_run: true } }
      : { body: runList({ results: [], last_run: null }) },
  );
  renderWithIntl(<DepreciationRuns org={ORG} />);
  expect(await screen.findByText("No run yet")).toBeInTheDocument();
  expect(screen.getByText("No depreciation run has been posted yet.")).toBeInTheDocument();
  const toggle = screen.getByRole("switch", {
    name: "Post last month's run automatically each month",
  });
  expect(toggle).not.toBeChecked();
  await user.click(toggle);
  await waitFor(() => expect(toggle).toBeChecked());
  expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ auto_run: true });
});

it("shows the gated panel without Accounting", async () => {
  serve(() => ({ status: 402, body: GATED }));
  renderWithIntl(<DepreciationRuns org={ORG} />);
  expect(
    await screen.findByRole("heading", { name: "Accounting isn't in this organisation's package" }),
  ).toBeInTheDocument();
});
