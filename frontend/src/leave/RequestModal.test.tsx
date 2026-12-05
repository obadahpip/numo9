import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { workerPage, workerRow } from "@/people/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import frCA from "../../messages/fr-CA.json";
import type { Preview } from "./api";
import {
  calendar,
  MAYA,
  ORG,
  POLICIES,
  preview,
  request,
  SICK_ID,
  UNPAID_ID,
  VACATION_ID,
} from "./fixtures";
import { LeaveCalendarScreen } from "./LeaveCalendarScreen";
import { RequestModal } from "./RequestModal";

/**
 * M-03-T12 — the request modal: opened by the button and N; live balance preview from the
 * server as the fields change (arithmetic with the named holidays, available / this request /
 * after); **insufficient-balance warning** — amber Review (negative allowed, submit stays
 * enabled) or red Fix before continuing (submit disabled, the way out named, the policy's limit);
 * hours of one day; leave without a balance; preview and submit refusals; submit files and
 * reloads the calendar; axe clean; French.
 */
afterEach(() => vi.unstubAllGlobals());

interface Seen {
  urls: string[];
  posts: unknown[];
}

function serve(
  answer: (url: string) => Partial<Preview> | { status: number; body: unknown } = () => ({}),
) {
  const seen: Seen = { urls: [], posts: [] };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        seen.urls.push(url);
        if (url.includes("/people/workers")) return { body: workerPage([workerRow({ id: MAYA })]) };
        if (url.includes("/people/departments")) return { body: { results: [] } };
        if (url.includes("/leave/policies")) return { body: { results: POLICIES } };
        if (url.includes("/leave/calendar")) return { body: calendar() };
        if (url.includes("/leave/requests/preview")) {
          const found = answer(url);
          if ("status" in found && typeof found.status === "number")
            return found as { status: number; body: unknown };
          return { body: preview(found as Partial<Preview>) };
        }
        if (url.endsWith("/leave/requests") && init?.method === "POST") {
          seen.posts.push(JSON.parse(String(init.body)));
          return { status: 201, body: request() };
        }
        return { status: 404, body: {} };
      }),
    ),
  );
  return seen;
}

async function fill(user: ReturnType<typeof userEvent.setup>, policy = VACATION_ID) {
  const employee = await screen.findByLabelText("Employee");
  await screen.findByRole("option", { name: "Maya Chen" });
  await user.selectOptions(employee, MAYA);
  await screen.findByRole("option", { name: "☀ Vacation (Ontario)" });
  await user.selectOptions(screen.getByLabelText("Type"), policy);
  fireEvent.change(screen.getByLabelText("First day"), { target: { value: "2026-12-21" } });
  fireEvent.change(screen.getByLabelText("Last day"), { target: { value: "2027-01-01" } });
}

it("opens from the calendar (button and N), previews live and submits with the Review warning", async () => {
  const seen = serve();
  renderWithIntl(<LeaveCalendarScreen org={ORG} initialDate="2026-12-21" />);
  const user = userEvent.setup();
  await screen.findByRole("grid");
  document.querySelector<HTMLElement>('[data-day="2026-12-21"]')!.focus();
  await user.keyboard("n");
  expect(await screen.findByRole("dialog", { name: "Request leave" })).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Cancel" }));
  await user.click(screen.getByRole("button", { name: "Request leave" }));
  const dialog = await screen.findByRole("dialog", { name: "Request leave" });
  await fill(user);
  expect(await within(dialog).findByText("Working days counted: 7")).toBeInTheDocument();
  const url = seen.urls.filter((u) => u.includes("/requests/preview")).pop()!;
  expect(url).toContain(`worker=${MAYA}`);
  expect(url).toContain(`policy=${VACATION_ID}`);
  expect(url).toContain("start_date=2026-12-21&end_date=2027-01-01");
  expect(
    within(dialog).getByText(
      "12 calendar days − 2 weekend days − 3 statutory holidays (Christmas Day Dec 25, Boxing Day Dec 28 (observed), New Year's Day Jan 1) = 7 × 7.5 h = 52.5 h",
    ),
  ).toBeInTheDocument();
  expect(within(dialog).getByText(/spans the year end/)).toBeInTheDocument();
  const card = (key: string) => dialog.querySelector(`[data-card="${key}"]`)!;
  expect(card("available")).toHaveTextContent("Available now5 days");
  expect(card("request")).toHaveTextContent("This request− 7 days");
  expect(card("after")).toHaveTextContent("After− 2 days");
  const check = dialog.querySelector('[data-verdict="check"]')!;
  expect(check).toHaveTextContent("Review: this request is 2 days more than the balance.");
  expect(check).toHaveTextContent("negative balance down to −5 days, so you can still submit");
  expect(
    within(dialog).getByText("Goes to: Omar Haddad (manager) · HR if no manager"),
  ).toBeInTheDocument();
  await expectNoAxeViolations();
  await user.type(within(dialog).getByLabelText("Note to the approver (optional)"), "Family trip");
  const submit = within(dialog).getByRole("button", { name: "Submit" });
  expect(submit).toBeEnabled();
  await user.click(submit);
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(seen.posts).toEqual([
    {
      worker: MAYA,
      policy: VACATION_ID,
      start_date: "2026-12-21",
      end_date: "2027-01-01",
      starts_afternoon: false,
      ends_morning: false,
      hours: null,
      note: "Family trip",
      submit: true,
    },
  ]);
  expect(
    await screen.findByText("Leave requested for Maya Chen: 7 days, sent for approval."),
  ).toBeInTheDocument();
  await waitFor(() =>
    expect(seen.urls.filter((u) => u.includes("/leave/calendar")).length).toBeGreaterThan(1),
  );
});

