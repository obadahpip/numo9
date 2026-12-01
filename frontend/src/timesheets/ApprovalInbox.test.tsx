import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { ApprovalInbox } from "./ApprovalInbox";
import type { TimeEntry } from "./api";
import { ALEX, DANA, JO, ORG, entryPage, timeEntry } from "./fixtures";

/**
 * J-02-T10 — approval inbox: bulk approve 50 entries in one action; reject with a reason (one for
 * the selection, or per row); own time never selectable; unapprove.
 */
interface Sent {
  url: string;
  method: string;
  body: Record<string, unknown> | null;
}

const waiting = (n: number, over: Partial<TimeEntry> = {}) =>
  timeEntry({
    user: n % 2 ? ALEX : JO,
    minutes: 30,
    status: "submitted",
    status_label: "Submitted",
    can_edit: false,
    can_approve: true,
    blocked: null,
    ...over,
  });

function serve(rows: TimeEntry[]) {
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const call = {
          url,
          method: init?.method ?? "GET",
          body: init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null,
        };
        sent.push(call);
        const ids = (call.body?.ids as string[] | undefined) ?? [];
        const done = rows.filter((e) => ids.includes(e.id));
        if (url.endsWith("/approve")) {
          return { body: { approved: done.length, minutes: 0, entries: done, skipped: [] } };
        }
        if (url.endsWith("/reject")) {
          return { body: { rejected: done.length, minutes: 0, entries: done, skipped: [] } };
        }
        if (url.endsWith("/unapprove")) {
          return { body: { unapproved: done.length, minutes: 0, entries: done, skipped: [] } };
        }
        const status = new URL(url, "http://x").searchParams.get("status");
        const shown = rows.filter((e) => e.status === status);
        return {
          body: entryPage(shown, {
            counts: { draft: 0, submitted: 50, approved: 3, rejected: 0, billed: 0 },
            count: shown.length,
            can_approve: true,
            can_view_all: true,
          }),
        };
      }),
    ),
  );
  return sent;
}

describe("ApprovalInbox (J-02-T10)", () => {
  it("approves 50 entries in one action", async () => {
    const rows = Array.from({ length: 50 }, (_, i) => waiting(i));
    const sent = serve(rows);
    const { container } = renderWithIntl(<ApprovalInbox org={ORG} />);
    const all = await screen.findByRole("checkbox", { name: "Select every entry on the page" });
    expect(screen.getByRole("button", { name: "Waiting 50" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await expectNoAxeViolations(container);
    await userEvent.click(all);
    expect(screen.getByRole("region", { name: "50 selected · 25:00 h" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Approve 50" }));
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent("50 entries approved."),
    );
    const approvals = sent.filter((s) => s.url.endsWith("/time-entries/approve"));
    expect(approvals).toHaveLength(1);
    expect(approvals[0]!.body!.ids).toHaveLength(50);
  });

  it("rejects one row with its reason, and the selection with one reason", async () => {
    const rows = [waiting(1), waiting(2), waiting(3)];
    const sent = serve(rows);
    renderWithIntl(<ApprovalInbox org={ORG} />);
    const first = (await screen.findAllByRole("row"))[1]!;
    await userEvent.click(within(first).getByRole("button", { name: "Reject" }));
    await userEvent.click(within(first).getByRole("button", { name: "Reject entry" }));
    expect(
      screen.getByText("Say why the time is rejected: the person sees the reason."),
    ).toBeInTheDocument();
    await userEvent.type(within(first).getByRole("textbox", { name: "Reason" }), "Wrong day");
    await userEvent.click(within(first).getByRole("button", { name: "Reject entry" }));
    await waitFor(() => expect(sent.some((s) => s.url.endsWith("/reject"))).toBe(true));
    expect(sent.find((s) => s.url.endsWith("/reject"))!.body).toEqual({
      ids: [rows[0]!.id],
      reasons: { [rows[0]!.id]: "Wrong day" },
    });
    // Tick two rows and reject them with one reason.
    const boxes = await screen.findAllByRole("checkbox", { name: /^Select (Alex|Jo)/ });
    await userEvent.click(boxes[1]!);
    await userEvent.click(boxes[2]!);
    await userEvent.click(screen.getByRole("button", { name: "Reject…" }));
    const dialog = await screen.findByRole("dialog", { name: "Reject 2 entries" });
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Reason" }), "Missing notes");
    await userEvent.click(within(dialog).getByRole("button", { name: "Reject" }));
    await waitFor(() => expect(sent.filter((s) => s.url.endsWith("/reject"))).toHaveLength(2));
    const bulk = sent.filter((s) => s.url.endsWith("/reject"))[1]!.body!;
    expect(bulk.reason).toBe("Missing notes");
    expect(bulk.ids).toHaveLength(2);
  });

  it("never lets an approver select their own time", async () => {
    serve([waiting(1), waiting(2, { user: DANA, can_approve: false, blocked: "self" })]);
    renderWithIntl(<ApprovalInbox org={ORG} />);
    expect(await screen.findByText("Your own time — someone else approves it")).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: /Select Dana Lee/ })).toBeNull();
    await userEvent.click(screen.getByRole("checkbox", { name: "Select every entry on the page" }));
    expect(screen.getByRole("button", { name: "Approve 1" })).toBeInTheDocument();
  });

  it("unapproves approved time", async () => {
    const approved = timeEntry({ status: "approved", status_label: "Approved", can_edit: false });
    const sent = serve([approved]);
    renderWithIntl(<ApprovalInbox org={ORG} />);
    await userEvent.click(await screen.findByRole("button", { name: "Approved 3" }));
    await userEvent.click(await screen.findByRole("button", { name: "Unapprove" }));
    await waitFor(() => expect(sent.some((s) => s.url.endsWith("/unapprove"))).toBe(true));
    expect(sent.find((s) => s.url.endsWith("/unapprove"))!.body).toEqual({ ids: [approved.id] });
  });

  it("explains an empty inbox", async () => {
    serve([]);
    renderWithIntl(<ApprovalInbox org={ORG} />);
    expect(await screen.findByText("Nothing waiting for approval")).toBeInTheDocument();
  });
});
