import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { worker, WORKER_ID } from "@/people/fixtures";
import { WorkerProfile } from "@/people/WorkerProfile";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import frCA from "../../messages/fr-CA.json";
import { balance, ledgerEntry, MAYA, ORG, SICK_ID, statement, vacationRef } from "./fixtures";
import { LeaveBalancesTab } from "./LeaveBalancesTab";

/**
 * M-03-T14 — the Leave tab of the employee profile: balance cards (balance, hours, pending,
 * accrual and rule, next step by years of service, unconfirmed rule), the ledger with sources,
 * running balance and who; the manual adjustment with a required reason — saved, in the ledger
 * and **in the audit log** (its History button opens the audit record with the reason); no
 * Adjust button without hr.leave.edit; the profile's Leave tab renders it; axe clean; French.
 */
// The ledger opens on the current year, and the fixtures are of 2026.
beforeEach(
  () => void vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-12-15T12:00:00Z") }),
);
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const ADJ_ID = "00000000-0000-4000-8000-000000000777";
const REASON = "Correction: 1.5 h of a March request not taken";

const adjustment = ledgerEntry({
  id: ADJ_ID,
  kind: "adjustment",
  effective_date: "2026-12-02",
  days: "0.2",
  hours: "1.5",
  reason: REASON,
  source: "",
  created_by: "Priya Singh",
  balance_days: "5.2",
  balance_hours: "39",
});

interface Seen {
  urls: string[];
  posts: unknown[];
}

function serve({ permissions = ["hr.leave.view", "hr.leave.edit"] } = {}): Seen {
  const seen: Seen = { urls: [], posts: [] };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        seen.urls.push(url);
        if (url.endsWith("/my-permissions")) return { body: { permissions } };
        if (url.includes("/leave/adjustments")) {
          const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
          seen.posts.push(body);
          if (!body.reason)
            return { status: 400, body: { reason: ["Say why the balance is adjusted."] } };
          return {
            status: 201,
            body: { ...adjustment, balance: balance({ days: "5.2", hours: "39" }) },
          };
        }
        if (url.includes("/leave/balances/statement")) {
          const base = statement();
          return {
            body: seen.posts.length ? { ...base, results: [...base.results, adjustment] } : base,
          };
        }
        if (url.includes("/leave/balances"))
          return {
            body: {
              as_of: "2026-12-06",
              results: [
                balance({ pending: "2", available: "3" }),
                balance({
                  policy: {
                    ...vacationRef,
                    id: SICK_ID,
                    name: "Sick days (Ontario)",
                    leave_type: "sick",
                  },
                  days: "3",
                  hours: "22.5",
                  pending: "0",
                  available: "3",
                  entitlement: {
                    years_of_service: 4,
                    pct: null,
                    per_hour: null,
                    annual_days: "3",
                    weeks: null,
                    rule: {
                      jurisdiction: "ON",
                      source: "ESA 2000, s. 50.0.1",
                      client_confirmed: true,
                    },
                    next_step: null,
                  },
                }),
              ],
            },
          };
        if (url.includes("/audit/records/leave.LeaveEntry/"))
          return {
            body: {
              record: {
                type: "leave.LeaveEntry",
                type_label: "Leave entry",
                id: ADJ_ID,
                label: "adjustment",
              },
              viewer: { time_format: "24h", time_zone: "America/Toronto" },
              next: null,
              results: [
                {
                  id: "e1",
                  at: "2026-12-02T14:00:00Z",
                  action: "leave.leaveentry.created",
                  action_label: "Created",
                  verb: "created",
                  actor: {
                    kind: "user",
                    label: "Priya Singh",
                    user: { id: "u2", name: "Priya Singh", email: "priya@mapleandpine.ca" },
                    impersonator: null,
                  },
                  record: {
                    type: "leave.LeaveEntry",
                    type_label: "Leave entry",
                    id: ADJ_ID,
                    label: "adjustment",
                  },
                  changes: [
                    { field: "kind", label: "Entry", old: null, new: "adjustment", masked: false },
                    { field: "reason", label: "Reason", old: null, new: REASON, masked: false },
                  ],
                  meta: {},
                  ip: null,
                  device: "",
                  request_id: "",
                  batch_id: null,
                  is_batch_summary: false,
                },
              ],
            },
          };
        return { body: worker() };
      }),
    ),
  );
  return seen;
}

const MAYA_WORKER = { id: MAYA, display_name: "Maya Chen" };

