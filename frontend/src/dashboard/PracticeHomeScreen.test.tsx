import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { Dashboard, DashboardWidget } from "./api";
import { PracticeHomeScreen } from "./PracticeHomeScreen";

/**
 * V-04-T08 — practice home cards: large number, label, drill link to the pre-filtered directory;
 * zero renders "0"; a failing widget shows its own error with retry (the rest loads).
 */
const PRACTICE = "6ca1b880-64f7-4053-80e3-0c3618895553";
const widget = (over: Partial<DashboardWidget>): DashboardWidget => ({
  key: "x",
  title: "X",
  description: "",
  kind: "count",
  status: "ok",
  count: 0,
  filters: null,
  href: "",
  items: [],
  ...over,
});

const dashboard = (over: Partial<Dashboard> = {}): Dashboard => ({
  practice: { id: PRACTICE, name: "Abuodeh CPA" },
  scope: "all",
  scopes: ["mine", "all"],
  widgets: [
    widget({
      key: "trials_ending",
      title: "Trials ending in 7 days",
      count: 3,
      filters: { status: ["trial"], trial_ending: ["yes"] },
    }),
    widget({
      key: "read_only",
      title: "Read-only organisations",
      count: 0,
      filters: { status: ["read_only"] },
    }),
    widget({
      key: "missing_bn",
      title: "Organisations without a BN",
      status: "error",
      count: null,
    }),
    widget({
      key: "dormant_staff",
      title: "Dormant staff",
      count: 1,
      href: `/p/${PRACTICE}/staff`,
    }),
    widget({ key: "deadlines", title: "Deadlines in the next 30 days", kind: "list", count: 0 }),
    widget({
      key: "workload",
      title: "Workload",
      kind: "workload",
      count: 2,
      items: [
        { id: "u1", name: "Sam Patel", role: "accountant", organisations: 3, open_tasks: 0 },
        { id: "u2", name: "Ada Admin", role: "practice_admin", organisations: 0, open_tasks: 0 },
      ],
    }),
  ],
  ...over,
});

let answers: Dashboard[] = [];
const urls: string[] = [];

function serve(...bodies: Dashboard[]) {
  answers = bodies;
  urls.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      urls.push(String(input));
      const body = answers.length > 1 ? answers.shift() : answers[0];
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
}

afterEach(() => vi.unstubAllGlobals());

it("shows each card with its number and a drill link; zero renders 0", async () => {
  serve(dashboard());
  const { container } = renderWithIntl(<PracticeHomeScreen practice={PRACTICE} />);
  const trials = await screen.findByRole("region", { name: "Trials ending in 7 days" });
  expect(within(trials).getByText("3")).toBeVisible();
  expect(
    within(trials).getByRole("link", { name: "Open in directory: Trials ending in 7 days" }),
  ).toHaveAttribute("href", `/p/${PRACTICE}/directory?status=trial&trial_ending=yes`);
  const readOnly = screen.getByRole("region", { name: "Read-only organisations" });
  expect(within(readOnly).getByText("0")).toBeVisible();
  const dormant = screen.getByRole("region", { name: "Dormant staff" });
  expect(within(dormant).getByRole("link", { name: "Open staff: Dormant staff" })).toHaveAttribute(
    "href",
    `/p/${PRACTICE}/staff`,
  );
  expect(screen.getByText("No deadline in the next 30 days.")).toBeVisible();
  expect(screen.getByText("3 organisations · 0 open tasks")).toBeVisible();
  await expectNoAxeViolations(container);
});

it("a failing widget shows its error and retries alone", async () => {
  const fixed = dashboard();
  fixed.widgets = fixed.widgets.map((w) =>
    w.key === "missing_bn"
      ? { ...w, status: "ok", count: 2, filters: { bn_missing: ["yes"] } }
      : w.key === "trials_ending"
        ? { ...w, count: 99 } // the retry only takes the failed card's answer
        : w,
  );
  serve(dashboard(), fixed);
  const user = userEvent.setup();
  renderWithIntl(<PracticeHomeScreen practice={PRACTICE} />);
  const failed = await screen.findByRole("region", { name: "Organisations without a BN" });
  expect(within(failed).getByText("Couldn't load this figure.")).toBeVisible();
  expect(screen.getByRole("region", { name: "Trials ending in 7 days" })).toHaveTextContent("3");
  await user.click(
    within(failed).getByRole("button", { name: "Try again: Organisations without a BN" }),
  );
  const healed = await screen.findByRole("link", {
    name: "Open in directory: Organisations without a BN",
  });
  expect(healed).toHaveAttribute("href", `/p/${PRACTICE}/directory?bn_missing=yes`);
  expect(screen.getByRole("region", { name: "Trials ending in 7 days" })).toHaveTextContent("3");
});

