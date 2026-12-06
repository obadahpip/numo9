import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Link from "next/link";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import { ORG, TEST_SIN, WORKER_ID, worker } from "./fixtures";
import { WorkerProfile, changedFields } from "./WorkerProfile";

/**
 * M-01-T12 — the employee profile: nine tabs navigable with Alt+1..9 (and arrows), stub tabs
 * naming N-02 / N-03, overview fields with the masked SIN (never the number), province history
 * and a province move, Save with only the changed fields (Ctrl+S), field errors, Discard, the
 * unsaved-changes guard, status actions incl. Terminate with a date, read-only.
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  method: string;
  url: string;
  body: unknown;
}

function serve(handler?: (call: Call) => { status?: number; body: unknown } | undefined) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const call = {
          method: init?.method ?? "GET",
          url,
          body: init?.body ? JSON.parse(String(init.body)) : undefined,
        };
        calls.push(call);
        return handler?.(call) ?? { body: worker() };
      }),
    ),
  );
  return calls;
}

it("shows the overview with the masked SIN and the province history", async () => {
  serve();
  const { container } = renderWithIntl(<WorkerProfile org={ORG} id={WORKER_ID} />);
  expect(await screen.findByRole("heading", { name: "Maya Chen", level: 1 })).toBeInTheDocument();
  expect(screen.getByText(/E-0007 · Employee · Ontario · hired/)).toBeInTheDocument();
  expect(screen.getByText("*** *** 286")).toBeInTheDocument();
  expect(container.innerHTML).not.toContain(TEST_SIN);
  const history = container.querySelector("[data-province-history]") as HTMLElement;
  expect(within(history).getByText("British Columbia")).toBeInTheDocument();
  expect(within(history).getByText("current")).toBeInTheDocument();
  expect(screen.getByLabelText(/Postal code/)).toHaveValue("M5H 3T4");
  await expectNoAxeViolations();
});

it("navigates the nine tabs with Alt+1..9 and arrows; stubs name N-02 and N-03", async () => {
  serve();
  renderWithIntl(<WorkerProfile org={ORG} id={WORKER_ID} />);
  await screen.findByRole("heading", { name: "Maya Chen" });
  expect(screen.getAllByRole("tab")).toHaveLength(10); // + Onboarding (M-04-T11)
  await userEvent.keyboard("{Alt>}2{/Alt}");
  expect(screen.getByRole("tab", { name: "Job & pay" })).toHaveAttribute("aria-selected", "true");
  expect(screen.getByText(/arrive with pay runs \(N-02\)/)).toBeInTheDocument();
  await userEvent.keyboard("{Alt>}3{/Alt}");
  expect(screen.getByText(/TD1 claim amounts arrive .* \(N-03\)/)).toBeInTheDocument();
  await userEvent.keyboard("{ArrowRight}");
  expect(screen.getByRole("tab", { name: "Benefits" })).toHaveAttribute("aria-selected", "true");
  expect(screen.getByRole("tab", { name: "Benefits" })).toHaveFocus();
  await userEvent.keyboard("{Alt>}5{/Alt}");
  expect(screen.getByText("•••• 4521")).toBeInTheDocument();
  await userEvent.keyboard("{Alt>}9{/Alt}");
  expect(screen.getByRole("button", { name: "History" })).toBeInTheDocument();
  await userEvent.keyboard("{Alt>}1{/Alt}");
  expect(screen.getByRole("tabpanel")).toHaveAttribute("data-panel", "overview");
});

it("saves only the changed fields with Ctrl+S, shows field errors, discards", async () => {
  let refuse = true;
  const calls = serve((call) => {
    if (call.method === "PATCH" && refuse)
      return { status: 400, body: { postal_code: ["Enter a Canadian postal code like A1A 1A1."] } };
    if (call.method === "PATCH") return { body: worker({ city: "Ottawa" }) };
    return undefined;
  });
  renderWithIntl(<WorkerProfile org={ORG} id={WORKER_ID} />);
  await screen.findByRole("heading", { name: "Maya Chen" });
  const city = screen.getByLabelText("City");
  await userEvent.clear(city);
  await userEvent.type(city, "Ottawa");
  expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
  await userEvent.keyboard("{Control>}s{/Control}");
  await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
  expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ city: "Ottawa" });
  expect(await screen.findByText("Enter a Canadian postal code like A1A 1A1.")).toBeInTheDocument();
  refuse = false;
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByText("Saved.")).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("City"), "x");
  await userEvent.click(screen.getByRole("button", { name: "Discard" }));
  expect(screen.getByLabelText("City")).toHaveValue("Ottawa");
  expect(changedFields(worker(), { city: "Toronto", email: "maya.chen@mapleandpine.ca" })).toEqual(
    {},
  );
});

const HOME = "Home";

it("asks before leaving with unsaved changes", async () => {
  serve();
  const navigate = vi.fn();
  renderWithIntl(
    <div>
      <Link href="/o/x/home">{HOME}</Link>
      <WorkerProfile org={ORG} id={WORKER_ID} navigate={navigate} />
    </div>,
  );
  await screen.findByRole("heading", { name: "Maya Chen" });
  await userEvent.type(screen.getByLabelText("City"), "!");
  await userEvent.click(screen.getByRole("link", { name: "Home" }));
  expect(await screen.findByText("Leave without saving?")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Stay" }));
  expect(navigate).not.toHaveBeenCalled();
});

it("records a province move and runs status actions", async () => {
  const calls = serve((call) => {
    if (call.url.endsWith("/status"))
      return {
        body: worker({ status: "terminated", allowed_actions: ["rehire"] }),
      };
    return undefined;
  });
  renderWithIntl(<WorkerProfile org={ORG} id={WORKER_ID} />);
  await screen.findByRole("heading", { name: "Maya Chen" });
  await userEvent.selectOptions(screen.getByLabelText("New province"), "QC");
  await userEvent.type(screen.getByLabelText("Effective from"), "2027-01-01");
  await userEvent.click(screen.getByRole("button", { name: "Record the move" }));
  await waitFor(() =>
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
      province_of_employment: "QC",
      province_effective_from: "2027-01-01",
    }),
  );
  await userEvent.click(screen.getByRole("button", { name: "Terminate…" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.type(within(dialog).getByLabelText("Reason (optional)"), "Resigned");
  await userEvent.click(within(dialog).getByRole("button", { name: "Confirm" }));
  await waitFor(() =>
    expect(calls.find((c) => c.url.endsWith("/status"))?.body).toMatchObject({
      action: "terminate",
      reason: "Resigned",
    }),
  );
  expect(await screen.findByRole("button", { name: "Rehire…" })).toBeInTheDocument();
});

it("is read-only without hr.worker.edit", async () => {
  serve();
  renderWithIntl(<WorkerProfile org={ORG} id={WORKER_ID} canEdit={false} />);
  await screen.findByRole("heading", { name: "Maya Chen" });
  expect(screen.getByText("You can see this record but not change it.")).toBeInTheDocument();
  expect(screen.getByLabelText("City")).toBeDisabled();
  expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
});
