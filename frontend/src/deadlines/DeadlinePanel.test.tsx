import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { DeadlinePanel } from "./DeadlinePanel";
import { DeadlinesPage } from "./DeadlinesPage";
import { DEADLINES, deadline, json, list, MAPLE, PRACTICE } from "./fixtures";

/**
 * O-04-T15 — side panel with actions and the risk badge [E3] (wireframe o04-632). Acceptance: the
 * actions open the right screens — Open return → the return (or slips / corporate) screen, Pay →
 * G-09 tax payments for the obligation, Open engagement → the O-02 engagement; each shown only
 * when it applies. Also: the roll explained, the risk reasons, custom entries edited / deleted,
 * the iCal feed created (link shown once) and revoked.
 */

afterEach(() => vi.restoreAllMocks());

function panel(overrides = {}) {
  const onClose = vi.fn();
  const onChanged = vi.fn();
  const view = renderWithIntl(
    <DeadlinePanel
      practice={PRACTICE}
      deadline={deadline(overrides)}
      onClose={onClose}
      onChanged={onChanged}
    />,
  );
  return { ...view, onClose, onChanged };
}

const href = (name: string) => screen.getByRole("link", { name }).getAttribute("href");

it("a GST/HST payment: due time, roll, amount, risk, Open return and Pay → G-09", async () => {
  const { baseElement } = panel(DEADLINES[2]);
  const dialog = await screen.findByRole("dialog", { name: "GST/HST payment" });
  expect(within(dialog).getByText(/11:59 p\.m\. \(America\/Toronto\)/)).toBeVisible();
  expect(within(dialog).getByText(/weekend: due the next business day/)).toBeVisible();
  expect(within(dialog).getByText("$12,904.00")).toBeVisible();
  expect(within(dialog).getByText("At risk")).toBeVisible();
  expect(within(dialog).getByText("Due within 7 days.")).toBeVisible();
  expect(within(dialog).getByText(/Work not started/)).toBeVisible();
  expect(href("Open return")).toBe(`/o/${MAPLE}/tax/returns`);
  expect(href("Pay")).toBe(`/o/${MAPLE}/tax/payments?obligation=o1`);
  expect(screen.queryByRole("link", { name: "Open engagement" })).toBeNull();
  expect(within(dialog).getByText(/change it at its source/)).toBeVisible();
  expect(within(dialog).queryByRole("button", { name: "Delete" })).toBeNull(); // derived
  await expectNoAxeViolations(baseElement);
});

it("an engagement opens the O-02 engagement; a return has no Pay", () => {
  panel({
    type: "engagement",
    actions: {
      open_return: null,
      pay: null,
      open_engagement: `/p/${PRACTICE}/engagements/e1`,
      source: `/p/${PRACTICE}/engagements/e1`,
    },
  });
  expect(href("Open engagement")).toBe(`/p/${PRACTICE}/engagements/e1`);
  expect(screen.queryByRole("link", { name: "Pay" })).toBeNull();
  expect(screen.queryByRole("link", { name: "Open return" })).toBeNull();
});

it("a payroll remittance pays through G-09 and links its record", () => {
  panel(DEADLINES[0]);
  expect(href("Pay")).toBe(`/o/${MAPLE}/tax/payments`);
  expect(href("Open the record")).toBe(`/o/${MAPLE}/payroll/remittances`);
  expect(screen.getByText("The due date has passed.")).toBeVisible();
});

it("a custom entry is edited and deleted from the panel", async () => {
  const sent: { method: string; body: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname.endsWith("/csrf")) return json({ csrfToken: "t" });
    sent.push({
      method: init?.method ?? "GET",
      body: init?.body ? JSON.parse(String(init.body)) : null,
    });
    return init?.method === "DELETE" ? new Response(null, { status: 204 }) : json(DEADLINES[3]);
  });
  const user = userEvent.setup();
  const { onChanged } = panel(DEADLINES[3]);
  const title = await screen.findByLabelText("Title");
  await user.clear(title);
  await user.type(title, "Call Ana");
  await user.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
  expect(sent[0]).toEqual({
    method: "PATCH",
    body: { title: "Call Ana", due_date: "2026-08-10", note: "Bring the GIFI" },
  });
  await user.click(screen.getByRole("button", { name: "Delete" }));
  await waitFor(() => expect(onChanged).toHaveBeenCalledTimes(2));
  expect(sent[1]!.method).toBe("DELETE");
});

it("the page: open a row → panel; Esc closes; iCal link shown once, then revoked", async () => {
  let live = false;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://numo9.test");
    const method = init?.method ?? "GET";
    if (url.pathname.endsWith("/csrf")) return json({ csrfToken: "t" });
    if (url.pathname === "/api/v1/practice/deadlines") return json(list());
    if (url.pathname === "/api/v1/practice/groups") return json({ groups: [] });
    if (url.pathname === "/api/v1/practice/deadlines/ical") {
      if (method === "POST") {
        live = true;
        return json(
          {
            live: true,
            created_at: "2026-07-20T15:00:00Z",
            hint: "x9Zq",
            last_used_at: null,
            url: "https://app.numo9.ca/ical/abcdefghijklmnopqrstuvwxyz0123456789ABCx9Zq.ics",
          },
          201,
        );
      }
      if (method === "DELETE") {
        live = false;
        return new Response(null, { status: 204 });
      }
      return json({ live, created_at: null, hint: "", last_used_at: null, url: null });
    }
    return json({}, 404);
  });
  const user = userEvent.setup();
  renderWithIntl(<DeadlinesPage practice={PRACTICE} />);
  const row = (await screen.findAllByRole("button", { name: /Payroll remittance, Maple/ }))[0]!;
  await user.click(row);
  expect(await screen.findByRole("dialog", { name: "Payroll remittance" })).toBeVisible();
  await user.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.getByText("No feed yet.")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Create a feed link" }));
  const link = await screen.findByLabelText(/Your feed link/);
  expect((link as HTMLInputElement).value).toMatch(/\/ical\/.+\.ics$/);
  expect(screen.getByText(/ending in …x9Zq is live/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Revoke the link" }));
  expect(await screen.findByText("The link is revoked.")).toBeVisible();
  expect(screen.queryByLabelText(/Your feed link/)).toBeNull();
});
