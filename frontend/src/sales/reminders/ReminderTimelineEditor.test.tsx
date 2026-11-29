import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { ScheduleInput } from "./api";
import { OPTIONS, ORG, preview, schedule } from "./fixtures";
import { ReminderTimelineEditor } from "./ReminderTimelineEditor";

/**
 * D-07-T10 — the timeline editor: steps before and after the due date on a line and in a list;
 * "Add a step" puts a −7 step in place (with the before-due message), the arrow keys move a step,
 * a step already on that day is refused, the preview renders the step's message with a real
 * invoice (English or French), and Save sends every step in one PATCH.
 */
afterEach(() => vi.unstubAllGlobals());

function serve() {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        if (url.includes("/reminders/preview")) {
          const query = new URL(url, "http://x").searchParams;
          return {
            body: preview(
              Number(query.get("offset_days")),
              query.get("template") ?? "",
              query.get("language") || "en-ca",
            ),
          };
        }
        if (method === "PATCH") {
          const sent = body as ScheduleInput;
          return { body: { ...schedule(), ...sent, options: OPTIONS } };
        }
        return { body: { results: [schedule()], options: OPTIONS } };
      }),
    ),
  );
  return calls;
}

it("adds a −7 step, previews it with a real invoice and saves every step", async () => {
  const calls = serve();
  renderWithIntl(<ReminderTimelineEditor org={ORG} />);
  expect(await screen.findByRole("heading", { name: "Invoice reminders" })).toBeVisible();
  expect(screen.getAllByRole("slider")).toHaveLength(4);

  await userEvent.click(screen.getByRole("button", { name: "Add step" }));
  expect(screen.getByRole("slider", { name: "Step: 7 days before the due date" })).toBeVisible();
  const added = screen.getByText("7 days before the due date", { selector: "[data-step-when]" });
  const row = added.closest("li")!;
  expect(
    within(row).getByRole("combobox", { name: "Message — 7 days before the due date" }),
  ).toHaveValue("invoice_reminder_before_due");

  // The new step's preview, with a real invoice.
  const panel = screen.getByRole("region", { name: "Preview: 7 days before the due date" });
  expect(await within(panel).findByText("Invoice INV-0042 is due soon")).toBeVisible();
  expect(within(panel).getByText("With invoice INV-0042 for Maple Dental")).toBeVisible();
  await userEvent.selectOptions(within(panel).getByRole("combobox", { name: "Language" }), "fr-ca");
  expect(await within(panel).findByText("La facture INV-0042 arrive à échéance")).toBeVisible();

  // Already there: refused.
  await userEvent.click(screen.getByRole("button", { name: "Add step" }));
  expect(screen.getByRole("alert")).toHaveTextContent(
    "There's already a step on that day by that channel.",
  );

  expect(screen.getByText("Unsaved changes")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Save schedule" }));
  expect(await screen.findByText("Schedule saved.")).toBeVisible();
  const patch = calls.find((c) => c.method === "PATCH")!;
  expect((patch.body as ScheduleInput).steps!.map((s) => s.offset_days)).toEqual([
    -7, 0, 7, 14, 30,
  ]);
});

it("moves a step with the arrow keys and removes one", async () => {
  const calls = serve();
  renderWithIntl(<ReminderTimelineEditor org={ORG} />);
  const marker = await screen.findByRole("slider", { name: "Step: 7 days after the due date" });
  fireEvent.keyDown(marker, { key: "ArrowRight" });
  expect(screen.getByRole("slider", { name: "Step: 8 days after the due date" })).toBeVisible();
  fireEvent.keyDown(screen.getByRole("slider", { name: "Step: 8 days after the due date" }), {
    key: "ArrowLeft",
    shiftKey: true,
  });
  expect(screen.getByRole("slider", { name: "Step: 1 day after the due date" })).toBeVisible();
  await userEvent.click(
    screen.getByRole("button", { name: "Remove the step 14 days after the due date" }),
  );
  expect(screen.getAllByRole("slider")).toHaveLength(3);
  await userEvent.click(screen.getByRole("switch", { name: /Send reminders/ }));
  await userEvent.click(screen.getByRole("button", { name: "Save schedule" }));
  await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
  const body = calls.find((c) => c.method === "PATCH")!.body as ScheduleInput;
  expect(body.steps!.map((s) => s.offset_days)).toEqual([0, 1, 30]);
  expect(body.is_active).toBe(false);
});

it("says when the schedule can't be loaded", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ status: 500, body: {} }))));
  renderWithIntl(<ReminderTimelineEditor org={ORG} />);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "The reminder schedule couldn't be loaded. Try again.",
  );
});
