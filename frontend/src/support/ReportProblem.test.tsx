import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { HelpButton } from "@/help/HelpPanel";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { SupportRequest } from "./api";
import { MyRequests } from "./MyRequests";
import { DRAFT_KEY, QUEUE_KEY, ReportProblemDialog } from "./ReportProblemDialog";

/** T-05H-T06 — Report a problem dialog (draft kept, context sent, offline queue) and My requests. */
const created: SupportRequest = {
  id: "r-1",
  number: 1234,
  kind: "defect",
  impact: "wrong",
  severity: "sev-3",
  module: "",
  title: "Invoice total is wrong",
  description: "",
  status: "received",
  has_screenshot: false,
  on_github: true,
  reported_at: "2026-11-09T15:00:00Z",
  acknowledge_by: "2026-11-10T17:00:00Z",
  acknowledged_at: null,
  resolved_at: null,
  closed_at: null,
  updated_at: "2026-11-09T15:00:00Z",
};

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  localStorage.clear();
});

it("sends the report with its context and shows the number and response time", async () => {
  const posted: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.endsWith("/support/requests") && init?.method === "POST") {
          posted.push(JSON.parse(String(init.body)));
          return { status: 201, body: created };
        }
        return { body: { requests: [] } };
      }),
    ),
  );
  const { container } = renderWithIntl(<HelpButton />);
  await userEvent.click(screen.getByRole("button", { name: "Help" }));
  await userEvent.click(await screen.findByRole("button", { name: "Report a problem" }));
  await screen.findByRole("dialog", { name: "Report a problem" });
  await userEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(screen.getByText("Choose how much it affects you.")).toBeInTheDocument();
  expect(screen.getByText("Write a short summary of the problem.")).toBeInTheDocument();
  await expectNoAxeViolations(container.ownerDocument.body);

  await userEvent.click(screen.getByRole("radio", { name: /Something is wrong/ }));
  await userEvent.type(screen.getByLabelText("Summary"), "Invoice total is wrong");
  await userEvent.click(screen.getByRole("button", { name: "Send" }));

  expect(await screen.findByText("We've received your request #1234.")).toBeInTheDocument();
  expect(screen.getByText(/will respond by Tuesday, November 10 at 12:00 ET/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Follow it in My requests" })).toHaveAttribute(
    "href",
    "/help/requests",
  );
  expect(posted).toHaveLength(1);
  const body = posted[0] as { impact: string; title: string; context: Record<string, string> };
  expect(body.impact).toBe("wrong");
  expect(body.title).toBe("Invoice total is wrong");
  expect(body.context.route).toBe(window.location.pathname);
  expect(sessionStorage.getItem(DRAFT_KEY)).toBeNull();
});

it("keeps the draft when the dialog is closed and reopened", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: {} }))));
  const onOpenChange = vi.fn();
  const view = renderWithIntl(<ReportProblemDialog open onOpenChange={onOpenChange} />);
  await userEvent.type(await screen.findByLabelText("Summary"), "Pay run stuck");
  view.rerender(<ReportProblemDialog open={false} onOpenChange={onOpenChange} />);
  view.rerender(<ReportProblemDialog open onOpenChange={onOpenChange} />);
  expect(await screen.findByLabelText("Summary")).toHaveValue("Pay run stuck");
});

it("queues the request offline and sends it when back online", async () => {
  let online = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (!online) throw new TypeError("Failed to fetch");
      return serveJson(() => ({ status: 201, body: created }))(input, init);
    }),
  );
  renderWithIntl(<HelpButton />);
  await userEvent.keyboard("{Control>}{Shift>}H{/Shift}{/Control}");
  await screen.findByRole("dialog", { name: "Report a problem" });
  await userEvent.click(screen.getByRole("radio", { name: /I can't work/ }));
  await userEvent.type(screen.getByLabelText("Summary"), "Can't post");
  await userEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(await screen.findByText(/You seem to be offline/)).toBeInTheDocument();
  expect(JSON.parse(localStorage.getItem(QUEUE_KEY) ?? "[]")).toHaveLength(1);

  online = true;
  window.dispatchEvent(new Event("online"));
  await waitFor(() => expect(JSON.parse(localStorage.getItem(QUEUE_KEY) ?? "[]")).toHaveLength(0));
});

it("lists my requests with their status timeline", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson(() => ({
        body: { requests: [{ ...created, status: "in_progress" }] },
      })),
    ),
  );
  const { container } = renderWithIntl(<MyRequests />);
  expect(await screen.findByText("Invoice total is wrong")).toBeInTheDocument();
  const timeline = screen.getByRole("list", { name: "Progress of request #1234" });
  expect(timeline.querySelector('[aria-current="step"]')).toHaveTextContent("In progress");
  expect(screen.getByText("Acknowledged (done)")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("My requests says when there is nothing yet", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: { requests: [] } }))));
  renderWithIntl(<MyRequests />);
  expect(await screen.findByText("You haven't sent any request yet.")).toBeInTheDocument();
});