it("switches between my organisations and the whole practice", async () => {
  serve(dashboard(), dashboard({ scope: "mine" }));
  const user = userEvent.setup();
  renderWithIntl(<PracticeHomeScreen practice={PRACTICE} />);
  const all = await screen.findByRole("button", { name: "All practice" });
  expect(all).toHaveAttribute("aria-pressed", "true");
  await user.click(screen.getByRole("button", { name: "My organisations" }));
  expect(await screen.findByRole("button", { name: "My organisations" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(urls.at(-1)).toContain("scope=mine");
});

it("staff with one scope see no switch", async () => {
  serve(dashboard({ scope: "mine", scopes: ["mine"] }));
  renderWithIntl(<PracticeHomeScreen practice={PRACTICE} />);
  await screen.findByRole("region", { name: "Trials ending in 7 days" });
  expect(screen.queryByRole("button", { name: "All practice" })).toBeNull();
});

it("customise: move a card up, hide one, save — the page follows (V-04-T09)", async () => {
  serve(dashboard());
  const puts: { url: string; body: unknown }[] = [];
  const base = globalThis.fetch;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as unknown;
        puts.push({ url: String(input), body });
        return new Response(JSON.stringify(body), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (String(input).includes("auth/csrf"))
        return new Response(JSON.stringify({ csrfToken: "t" }), {
          headers: { "Content-Type": "application/json" },
        });
      return base(input, init);
    }),
  );
  const user = userEvent.setup();
  renderWithIntl(<PracticeHomeScreen practice={PRACTICE} />);
  await user.click(await screen.findByRole("button", { name: "Customise dashboard" }));
  await user.click(screen.getByRole("button", { name: "Move up: Read-only organisations" }));
  await user.click(screen.getByRole("checkbox", { name: "Show Dormant staff" }));
  await user.click(screen.getByRole("button", { name: "Save layout" }));
  expect(await screen.findByText("Your dashboard layout is saved.")).toBeInTheDocument();
  expect(puts[0]?.url).toContain(`/api/v1/practice/dashboard/layout?practice=${PRACTICE}`);
  expect(puts[0]?.body).toEqual({
    order: ["read_only", "trials_ending", "missing_bn", "dormant_staff", "deadlines", "workload"],
    hidden: ["dormant_staff"],
  });
  const cards = screen.getAllByRole("region").map((r) => r.getAttribute("data-widget"));
  expect(cards.slice(0, 2)).toEqual(["read_only", "trials_ending"]);
  expect(screen.queryByRole("region", { name: "Dormant staff" })).toBeNull();
});

it("the payroll tile splits its number and opens the practice payroll page (N-10-T07)", async () => {
  serve(
    dashboard({
      widgets: [
        widget({
          key: "payroll_due",
          title: "Payroll due / remittances due",
          count: 3,
          href: `/p/${PRACTICE}/payroll?filter=attention`,
          items: [
            { organisation_id: "o1", payroll_due: true, remittance_due: false },
            { organisation_id: "o2", payroll_due: true, remittance_due: true },
            { organisation_id: "o3", payroll_due: true, remittance_due: true },
          ],
        }),
      ],
    }),
  );
  renderWithIntl(<PracticeHomeScreen practice={PRACTICE} />);
  const tile = await screen.findByRole("region", { name: "Payroll due / remittances due" });
  expect(within(tile).getByText("3")).toBeVisible();
  expect(within(tile).getByText("Payroll due 3 · remittances due 2")).toBeVisible();
  expect(
    within(tile).getByRole("link", { name: "Open payroll: Payroll due / remittances due" }),
  ).toHaveAttribute("href", `/p/${PRACTICE}/payroll?filter=attention`);
});

it("the document requests tile opens the outstanding requests (O-03-T13)", async () => {
  const href = `/p/${PRACTICE}/document-requests?outstanding=yes&scope=mine`;
  serve(
    dashboard({
      widgets: [
        widget({
          key: "document_requests_outstanding",
          title: "Outstanding document requests",
          description: "Requests sent to clients and not complete yet.",
          count: 4,
          href,
        }),
      ],
    }),
  );
  renderWithIntl(<PracticeHomeScreen practice={PRACTICE} />);
  const tile = await screen.findByRole("region", { name: "Outstanding document requests" });
  expect(within(tile).getByText("4")).toBeVisible();
  expect(
    within(tile).getByRole("link", { name: "Open the requests: Outstanding document requests" }),
  ).toHaveAttribute("href", href);
});

it("the workload shows open and overdue tasks and links each member's tasks (O-06-T11)", async () => {
  const href = `/p/${PRACTICE}/tasks?staff=u1&view=list&open=yes`;
  serve(
    dashboard({
      widgets: [
        widget({
          key: "workload",
          title: "Workload",
          kind: "workload",
          count: 1,
          items: [
            {
              id: "u1",
              name: "Sam Patel",
              role: "accountant",
              organisations: 3,
              open_tasks: 9,
              overdue_tasks: 3,
              tasks_href: href,
            },
          ],
        }),
      ],
    }),
  );
  renderWithIntl(<PracticeHomeScreen practice={PRACTICE} />);
  expect(await screen.findByText("3 overdue")).toBeVisible();
  expect(screen.getByText(/3 organisations · 9 open tasks/)).toBeVisible();
  expect(screen.getByRole("link", { name: "View Sam Patel's tasks" })).toHaveAttribute(
    "href",
    href,
  );
});
