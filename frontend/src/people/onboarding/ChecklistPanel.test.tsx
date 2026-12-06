import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import frCA from "../../../messages/fr-CA.json";
import type { Checklist, ChecklistItem } from "./api";
import { ChecklistPanel } from "./ChecklistPanel";
import { CHECKLIST, checklist, ORG, WORKER_ID } from "./fixtures";

/**
 * M-04-T11 — the checklist: progress bar named by its sentence and a live percentage; the
 * required tasks left; task rows with assignee (owner role + avatar), due date, status chip in
 * icon + word (Overdue 2 days, Done), Required, who completed it and the note; filters All / Mine /
 * Overdue with counts; Complete… with an optional note → **completion % updates live** and is
 * announced; Skip… needs a note (inline, then server refusal shown); required tasks offer no Skip;
 * Reopen; read-only without edit; picker with two checklists; empty and error states; axe clean;
 * French.
 */
afterEach(() => vi.unstubAllGlobals());

interface Seen {
  actions: { url: string; body: { action: string; note: string } }[];
}

/** A fake checklists API keeping one checklist's items. */
function serve(start: Checklist = checklist(), extra: Checklist[] = []) {
  const seen: Seen = { actions: [] };
  let current = start;
  const recount = (items: ChecklistItem[]): Checklist => {
    const done = items.filter((i) => i.status === "done").length;
    const requiredOpen = items.filter((i) => i.required && i.status !== "done").length;
    return {
      ...current,
      items,
      progress: {
        done,
        skipped: items.filter((i) => i.status === "skipped").length,
        total: items.length,
        required_open: requiredOpen,
        percent: Math.round((100 * done) / items.length),
        text: `Tasks complete: ${done} of ${items.length}.`,
      },
    };
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.includes("/people/checklists?"))
          return {
            body: {
              results: [current, ...extra].map((c) => ({ ...c, items: undefined })),
            },
          };
        const action = url.match(/\/items\/([a-z_0-9]+)$/);
        if (action && init?.method === "POST") {
          const body = JSON.parse(String(init.body));
          seen.actions.push({ url, body });
          if (body.action === "skip" && body.note === "nope")
            return { status: 400, body: { note: ["Say why the task is skipped."] } };
          const status =
            body.action === "complete" ? "done" : body.action === "skip" ? "skipped" : "open";
          current = recount(
            current.items.map((i) =>
              i.code === action[1]
                ? {
                    ...i,
                    status,
                    overdue: false,
                    note: body.note,
                    completed_by: status === "open" ? null : { id: "u2", name: "Hana Ali" },
                    completed_at: status === "open" ? null : "2026-01-11T15:00:00Z",
                  }
                : i,
            ),
          );
          return { body: current };
        }
        const other = extra.find((c) => url.endsWith(`/checklists/${c.id}`));
        if (other) return { body: other };
        if (url.endsWith(`/checklists/${CHECKLIST}`)) return { body: current };
        return { status: 404, body: {} };
      }),
    ),
  );
  return seen;
}

