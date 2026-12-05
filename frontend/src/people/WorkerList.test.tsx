import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import { GATED_HR, GIGI, ORG, TEST_SIN, workerPage, workerRow } from "./fixtures";
import { WorkerList, exportColumns } from "./WorkerList";

/**
 * M-01-T11 — the employee list: rows with the masked SIN and status chips in text, tabs with
 * counts, filters and search on the server, export links without SIN, loading / empty / error /
 * gated states, read-only, keyboard N.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(handler?: (url: URL) => { status?: number; body: unknown } | undefined) {
  const calls: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw) => {
        const url = new URL(raw, "http://x");
        if (url.pathname.endsWith("/views")) return { body: [] };
        calls.push(url);
        return handler?.(url) ?? { body: workerPage([workerRow(), GIGI]) };
      }),
    ),
  );
  return calls;
}

it("lists workers with the masked SIN, never the number, and status chips in words", async () => {
  serve();
  const { container } = renderWithIntl(<WorkerList org={ORG} />);
  const grid = await screen.findByRole("grid", { name: "Workers" });
  expect(await within(grid).findByText("Chen, Maya")).toBeInTheDocument();
  expect(within(grid).getByText("Okafor, Gigi")).toBeInTheDocument();
  expect(within(grid).getByText("*** *** 286")).toBeInTheDocument();
  expect(within(grid).getByText("None on file")).toBeInTheDocument();
  expect(within(grid).getByText("On leave").closest("[data-status]")).toHaveAttribute(
    "data-status",
    "on_leave",
  );
  expect(container.innerHTML).not.toContain(TEST_SIN);
  expect(screen.getByRole("link", { name: "Chen, Maya" })).toHaveAttribute(
    "href",
    `/o/${ORG}/people/employees/${workerRow().id}`,
  );
  await expectNoAxeViolations();
});

it("filters by tab, status, province and archived and searches on the server", async () => {
  const calls = serve();
  renderWithIntl(<WorkerList org={ORG} />);
  await screen.findByText("Chen, Maya");
  expect(calls.at(-1)?.searchParams.get("type")).toBe("employee");
  await userEvent.click(screen.getByRole("tab", { name: /Contractors/ }));
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("type")).toBe("contractor"));
  await userEvent.click(screen.getByRole("tab", { name: /All workers/ }));
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("type")).toBeNull());
  const chips = screen.getByRole("group", { name: "Status" });
  await userEvent.click(within(chips).getByRole("button", { name: "Active" }));
  await userEvent.click(within(chips).getByRole("button", { name: "On leave" }));
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("status")).toBe("active,on_leave"));
  await userEvent.selectOptions(screen.getByLabelText("Province"), "QC");
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("province")).toBe("QC"));
  await userEvent.click(screen.getByLabelText("Show archived workers"));
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("archived")).toBe("true"));
  await userEvent.type(screen.getByPlaceholderText("Search name or employee no."), "Chen");
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("q")).toBe("Chen"), {
    timeout: 2000,
  });
});

it("exports the visible columns without a SIN column", async () => {
  serve();
  renderWithIntl(<WorkerList org={ORG} />);
  await screen.findByText("Chen, Maya");
  const csv = new URL(
    screen.getByRole("link", { name: "Export CSV" }).getAttribute("href") ?? "",
    "http://x",
  );
  expect(csv.pathname).toBe(`/api/v1/o/${ORG}/people/workers/export`);
  expect(csv.searchParams.get("file_type")).toBe("csv");
  const columns = csv.searchParams.get("columns")?.split(",") ?? [];
  expect(columns).not.toContain("sin");
  expect(columns).toContain("employee_number");
  expect(screen.getByRole("link", { name: "Export Excel" }).getAttribute("href")).toContain(
    "file_type=xlsx",
  );
  expect(exportColumns(["sin", "name", "status"])).toEqual([
    "legal_last_name",
    "legal_first_name",
    "preferred_name",
    "status",
  ]);
  expect(screen.getByText(/SIN and bank numbers are never exported/)).toBeInTheDocument();
});

it("shows the teaching empty state with Add and Import", async () => {
  serve(() => ({ body: workerPage([]) }));
  renderWithIntl(<WorkerList org={ORG} />);
  expect(await screen.findByText("No employees yet")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Add first employee" })).toHaveAttribute(
    "href",
    `/o/${ORG}/people/employees/new`,
  );
});

it("shows the error state with retry", async () => {
  let fail = true;
  serve(() => (fail ? { status: 500, body: {} } : undefined));
  renderWithIntl(<WorkerList org={ORG} />);
  expect(await screen.findByText("The workers couldn't be loaded.")).toBeInTheDocument();
  fail = false;
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Chen, Maya")).toBeInTheDocument();
});

it("shows the locked panel when Payroll isn't in the package", async () => {
  serve(() => ({ status: 402, body: GATED_HR }));
  renderWithIntl(<WorkerList org={ORG} />);
  expect((await screen.findAllByText(/Payroll/)).length).toBeGreaterThan(0);
  expect(screen.queryByRole("grid")).not.toBeInTheDocument();
});

it("is read-only without hr.worker.edit and opens the wizard with N", async () => {
  serve();
  const navigate = vi.fn();
  const { unmount } = renderWithIntl(<WorkerList org={ORG} canEdit={false} navigate={navigate} />);
  await screen.findByText("Chen, Maya");
  expect(screen.queryByRole("link", { name: "New employee" })).not.toBeInTheDocument();
  expect(screen.getByText("You can see workers but not change them.")).toBeInTheDocument();
  await userEvent.keyboard("n");
  expect(navigate).not.toHaveBeenCalled();
  unmount();
  renderWithIntl(<WorkerList org={ORG} navigate={navigate} />);
  await screen.findByText("Chen, Maya");
  await userEvent.keyboard("n");
  expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/people/employees/new`);
});