it("shows the balance cards and the ledger", async () => {
  const seen = serve();
  renderWithIntl(<LeaveBalancesTab org={ORG} worker={MAYA_WORKER} years={[2026, 2025]} />);
  const cards = await screen.findByRole("list", { name: "Leave balances" });
  const vacation = within(cards).getAllByRole("listitem")[0]!;
  expect(vacation).toHaveTextContent("Vacation (Ontario)");
  expect(vacation).toHaveTextContent("5 days");
  expect(vacation).toHaveTextContent("37.5 h");
  expect(vacation).toHaveTextContent("2 days pending approval · 3 days available");
  expect(vacation).toHaveTextContent("4 % of earnings · Ontario rule");
  expect(vacation).toHaveTextContent("Next: 6 % and 3 weeks from Mar 12, 2027 (5 years)");
  expect(vacation).toHaveTextContent("Rule to be confirmed by the client");
  const sick = within(cards).getAllByRole("listitem")[1]!;
  expect(sick).toHaveTextContent("3 days a year · Ontario rule");
  expect(sick).toHaveTextContent("Next: —");
  expect(sick).not.toHaveTextContent("to be confirmed");
  const ledger = document.querySelector("[data-ledger]") as HTMLElement;
  await waitFor(() => expect(within(ledger).getAllByRole("row")).toHaveLength(5));
  expect(
    seen.urls.some(
      (u) => u.includes(`/balances/statement?worker=${MAYA}&policy=`) && u.includes("year=2026"),
    ),
  ).toBe(true);
  expect(within(ledger).getByText("Brought forward from 2025")).toBeInTheDocument();
  expect(within(ledger).getByText("Year end 2025")).toBeInTheDocument();
  expect(within(ledger).getByText("Pay period Jun 13 – Jun 26")).toBeInTheDocument();
  expect(within(ledger).getByText("Leave request")).toBeInTheDocument();
  const taken = ledger.querySelector('[data-entry-kind="taken"]') as HTMLElement;
  expect(taken).toHaveTextContent("Taken");
  expect(taken).toHaveTextContent("-3");
  expect(taken).toHaveTextContent("Omar Haddad");
  expect(within(ledger).getAllByText("System")).toHaveLength(2);
  expect(screen.getByText(/Append-only: an entry is never edited/)).toBeInTheDocument();
  expect(screen.getByText("Hours per day: 7.5")).toBeInTheDocument();
  await expectNoAxeViolations();
  // the other policy's ledger, all years
  await userEvent.selectOptions(screen.getByLabelText("Leave"), SICK_ID);
  await userEvent.selectOptions(screen.getByLabelText("Year"), "0");
  await waitFor(() =>
    expect(seen.urls.some((u) => u.includes(`policy=${SICK_ID}`) && !u.includes("year="))).toBe(
      true,
    ),
  );
});

it("adjusts a balance with a required reason; the adjustment is in the audit log", async () => {
  const seen = serve();
  renderWithIntl(<LeaveBalancesTab org={ORG} worker={MAYA_WORKER} years={[2026]} />);
  await screen.findByRole("list", { name: "Leave balances" });
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Adjust balance…" }));
  const drawer = await screen.findByRole("dialog", { name: "Adjust Vacation (Ontario) balance" });
  await user.click(within(drawer).getByRole("button", { name: "Save" }));
  expect(within(drawer).getByText(/Enter a number other than zero/)).toBeInTheDocument();
  expect(
    within(drawer).getByText(/Say why the balance is adjusted: the reason goes to the audit log/),
  ).toBeInTheDocument();
  expect(seen.posts).toHaveLength(0);
  await user.click(within(drawer).getByRole("button", { name: "Hours" }));
  await user.type(within(drawer).getByLabelText(/^Hours/), "1.5");
  await user.clear(within(drawer).getByLabelText("Effective date"));
  await user.type(within(drawer).getByLabelText("Effective date"), "2026-12-02");
  await user.type(within(drawer).getByLabelText(/^Reason/), REASON);
  await user.click(within(drawer).getByRole("button", { name: "Save" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(seen.posts).toEqual([
    {
      worker: MAYA,
      policy: vacationRef.id,
      days: null,
      hours: "1.5",
      effective_date: "2026-12-02",
      reason: REASON,
    },
  ]);
  expect(
    await screen.findByText(
      "Adjustment saved: +0.2 days. It's in the ledger and the audit log; the balance is now 5.2 days.",
    ),
  ).toBeInTheDocument();
  const row = await waitFor(() => {
    const found = document.querySelector('[data-entry-kind="adjustment"]') as HTMLElement | null;
    expect(found).not.toBeNull();
    return found!;
  });
  expect(row).toHaveTextContent(REASON);
  expect(row).toHaveTextContent("+0.2");
  expect(row).toHaveTextContent("+1.5");
  expect(row).toHaveTextContent("Priya Singh");
  // Adjustment appears in audit: its History button opens the audit record with the reason
  await user.click(within(row).getByRole("button", { name: "History" }));
  const history = await screen.findByRole("dialog");
  expect(await within(history).findByText("Priya Singh")).toBeVisible();
  expect(within(history).getByText(REASON)).toBeVisible();
  expect(seen.urls.some((u) => u.includes(`/audit/records/leave.LeaveEntry/${ADJ_ID}`))).toBe(true);
});

it("hides Adjust balance without hr.leave.edit", async () => {
  serve({ permissions: ["hr.leave.view"] });
  renderWithIntl(<LeaveBalancesTab org={ORG} worker={MAYA_WORKER} />);
  await screen.findByRole("list", { name: "Leave balances" });
  await waitFor(() => expect(screen.queryByRole("button", { name: "Adjust balance…" })).toBeNull());
});

it("is the Leave tab of the employee profile", async () => {
  serve();
  renderWithIntl(
    <WorkerProfile
      org={ORG}
      id={WORKER_ID}
      renderLeave={(w) => <LeaveBalancesTab org={ORG} worker={w} years={[2026]} />}
    />,
  );
  await screen.findByRole("heading", { name: "Maya Chen", level: 1 });
  await userEvent.click(screen.getByRole("tab", { name: "Leave" }));
  expect(await screen.findByRole("list", { name: "Leave balances" })).toBeInTheDocument();
  expect(screen.getByRole("tabpanel")).toHaveAttribute("data-panel", "leave");
});

it("renders in Canadian French", async () => {
  serve();
  render(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <LeaveBalancesTab org={ORG} worker={MAYA_WORKER} years={[2026]} />
    </IntlWrapper>,
  );
  const cards = await screen.findByRole("list", { name: "Soldes de congés" });
  expect(within(cards).getAllByRole("listitem")[0]).toHaveTextContent(
    "4 % des gains · règle : Ontario",
  );
  expect(await screen.findByText("Fin d’année 2025")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Ajuster le solde…" })).toBeInTheDocument();
});
