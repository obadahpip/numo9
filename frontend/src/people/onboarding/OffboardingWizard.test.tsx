import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import type { FinalPayStep, OffboardingInput, OffboardingState } from "./api";
import { ORG, WORKER_ID } from "./fixtures";
import { OffboardingEntry, OffboardingWizard } from "./OffboardingWizard";

/**
 * M-04-T09 — the offboarding wizard (wireframe m04-472): five steps announced politely; step 1
 * needs the last day and a reason (K00 also a note); the final-pay step shows the run draft's pay
 * date, where regular earnings are paid, the vacation balance paid out and the timesheet "Check";
 * access / equipment; the ROE draft option; review; **completing creates the draft final run and
 * the ROE draft** (POST body) and links to both and says when self-service ends; parts skipped for
 * lack of permission are named; the ROE form link when it couldn't be prefilled; the profile entry;
 * axe clean.
 */
afterEach(() => vi.unstubAllGlobals());

const RUN = "00000000-0000-4000-8000-0000000000a1";
const ROE = "00000000-0000-4000-8000-0000000000b1";

function state(overrides: Partial<OffboardingState> = {}): OffboardingState {
  return {
    worker: {
      id: WORKER_ID,
      name: "Grace Okafor",
      status: "active",
      type: "employee",
      hire_date: "2024-03-04",
    },
    last_day: null,
    reason: "",
    checklists: [],
    wizard_available: true,
    reasons: [
      { code: "A00", group: "A", name: "Shortage of work", needs_comment: false },
      { code: "E00", group: "E", name: "Quit", needs_comment: false },
      { code: "K00", group: "K", name: "Other", needs_comment: true },
    ],
    final_run: null,
    roe: null,
    self_service_ends_on: null,
    self_service_days: 90,
    ...overrides,
  };
}

const STEP: FinalPayStep = {
  employee: true,
  schedule: { id: "s1", name: "Bi-weekly staff" },
  pay_date: "2026-12-24",
  regular_run: { id: "r1", number: "2026-26" },
  vacation: { policy: "Vacation (Ontario)", amount: "1248.40", days: "5" },
  hours_after_last_day: "7.50",
  final_run: null,
  self_service_ends_on: "2027-03-18",
};

interface Seen {
  posted: OffboardingInput[];
  previews: string[];
}

function serve(
  start: OffboardingState = state(),
  answer: (body: OffboardingInput) => { status?: number; body: unknown } = (body) => ({
    status: 201,
    body: state({
      worker: { ...start.worker, status: "terminated" },
      last_day: body.last_day,
      final_run: { id: RUN, number: "2026-27", status: "draft", pay_date: "2026-12-24" },
      roe: { id: ROE, status: "draft", reason: body.reason_code, due_on: "2026-12-31" },
      self_service_ends_on: "2027-03-18",
      result: {
        checklist: "c1",
        final_run: { id: RUN, number: "2026-27", status: "draft", pay_date: "2026-12-24" },
        final_run_created: true,
        roe: { id: ROE, status: "draft", reason: body.reason_code, due_on: "2026-12-31" },
        roe_created: true,
        roe_missing: [],
        skipped: {},
        ticked: ["access"],
      },
    }),
  }),
): Seen {
  const seen: Seen = { posted: [], previews: [] };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.includes("/people/offboarding/preview?")) {
          seen.previews.push(url);
          return { body: STEP };
        }
        if (url.endsWith("/people/offboarding") && init?.method === "POST") {
          const body = JSON.parse(String(init.body)) as OffboardingInput;
          seen.posted.push(body);
          return answer(body);
        }
        if (url.includes("/people/offboarding?")) return { body: start };
        return { status: 404, body: {} };
      }),
    ),
  );
  return seen;
}

async function stepOne(user: ReturnType<typeof userEvent.setup>, code = "E00") {
  await user.selectOptions(
    await screen.findByLabelText("Reason for the Record of Employment"),
    code,
  );
}

