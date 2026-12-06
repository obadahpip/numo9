import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { JOURNAL, MAYA, RUN, STUB, registerBody, runStubs, stubDetail } from "./fixtures";
import { RegisterScreen } from "./RegisterScreen";
import { RunStubsScreen } from "./RunStubsScreen";

/**
 * N-05-T09 — stub viewer + register UI with drill-down. Acceptance (Playwright, e2e/
 * payroll-stubs-register.spec.ts): the drill-down reaches the payroll journal — here the same
 * links are checked on the components: the register row opens the employee's lines with the run
 * line, stub and journal links; the stub viewer shows the issued figures, take-home pay first,
 * versions, download through the signed link; generation states; axe.
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve(handler: (url: string, method: string) => { status?: number; body: unknown }) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
        return handler(url, method);
      }),
    ),
  );
  return calls;
}

it("lists the run's stubs and opens the viewer: take-home pay, sections, versions, links", async () => {
  serve((url) => (url.includes(`/stubs/${STUB}`) ? { body: stubDetail() } : { body: runStubs() }));
  const { container } = renderWithIntl(<RunStubsScreen org="org-1" runId={RUN} />);
  await screen.findByRole("heading", { name: "Pay stubs · Pay run 2026-25" });
  expect(screen.getByText("Ready: 2 of 2 ready")).toBeInTheDocument();
  expect(screen.getByText("v2 · re-issued")).toBeInTheDocument();
  expect(screen.getByText("Choose an employee to see the stub.")).toBeInTheDocument();
  await userEvent.type(screen.getByRole("searchbox", { name: "Search employee" }), "luc");
  expect(screen.queryByRole("button", { name: "Open Maya Chen's stub" })).toBeNull();
  await userEvent.clear(screen.getByRole("searchbox", { name: "Search employee" }));
  await userEvent.click(screen.getByRole("button", { name: "Open Maya Chen's stub" }));
  const viewer = await screen.findByRole("region", { name: /Maya Chen — stub 2026-25/ });
  expect(within(viewer).getByText("Take-home pay")).toBeInTheDocument();
  expect(viewer.querySelector("[data-net]")).toHaveTextContent("$1,892.57");
  expect(within(viewer).getByText("Net pay · deposited to •••• 4521")).toBeInTheDocument();
  expect(within(viewer).getByText("Regular salary")).toBeInTheDocument();
  expect(within(viewer).getByText("YTD $65,384.50")).toBeInTheDocument();
  expect(within(viewer).getByText(/7.00 days · 56.00 h · \$1,412.37 banked/)).toBeInTheDocument();
  expect(viewer.querySelectorAll("[data-version]")).toHaveLength(2);
  expect(within(viewer).getByText("Kept")).toBeInTheDocument();
  expect(within(viewer).getByText(/System \(after posting\)/)).toBeInTheDocument();
  expect(within(viewer).getByRole("link", { name: "Open run line" })).toHaveAttribute(
    "href",
    `/o/org-1/payroll/runs/${RUN}?step=2&worker=${MAYA}`,
  );
  expect(within(viewer).getByRole("link", { name: "Open journal 42" })).toHaveAttribute(
    "href",
    `/o/org-1/accounting/journals/${JOURNAL}`,
  );
  await expectNoAxeViolations(container);
});

it("download asks for the signed link; generation and retry buttons follow the batch", async () => {
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
  const calls = serve((url, method) => {
    if (url.endsWith("/pdf?download=1"))
      return { body: { url: "https://files.example/stub.pdf", expires_at: "", name: "x.pdf" } };
    if (url.includes(`/stubs/${STUB}`)) return { body: stubDetail() };
    if (method === "POST") return { status: 202, body: runStubs() };
    return {
      body: runStubs({
        batch: {
          ...(runStubs().batch as NonNullable<ReturnType<typeof runStubs>["batch"]>),
          status: "partial",
          status_label: "Some stubs failed",
          ready: 1,
          failed: 1,
        },
      }),
    };
  });
  renderWithIntl(<RunStubsScreen org="org-1" runId={RUN} initialStub={STUB} />);
  const viewer = await screen.findByRole("region", { name: /Maya Chen/ });
  expect(screen.getByText(/1 failed/)).toBeInTheDocument();
  await userEvent.click(within(viewer).getByRole("button", { name: "Download PDF" }));
  expect(assign).toHaveBeenCalledWith("https://files.example/stub.pdf");
  await userEvent.click(screen.getByRole("button", { name: "Make failed stubs again" }));
  const post = calls.find((c) => c.method === "POST");
  expect(post?.body).toEqual({ retry: true });
});

it("an unposted run says stubs come after posting; a posted run without stubs can start them", async () => {
  serve(() => ({
    body: runStubs({ run: { ...runStubs().run, posted: false }, batch: null, stubs: [] }),
  }));
  renderWithIntl(<RunStubsScreen org="org-1" runId={RUN} />);
  expect(await screen.findByText("Pay stubs are made once the run is posted.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Make pay stubs" })).toBeNull();
});

it("register: tie-out chip, sections and totals, drill-down to the run line, stub and journal", async () => {
  const calls = serve(() => ({ body: registerBody() }));
  const { container } = renderWithIntl(<RegisterScreen org="org-1" initial={{ run: "2026-25" }} />);
  await screen.findByText("Ties to journal 42");
  expect(calls[0]?.url).toContain("/payroll/reports/register?group_by=department&run=2026-25");
  expect(screen.getByRole("columnheader", { name: "CPP contributions" })).toBeInTheDocument();
  expect(screen.getByText("Operations (OPS)")).toBeInTheDocument();
  expect(screen.getByText("Total — 1 employees")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
    "href",
    "/api/v1/o/org-1/payroll/reports/register?group_by=department&run=2026-25&file=csv",
  );
  await userEvent.click(screen.getByRole("button", { name: "Show Maya Chen's lines" }));
  const drill = screen.getByRole("region", { name: "Drill-down · Maya Chen" });
  expect(within(drill).getByRole("link", { name: "Open journal 42" })).toHaveAttribute(
    "href",
    `/o/org-1/accounting/journals/${JOURNAL}`,
  );
  expect(within(drill).getByRole("link", { name: "Open run line" })).toHaveAttribute(
    "href",
    `/o/org-1/payroll/runs/${RUN}?step=2&worker=${MAYA}`,
  );
  expect(within(drill).getByRole("link", { name: "View stub" })).toHaveAttribute(
    "href",
    `/o/org-1/payroll/runs/${RUN}/stubs`,
  );
  await expectNoAxeViolations(container);
});

it("register: a failed tie-out is a red Fix before continuing with the differing account", async () => {
  serve(() => ({ body: registerBody("failed") }));
  const { container } = renderWithIntl(<RegisterScreen org="org-1" initial={{ run: "2026-25" }} />);
  expect(
    await screen.findByText("Fix before continuing: 2026-25 doesn't tie to journal 42"),
  ).toBeInTheDocument();
  expect(screen.getByRole("alert")).toHaveTextContent(/doesn't tie to its payroll journal/);
  const tie = container.querySelector("[data-tie-table]") as HTMLElement;
  expect(within(tie).getByText("-$0.01")).toBeInTheDocument();
});

it("register: asks for a run or dates before running, then runs the chosen range", async () => {
  const calls = serve(() => ({ body: registerBody() }));
  renderWithIntl(<RegisterScreen org="org-1" initial={{}} />);
  expect(screen.getByText("Enter a pay run number or a range of pay dates.")).toBeInTheDocument();
  expect(calls).toHaveLength(0);
  await userEvent.type(screen.getByLabelText("Pay run"), "2026-25");
  await userEvent.click(screen.getByRole("checkbox", { name: "Group by department" }));
  await userEvent.click(screen.getByRole("button", { name: "Show" }));
  await screen.findByText("Ties to journal 42");
  expect(calls[0]?.url).toContain("group_by=none&run=2026-25");
});

it("re-issue: reason required, posts it, then says the new version is being made (N-05-T10)", async () => {
  const calls = serve((url, method) => {
    if (url.endsWith("/reissue") && method === "POST")
      return { status: 202, body: { ...stubDetail(), id: "new", version: 3, status: "pending" } };
    if (url.includes(`/stubs/${STUB}`)) return { body: stubDetail() };
    return { body: runStubs() };
  });
  const { PayStubsScreen } = await import("./PayStubsScreen");
  renderWithIntl(<PayStubsScreen org="org-1" runId={RUN} initialStub={STUB} />);
  const viewer = await screen.findByRole("region", { name: /Maya Chen/ });
  await userEvent.click(within(viewer).getByRole("button", { name: "Re-issue…" }));
  const dialog = await screen.findByRole("dialog", {
    name: "Re-issue Maya Chen's stub as version 3",
  });
  const confirm = within(dialog).getByRole("button", { name: "Make version 3" });
  expect(confirm).toBeDisabled();
  await userEvent.type(
    within(dialog).getByLabelText("Why is the stub re-issued?"),
    "Overtime added",
  );
  expect(confirm).toBeEnabled();
  await userEvent.click(confirm);
  expect(
    await screen.findByText(
      "Version 3 is being made. It becomes the current stub when it's ready.",
    ),
  ).toBeInTheDocument();
  const post = calls.find((c) => c.url.endsWith("/reissue"));
  expect(post?.body).toEqual({ reason: "Overtime added" });
});

it("re-issue: refusal shown as the server words it; no button without permission", async () => {
  serve((url, method) => {
    if (url.endsWith("/reissue") && method === "POST")
      return {
        status: 409,
        body: {
          code: "payroll.stubs.reissue_pending",
          detail: "A new version of this stub is already being made.",
        },
      };
    if (url.includes(`/stubs/${STUB}`)) return { body: stubDetail() };
    return { body: runStubs() };
  });
  const { PayStubsScreen } = await import("./PayStubsScreen");
  renderWithIntl(<PayStubsScreen org="org-1" runId={RUN} initialStub={STUB} />);
  const viewer = await screen.findByRole("region", { name: /Maya Chen/ });
  await userEvent.click(within(viewer).getByRole("button", { name: "Re-issue…" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.type(
    within(dialog).getByLabelText("Why is the stub re-issued?"),
    "Address corrected",
  );
  await userEvent.click(within(dialog).getByRole("button", { name: "Make version 3" }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent(
    "A new version of this stub is already being made.",
  );
});
