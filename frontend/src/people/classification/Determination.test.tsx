import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import frCA from "../../../messages/fr-CA.json";
import { workerPage, workerRow } from "../fixtures";
import { WorkerList } from "../WorkerList";
import { ClassificationBadge } from "./ClassificationBadge";
import { ClassificationScreen } from "./ClassificationScreen";
import { DeterminationCard } from "./DeterminationCard";
import {
  ASSESSMENT,
  badge,
  badges,
  completed,
  determination,
  history,
  ORG,
  RAVI,
} from "./fixtures";
import { HistoryTimeline } from "./HistoryTimeline";
import { ProfileClassification } from "./ProfileClassification";

/**
 * N-11-T10 — the determination card (suggestion with points and threshold, the why list, the
 * person's choice with the treatment microcopy, amber Check when it differs from the suggestion,
 * reason required, server refusals next to the fields, confirm → saved), the history timeline
 * (who, when, suggestion at the time, type before, differs flag, treatment today, decided ahead),
 * the badge states in icon + word with screen-reader names, the badge column and Classification
 * filter on the worker list (acceptance: badge visible on the list), the profile header badge with
 * View determination (Alt+C) and its details; axe clean; French.
 */
afterEach(() => vi.unstubAllGlobals());

function stub(handler: (url: string, init?: RequestInit) => { status?: number; body: unknown }) {
  const posts: { url: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (init?.method === "POST") posts.push({ url, body: JSON.parse(String(init.body)) });
        return handler(url, init);
      }),
    ),
  );
  return posts;
}