it("shows the red Fix warning and disables Submit when the request is over the balance", async () => {
  serve((url) =>
    url.includes(SICK_ID)
      ? {
          verdict: "fix",
          code: "leave.request.balance",
          after: "-4",
          available: "3",
          requested: "7",
          policy: { ...preview().policy, allow_negative: false, negative_limit_days: null },
        }
      : {
          verdict: "fix",
          code: "leave.request.negative_limit",
          after: "-8",
          available: "-1",
          requested: "7",
        },
  );
  renderWithIntl(<RequestModal org={ORG} open onOpenChange={() => {}} />);
  const user = userEvent.setup();
  await fill(user, SICK_ID);
  const fix = await screen.findByRole("alert");
  expect(fix).toHaveTextContent(
    "Fix before continuing: this request is 4 days more than the balance.",
  );
  expect(fix).toHaveTextContent("shorten the request or choose Unpaid leave");
  expect(screen.getByRole("button", { name: "Submit" })).toBeDisabled();
  await user.selectOptions(screen.getByLabelText("Type"), VACATION_ID);
  expect(await screen.findByText(/at most 5 days below zero/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Submit" })).toBeDisabled();
});

it("sends hours for part of one day, and leave without a balance has no cards", async () => {
  const seen = serve((url) =>
    url.includes(UNPAID_ID)
      ? {
          available: null,
          after: null,
          balance: null,
          verdict: "ok",
          policy: { ...preview().policy, leave_type: "unpaid", has_balance: false },
        }
      : {
          requested: "0.4",
          requested_hours: "3",
          available: "5",
          after: "4.6",
          verdict: "ok",
          holidays: [],
          calendar_days: 1,
          weekend_days: 0,
          start_date: "2026-12-22",
          end_date: "2026-12-22",
        },
  );
  renderWithIntl(
    <RequestModal
      org={ORG}
      open
      onOpenChange={() => {}}
      worker={{ id: MAYA, name: "Maya Chen" }}
    />,
  );
  const user = userEvent.setup();
  expect(screen.queryByLabelText("Employee")).toBeNull(); // the profile's employee is fixed
  await screen.findByRole("option", { name: "☀ Vacation (Ontario)" });
  await user.selectOptions(screen.getByLabelText("Type"), VACATION_ID);
  fireEvent.change(screen.getByLabelText("First day"), { target: { value: "2026-12-22" } });
  await user.click(screen.getByRole("button", { name: "Hours…" }));
  expect(screen.getByRole("button", { name: "Hours…" })).toHaveAttribute("aria-pressed", "true");
  fireEvent.change(screen.getByLabelText("Hours away"), { target: { value: "3" } });
  await waitFor(() => expect(seen.urls.some((u) => u.includes("hours=3"))).toBe(true));
  expect(await screen.findByText("Working days counted: 0.4")).toBeInTheDocument();
  expect(screen.queryByRole("alert")).toBeNull();
  await user.selectOptions(screen.getByLabelText("Type"), UNPAID_ID);
  expect(await screen.findByText(/Unpaid leave has no balance/)).toBeInTheDocument();
  expect(document.querySelector("[data-card]")).toBeNull();
});

it("shows preview and submit refusals", async () => {
  let refuse = true;
  serve((): Partial<Preview> | { status: number; body: unknown } =>
    refuse
      ? {
          status: 400,
          body: { start_date: ["There is no 2030 statutory holiday calendar for ON yet."] },
        }
      : {},
  );
  renderWithIntl(<RequestModal org={ORG} open onOpenChange={() => {}} />);
  const user = userEvent.setup();
  await fill(user);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "The balance preview isn't available: There is no 2030 statutory holiday calendar for ON yet.",
  );
  expect(screen.getByRole("button", { name: "Submit" })).toBeDisabled();
  refuse = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.includes("/leave/requests/preview")) return { body: preview() };
        if (url.includes("/leave/policies")) return { body: { results: POLICIES } };
        if (url.includes("/people/workers")) return { body: workerPage([workerRow({ id: MAYA })]) };
        if (init?.method === "POST")
          return {
            status: 400,
            body: { start_date: ["This leave overlaps another request of the same employee."] },
          };
        return { body: {} };
      }),
    ),
  );
  fireEvent.change(screen.getByLabelText("Last day"), { target: { value: "2026-12-31" } });
  await screen.findByText("Working days counted: 7");
  await user.click(screen.getByRole("button", { name: "Submit" }));
  expect(
    await screen.findByText("This leave overlaps another request of the same employee."),
  ).toBeInTheDocument();
  expect(screen.getByRole("dialog")).toBeInTheDocument();
});

it("renders in Canadian French", async () => {
  serve();
  render(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <RequestModal org={ORG} open onOpenChange={() => {}} />
    </IntlWrapper>,
  );
  const user = userEvent.setup();
  expect(await screen.findByRole("dialog", { name: "Demander un congé" })).toBeInTheDocument();
  await screen.findByRole("option", { name: "Maya Chen" });
  await user.selectOptions(screen.getByLabelText("Employé"), MAYA);
  await screen.findByRole("option", { name: "☀ Vacation (Ontario)" });
  await user.selectOptions(screen.getByLabelText("Type"), VACATION_ID);
  fireEvent.change(screen.getByLabelText("Premier jour"), { target: { value: "2026-12-21" } });
  fireEvent.change(screen.getByLabelText("Dernier jour"), { target: { value: "2027-01-01" } });
  expect(await screen.findByText("Jours ouvrables comptés : 7")).toBeInTheDocument();
  expect(
    screen.getByText(/Vérifiez : cette demande dépasse le solde de 2 jours\./),
  ).toBeInTheDocument();
  expect(screen.getByText(/Noël 25 déc\./)).toBeInTheDocument();
});