describe("ChecklistPanel", () => {
  it("shows progress, rows in words, filters with counts — and is accessible", async () => {
    serve();
    const user = userEvent.setup();
    const { container } = renderWithIntl(<ChecklistPanel org={ORG} workerId={WORKER_ID} />);
    const bar = await screen.findByRole("progressbar", { name: "Tasks complete: 1 of 4." });
    expect(bar).toHaveAttribute("aria-valuenow", "25");
    expect(screen.getByText("Tasks complete: 1 of 4. (25%)")).toBeVisible();
    expect(screen.getByText("2 required tasks are still open.")).toBeVisible();
    expect(screen.getByText(/Created from the template “Standard onboarding”/)).toBeVisible();
    const tasks = screen.getByRole("list", { name: "Tasks" });
    const td1 = within(tasks).getByRole("listitem", { name: /TD1 and provincial TD1 captured/ });
    expect(within(td1).getByText("Assignee: Payroll")).toBeVisible();
    expect(within(td1).getByText("Due 9 Jan 2026")).toBeVisible();
    expect(within(td1).getByText("⚠ Overdue 2 days")).toBeVisible();
    expect(within(td1).getByText("Required")).toBeVisible();
    expect(within(td1).queryByRole("button", { name: /^Skip/ })).toBeNull(); // required
    const sin = within(tasks).getByRole("listitem", { name: /SIN and home address/ });
    expect(within(sin).getByText("✓ Done")).toBeVisible();
    expect(within(sin).getByText(/Dana Owen ·/)).toBeVisible();
    expect(within(sin).getByText("Checked the SIN letter")).toBeVisible();
    await expectNoAxeViolations(container);

    const filters = screen.getByRole("group", { name: "Show" });
    expect(within(filters).getByRole("button", { name: "All (4)" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await user.click(within(filters).getByRole("button", { name: "Mine (2)" }));
    expect(within(tasks).getAllByRole("listitem")).toHaveLength(2); // the HR tasks
    await user.click(within(filters).getByRole("button", { name: "Overdue (1)" }));
    expect(
      within(screen.getByRole("list", { name: "Tasks" })).getAllByRole("listitem"),
    ).toHaveLength(1);
  });

  it("completes a task with a note and the completion percentage updates live", async () => {
    const seen = serve();
    const user = userEvent.setup();
    renderWithIntl(<ChecklistPanel org={ORG} workerId={WORKER_ID} />);
    await user.click(
      await screen.findByRole("button", { name: "Complete “Signed offer letter on file”" }),
    );
    const dialog = screen.getByRole("dialog", { name: "Complete a task" });
    await user.type(within(dialog).getByLabelText("Note (optional)"), "Scanned to the file");
    await user.click(within(dialog).getByRole("button", { name: "Mark as done" }));
    await waitFor(() =>
      expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "50"),
    );
    expect(screen.getByText("Tasks complete: 2 of 4. (50%)")).toBeVisible();
    expect(screen.getByRole("status")).toHaveTextContent(
      "“Signed offer letter on file” done. Tasks complete: 2 of 4.",
    );
    expect(seen.actions[0]).toEqual({
      url: expect.stringContaining(`/checklists/${CHECKLIST}/items/offer_letter`),
      body: { action: "complete", note: "Scanned to the file" },
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Reopen “Signed offer letter on file”" }));
    await waitFor(() =>
      expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "25"),
    );
  });

  it("asks why a task is skipped and shows the server's refusal", async () => {
    const seen = serve();
    const user = userEvent.setup();
    renderWithIntl(<ChecklistPanel org={ORG} workerId={WORKER_ID} />);
    await user.click(await screen.findByRole("button", { name: "Skip “First-week plan shared”" }));
    const dialog = screen.getByRole("dialog", { name: "Skip a task" });
    await user.click(within(dialog).getByRole("button", { name: "Skip the task" }));
    expect(within(dialog).getByText("Say why the task is skipped.")).toBeVisible();
    expect(seen.actions).toHaveLength(0);
    await user.type(within(dialog).getByLabelText("Why is it skipped? (required)"), "nope");
    await user.click(within(dialog).getByRole("button", { name: "Skip the task" }));
    await waitFor(() => expect(seen.actions).toHaveLength(1));
    expect(within(dialog).getByText("Say why the task is skipped.")).toBeVisible();
    await user.clear(within(dialog).getByLabelText("Why is it skipped? (required)"));
    await user.type(within(dialog).getByLabelText("Why is it skipped? (required)"), "Remote start");
    await user.click(within(dialog).getByRole("button", { name: "Skip the task" }));
    const row = await screen.findByRole("listitem", { name: /First-week plan shared/ });
    await waitFor(() => expect(within(row).getByText("↷ Skipped")).toBeVisible());
    expect(within(row).getByText("Remote start")).toBeVisible();
  });

  it("is read-only without edit access and offers a picker for several checklists", async () => {
    const offboarding = checklist({
      id: "00000000-0000-4000-8000-0000000000c2",
      kind: "offboarding",
      name: "Standard offboarding",
      anchor_date: "2026-12-18",
    });
    serve(checklist(), [offboarding]);
    const user = userEvent.setup();
    renderWithIntl(<ChecklistPanel org={ORG} workerId={WORKER_ID} canEdit={false} />);
    expect(await screen.findByText(/changing tasks needs HR access/)).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Complete/ })).toBeNull();
    await user.selectOptions(screen.getByLabelText("Checklist"), offboarding.id);
    expect(await screen.findByText(/on the last day, 18 Dec 2026/)).toBeVisible();
  });

  it("shows the empty and error states", async () => {
    vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: { results: [] } }))));
    const { unmount } = renderWithIntl(<ChecklistPanel org={ORG} workerId={WORKER_ID} />);
    expect(await screen.findByText(/No checklist yet/)).toBeVisible();
    unmount();
    vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ status: 500, body: {} }))));
    renderWithIntl(<ChecklistPanel org={ORG} workerId={WORKER_ID} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("couldn't be loaded");
  });

  it("renders in French", async () => {
    serve();
    render(
      <IntlWrapper locale="fr-CA" messages={frCA}>
        <ChecklistPanel org={ORG} workerId={WORKER_ID} />
      </IntlWrapper>,
    );
    expect(await screen.findByRole("group", { name: "Afficher" })).toBeVisible();
    expect(screen.getByText("⚠ En retard de 2 jours")).toBeVisible();
  });
});