describe("DeterminationCard", () => {
  it("shows the suggestion and why, previews the treatment and flags a different choice", async () => {
    stub(() => ({ status: 404, body: {} }));
    const user = userEvent.setup();
    const { container } = renderWithIntl(
      <DeterminationCard
        org={ORG}
        assessment={completed()}
        today="2026-11-23"
        onCancel={() => undefined}
        onDetermined={() => undefined}
      />,
    );
    const card = screen.getByRole("region", { name: "Determination" });
    expect(within(card).getByText("✓ Contractor-leaning")).toBeVisible();
    expect(
      within(card).getByText(/version 1 · 3 of 3 answered · employee 0 : contractor 6 points/),
    ).toBeVisible();
    expect(
      within(card).getByText(/A written agreement says the worker is self-employed/),
    ).toBeVisible();
    expect(within(card).getAllByText("→ contractor (4 points)")).toHaveLength(1);
    // the suggestion's side is preselected, with the plan's contractor microcopy
    expect(within(card).getByRole("radio", { name: "Contractor" })).toBeChecked();
    expect(within(card).getByText(/no CPP, EI or income tax will be withheld/)).toBeVisible();
    expect(container.querySelector("[data-differs]")).toBeNull();
    await user.click(within(card).getByRole("radio", { name: "Employee" }));
    expect(within(card).getByText(/your choice differs from the suggestion/)).toBeVisible();
    expect(within(card).getByText(/CPP or QPP, EI and income tax will be withheld/)).toBeVisible();
    await expectNoAxeViolations(container);
  });

  it("requires a reason, shows server refusals next to the fields, then confirms", async () => {
    let refuse = true;
    const posts = stub((url) => {
      if (url.endsWith("/determination")) {
        if (refuse)
          return {
            status: 400,
            body: {
              effective_from: ["A determination can't start before the hire date (2026-01-05)."],
            },
          };
        return {
          body: completed({
            status: "determined",
            locked: true,
            determination_detail: determination(),
          }),
        };
      }
      return { status: 404, body: {} };
    });
    const onDetermined = vi.fn();
    const user = userEvent.setup();
    renderWithIntl(
      <DeterminationCard
        org={ORG}
        assessment={completed()}
        today="2026-11-23"
        onCancel={() => undefined}
        onDetermined={onDetermined}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Confirm determination" }));
    expect(screen.getByText("Give the reason: it is kept with the determination.")).toBeVisible();
    expect(screen.getByLabelText("Reason (required)")).toHaveAttribute("aria-invalid", "true");
    expect(posts).toHaveLength(0);

    fireEvent.change(screen.getByLabelText("Effective date"), { target: { value: "2025-12-01" } });
    await user.type(screen.getByLabelText("Reason (required)"), "Contract for services");
    await user.click(screen.getByRole("button", { name: "Confirm determination" }));
    expect(await screen.findByText(/can't start before the hire date/)).toBeVisible();
    expect(screen.getByRole("alert")).toHaveTextContent("couldn't be saved");
    expect(posts[0]).toEqual({
      url: expect.stringContaining(`/classifications/${ASSESSMENT}/determination`),
      body: {
        determination: "contractor",
        effective_from: "2025-12-01",
        reason: "Contract for services",
      },
    });

    refuse = false;
    fireEvent.change(screen.getByLabelText("Effective date"), { target: { value: "2026-07-01" } });
    await user.click(screen.getByRole("button", { name: "Confirm determination" }));
    await waitFor(() => expect(onDetermined).toHaveBeenCalled());
  });
});

describe("HistoryTimeline", () => {
  it("lists determinations latest first with who, when, the suggestion then and the type before", () => {
    renderWithIntl(
      <HistoryTimeline
        history={history({
          today: "2026-11-23",
          determinations: [
            determination({
              assessment: "later",
              determination: "employee",
              effective_from: "2027-01-01",
              previous_type: "contractor",
              suggestion: "contractor_leaning",
              suggestion_label: "Contractor-leaning",
              differs_from_suggestion: true,
              reason: "Now on staff",
            }),
            determination(),
          ],
        })}
      />,
    );
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(
      within(items[0]!).getByRole("heading", { name: "Employee from 1 Jan 2027" }),
    ).toBeVisible();
    expect(within(items[0]!).getByText("Differs from the suggestion")).toBeVisible();
    expect(
      within(items[1]!).getByText(
        /Confirmed by Dana Owen on .* suggestion at the time: Contractor-leaning/,
      ),
    ).toBeVisible();
    expect(within(items[1]!).getByText("Before: employee")).toBeVisible();
    expect(within(items[1]!).getByText("Contract for services, own van")).toBeVisible();
    expect(
      screen.getByText(/Today: no CPP, EI or income tax withheld; payments on a T4A \(box 048\)/),
    ).toBeVisible();
    expect(screen.getByText("Employee from 1 Jan 2027 (decided ahead)")).toBeVisible();
  });
});

describe("ClassificationBadge", () => {
  it("names every state in icon + word with a screen-reader sentence", () => {
    renderWithIntl(
      <div>
        <ClassificationBadge badge={badge()} />
        <ClassificationBadge badge={badge({ state: "in_progress", answered: 11, total: 19 })} />
        <ClassificationBadge badge={badge({ state: "undecided", effective_from: null })} />
        <ClassificationBadge badge={badge({ state: "needs_review" })} />
        <ClassificationBadge badge={badge({ state: "employee" })} />
      </div>,
    );
    expect(screen.getByText("✓ Contractor · confirmed 1 Jul 2026")).toBeVisible();
    expect(
      screen.getByLabelText("Classification: contractor, confirmed 1 Jul 2026"),
    ).toBeInTheDocument();
    expect(screen.getByText("● In progress · 11 of 19")).toBeVisible();
    expect(screen.getByText("○ Undecided")).toBeVisible();
    expect(screen.getByText("⚠ Needs review")).toBeVisible();
    expect(screen.getByText("✓ Employee · confirmed 1 Jul 2026")).toBeVisible();
  });

  it("renders in French", () => {
    render(
      <IntlWrapper locale="fr-CA" messages={frCA}>
        <ClassificationBadge badge={badge({ state: "needs_review" })} />
      </IntlWrapper>,
    );
    expect(screen.getByText("⚠ À réviser")).toBeVisible();
  });
});

describe("worker list badge column", () => {
  it("shows the badge and row action on the list and filters by classification", async () => {
    const maya = workerRow();
    const ravi = workerRow({
      id: RAVI,
      employee_number: "E-0004",
      display_name: "Ravi Singh",
      legal_first_name: "Ravi",
      legal_last_name: "Singh",
      type: "contractor",
    });
    stub((raw) => {
      const url = new URL(raw, "http://x");
      if (url.pathname.endsWith("/views")) return { body: [] };
      if (url.pathname.endsWith("/classifications/badges")) return { body: badges([badge()]) };
      return { body: workerPage([maya, ravi]) };
    });
    const user = userEvent.setup();
    const { container } = renderWithIntl(<WorkerList org={ORG} />);
    const grid = await screen.findByRole("grid", { name: "Workers" });
    expect(await within(grid).findByText("✓ Contractor · confirmed 1 Jul 2026")).toBeVisible();
    expect(
      within(grid).getByRole("link", { name: "View Ravi Singh's classification" }),
    ).toHaveAttribute("href", `/o/${ORG}/people/employees/${RAVI}/classification`);
    const filter = screen.getByLabelText("Classification");
    expect(within(filter).getByRole("option", { name: "Contractor (1)" })).toBeInTheDocument();
    await user.selectOptions(filter, "contractor");
    await waitFor(() => expect(within(grid).queryByText("Chen, Maya")).toBeNull());
    expect(within(grid).getByText("Singh, Ravi")).toBeVisible();
    await expectNoAxeViolations(container);
  });

  it("has no column or filter without classification access", async () => {
    stub((raw) => {
      const url = new URL(raw, "http://x");
      if (url.pathname.endsWith("/views")) return { body: [] };
      if (url.pathname.endsWith("/classifications/badges"))
        return { status: 403, body: { code: "permission_denied" } };
      return { body: workerPage([workerRow()]) };
    });
    renderWithIntl(<WorkerList org={ORG} />);
    await screen.findByText("Chen, Maya");
    expect(screen.queryByLabelText("Classification")).toBeNull();
    expect(screen.queryByRole("columnheader", { name: /Classification/ })).toBeNull();
  });
});

describe("profile badge", () => {
  it("shows the badge, View determination (Alt+C) and the details", async () => {
    stub((url) =>
      url.includes("/classifications/history")
        ? {
            body: history({
              badge: badge(),
              determinations: [determination()],
            }),
          }
        : { status: 404, body: {} },
    );
    const navigate = vi.fn();
    const user = userEvent.setup();
    renderWithIntl(<ProfileClassification org={ORG} workerId={RAVI} navigate={navigate} />);
    expect(await screen.findByText("✓ Contractor · confirmed 1 Jul 2026")).toBeVisible();
    const link = screen.getByRole("link", { name: "View determination" });
    expect(link).toHaveAttribute("aria-keyshortcuts", "Alt+C");
    await user.click(screen.getByText("Classification details"));
    expect(screen.getByText(/Confirmed by Dana Owen/)).toBeVisible();
    expect(screen.getByText(/Year-to-date earnings/)).toBeVisible();
    fireEvent.keyDown(window, { key: "c", altKey: true });
    expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/people/employees/${RAVI}/classification`);
  });

  it("shows nothing without a badge or access", async () => {
    stub(() => ({ status: 403, body: { code: "permission_denied" } }));
    const { container } = renderWithIntl(<ProfileClassification org={ORG} workerId={RAVI} />);
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });
});

describe("ClassificationScreen determination flow", () => {
  it("opens the card from Review and decide, confirms, and shows the history", async () => {
    let determined = false;
    stub((url, init) => {
      if (url.includes("/classifications/history"))
        return {
          body: determined
            ? history({ determinations: [determination()], badge: badge() })
            : history({ draft: completed() }),
        };
      if (url.includes("/classifications/guidance")) return { status: 404, body: {} };
      if (url.endsWith("/determination") && init?.method === "POST") {
        determined = true;
        return {
          body: completed({
            status: "determined",
            locked: true,
            determination_detail: determination(),
          }),
        };
      }
      if (url.endsWith(`/classifications/${ASSESSMENT}`)) return { body: completed() };
      return { status: 404, body: {} };
    });
    const user = userEvent.setup();
    renderWithIntl(<ClassificationScreen org={ORG} workerId={RAVI} />);
    await user.click(await screen.findByRole("button", { name: "Review and decide" }));
    await user.type(screen.getByLabelText("Reason (required)"), "Own van, own clients");
    await user.click(screen.getByRole("button", { name: "Confirm determination" }));
    expect(
      await screen.findByText("Determination saved: Contractor from 1 Jul 2026."),
    ).toBeVisible();
    expect(screen.getByRole("heading", { name: "Contractor from 1 Jul 2026" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Reassess" })).toBeVisible();
  });
});