describe("OffboardingWizard", () => {
  it("walks the five steps and completing creates the final run draft and the ROE draft", async () => {
    const seen = serve();
    const user = userEvent.setup();
    const { container } = renderWithIntl(
      <OffboardingWizard org={ORG} workerId={WORKER_ID} today="2026-12-18" />,
    );
    expect(
      await screen.findByRole("heading", { name: "Offboard Grace Okafor" }),
    ).toBeInTheDocument();
    const steps = screen.getByRole("list", { name: "Offboarding steps" });
    expect(within(steps).getAllByRole("listitem")).toHaveLength(5);
    expect(screen.getByText("Step 1 of 5: Last day and reason")).toBeInTheDocument();
    expect(screen.getByLabelText("Last day of work")).toHaveValue("2026-12-18");
    await expectNoAxeViolations(container);

    // step 1 refuses without a reason
    await user.click(screen.getByRole("button", { name: "Next: Final pay" }));
    expect(screen.getByText("Enter the last day and choose a reason.")).toBeVisible();
    expect(seen.previews).toHaveLength(0);
    await stepOne(user);
    await user.click(screen.getByRole("button", { name: "Next: Final pay" }));

    // step 2: final pay
    expect(await screen.findByText("Step 2 of 5: Final pay")).toBeInTheDocument();
    expect(seen.previews[0]).toContain("last_day=2026-12-18");
    expect(screen.getByText(/reason for the ROE: E00 — Quit/)).toBeVisible();
    expect(screen.getByText("Off-cycle run draft — Final pay, pay date 24 Dec 2026")).toBeVisible();
    expect(screen.getByText(/paid by regular run 2026-26 \(prorated\)/)).toBeVisible();
    expect(screen.getByText(/balance \$1,248\.40 \(5 days, Vacation \(Ontario\)\)/)).toBeVisible();
    expect(screen.getByText(/7\.50 h are on a timesheet after the last day/)).toBeVisible();
    expect(screen.getByLabelText("Pay date")).toHaveValue("2026-12-24");
    await user.type(screen.getByLabelText("Severance pay"), "5000");
    await user.click(screen.getByRole("button", { name: "Next: Access and equipment" }));

    // step 3: access
    await user.click(screen.getByLabelText("System access revoked"));
    expect(
      screen.getByText(/Self-service ends on 18 Mar 2027 \(last day \+ 90 days\)/),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Next: ROE and documents" }));

    // step 4: ROE
    expect(
      screen.getByLabelText("Start the Record of Employment draft (block 16 reason E00)"),
    ).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Next: Review" }));

    // step 5: review → complete
    expect(screen.getByRole("heading", { name: "What completing creates" })).toBeVisible();
    expect(screen.getByText(/Status → Terminated on 18 Dec 2026/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Complete offboarding" }));
    expect(
      await screen.findByRole("heading", { name: "Grace Okafor is offboarded." }),
    ).toBeVisible();
    expect(seen.posted).toEqual([
      {
        worker: WORKER_ID,
        last_day: "2026-12-18",
        reason_code: "E00",
        note: "",
        pay_date: "2026-12-24",
        severance: "5000",
        pay_in_lieu: "0",
        access_revoked: true,
        equipment_returned: false,
        create_roe: true,
      },
    ]);
    expect(screen.getByRole("link", { name: "Open final pay run 2026-27" })).toHaveAttribute(
      "href",
      `/o/${ORG}/payroll/runs/${RUN}`,
    );
    expect(
      screen.getByRole("link", { name: "Open the Record of Employment draft" }),
    ).toHaveAttribute("href", `/o/${ORG}/payroll/roe/${ROE}`);
    expect(screen.getByText(/Self-service ends on 18 Mar 2027/)).toBeVisible();
  });

  it("asks for a note with K00 and goes back", async () => {
    serve();
    const user = userEvent.setup();
    renderWithIntl(<OffboardingWizard org={ORG} workerId={WORKER_ID} today="2026-12-18" />);
    await stepOne(user, "K00");
    await user.click(screen.getByRole("button", { name: "Next: Final pay" }));
    expect(screen.getByText("Reason K00 needs an explanation: add a note.")).toBeVisible();
    await user.type(screen.getByLabelText("Note"), "End of the pilot project");
    await user.click(screen.getByRole("button", { name: "Next: Final pay" }));
    expect(await screen.findByText("Step 2 of 5: Final pay")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByLabelText("Note")).toHaveValue("End of the pilot project");
  });

  it("names the parts skipped and links to the ROE form when it couldn't be prefilled", async () => {
    serve(state(), () => ({
      status: 201,
      body: state({
        self_service_ends_on: "2027-03-18",
        result: {
          checklist: "c1",
          final_run: null,
          final_run_created: false,
          roe: null,
          roe_created: false,
          roe_missing: ["pay_period_type"],
          skipped: { final_pay: "permission" },
          ticked: [],
        },
      }),
    }));
    const user = userEvent.setup();
    renderWithIntl(<OffboardingWizard org={ORG} workerId={WORKER_ID} today="2026-12-18" />);
    await stepOne(user, "A00");
    await user.click(screen.getByRole("button", { name: "Next: Final pay" }));
    await screen.findByText("Step 2 of 5: Final pay");
    for (const next of ["Next: Access and equipment", "Next: ROE and documents", "Next: Review"])
      await user.click(screen.getByRole("button", { name: next }));
    await user.click(screen.getByRole("button", { name: "Complete offboarding" }));
    expect(
      await screen.findByText(/Final pay not created: you don't have the payroll permission/),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: "Start the Record of Employment" })).toHaveAttribute(
      "href",
      `/o/${ORG}/payroll/roe/new?worker=${WORKER_ID}`,
    );
  });

  it("shows the server's refusal", async () => {
    serve(state(), () => ({
      status: 400,
      body: { last_day: ["Grace Okafor is already terminated on 2026-12-11."] },
    }));
    const user = userEvent.setup();
    renderWithIntl(<OffboardingWizard org={ORG} workerId={WORKER_ID} today="2026-12-18" />);
    await stepOne(user);
    await user.click(screen.getByRole("button", { name: "Next: Final pay" }));
    await screen.findByText("Step 2 of 5: Final pay");
    for (const next of ["Next: Access and equipment", "Next: ROE and documents", "Next: Review"])
      await user.click(screen.getByRole("button", { name: next }));
    await user.click(screen.getByRole("button", { name: "Complete offboarding" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The offboarding couldn't be completed.",
    );
    expect(screen.getByText(/already terminated on 2026-12-11/)).toBeVisible();
  });

  it("isn't offered for a draft worker; the profile entry links to it", async () => {
    serve(state({ wizard_available: false }));
    renderWithIntl(<OffboardingWizard org={ORG} workerId={WORKER_ID} />);
    expect(await screen.findByText(/was never hired \(draft\)/)).toBeVisible();
    vi.unstubAllGlobals();
    serve(
      state({
        final_run: { id: RUN, number: "2026-27", status: "draft", pay_date: "2026-12-24" },
        roe: { id: ROE, status: "draft", reason: "E00", due_on: "2026-12-31" },
      }),
    );
    renderWithIntl(<OffboardingEntry org={ORG} workerId={WORKER_ID} />);
    await waitFor(() =>
      expect(screen.getByRole("link", { name: "Offboard…" })).toHaveAttribute(
        "href",
        `/o/${ORG}/people/employees/${WORKER_ID}/offboarding`,
      ),
    );
    expect(screen.getByText("Offboarding: final pay run 2026-27 · ROE draft")).toBeVisible();
  });
});
