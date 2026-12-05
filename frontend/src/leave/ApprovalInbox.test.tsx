import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import frCA from "../../messages/fr-CA.json";
import type { InboxAnswer } from "./api";
import { ApprovalInbox } from "./ApprovalInbox";
import { inbox, inboxRows, ORG, request } from "./fixtures";

/**
 * M-03-T13 — the approval inbox: tabs with counts (All pending for HR only), rows with type icon
 * + name, working days, balance after, flags (overlap, negative balance within policy, holiday
 * not counted); **10 requests approved in one action** (one POST with the 10 ids); refusals
 * listed; reject needs a reason and sends it; keyboard (↑ ↓, Space, Shift+↓, A, R); decided tab;
 * axe clean; French.
 */
afterEach(() => vi.unstubAllGlobals());

interface Seen {
  urls: string[];
  posts: { ids: string[]; decision: string; reason: string }[];
}

function serve(
  answers: { first?: InboxAnswer; after?: InboxAnswer; failed?: string[] } = {},
): Seen {
  const seen: Seen = { urls: [], posts: [] };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        seen.urls.push(url);
        if (url.includes("/leave/requests/decisions")) {
          const body = JSON.parse(String(init?.body)) as Seen["posts"][number];
          seen.posts.push(body);
          const failed = answers.failed ?? [];
          return {
            body: {
              decision: body.decision,
              decided: body.ids.filter((id) => !failed.includes(id)),
              failed: failed.map((id) => ({
                id,
                code: "leave.request.balance",
                detail: "This request takes 7 days and only 5 are available.",
              })),
            },
          };
        }
        if (url.includes("tab=decided"))
          return {
            body: inbox({
              tab: "decided",
              results: inboxRows(1).map((r) => ({
                ...r,
                status: "rejected" as const,
                decision_reason: "Year-end inventory count",
              })),
            }),
          };
        if (url.includes("tab=all")) return { body: inbox({ tab: "all", results: inboxRows(14) }) };
        return {
          body: seen.posts.length
            ? (answers.after ?? inbox({ results: [] }))
            : (answers.first ?? inbox()),
        };
      }),
    ),
  );
  return seen;
}

it("approves 10 requests in one action", async () => {
  const seen = serve();
  renderWithIntl(<ApprovalInbox org={ORG} />);
  const table = await screen.findByRole("table", { name: "Leave requests" });
  expect(screen.getByRole("tab", { name: "Waiting for me (10)" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  expect(screen.getByRole("tab", { name: "All pending (14)" })).toBeInTheDocument();
  expect(within(table).getAllByRole("row")).toHaveLength(11);
  // flags in words
  expect(
    within(table).getByText("Overlaps: Maya Chen, Omar Haddad also away (Sales)"),
  ).toBeInTheDocument();
  expect(within(table).getByText("Negative balance (policy allows −5)")).toBeInTheDocument();
  expect(within(table).getByText("Family Day (Feb 15) not counted")).toBeInTheDocument();
  expect(within(table).getByText("-2 days")).toHaveClass("text-fg-danger");
  await expectNoAxeViolations();
  const user = userEvent.setup();
  await user.click(screen.getByRole("checkbox", { name: "Select every request" }));
  expect(screen.getByText("10 selected")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Approve (10)" }));
  expect(await screen.findByText("10 requests approved.")).toBeInTheDocument();
  expect(seen.posts).toHaveLength(1); // one action, one request
  expect(seen.posts[0]).toEqual({
    ids: inboxRows(10).map((r) => r.id),
    decision: "approve",
    reason: "",
  });
  expect(await screen.findByText(/Nothing waiting/)).toBeInTheDocument();
});

it("lists the refusals of a bulk approval and keeps them selected", async () => {
  const rows = inboxRows(3);
  serve({
    failed: [rows[2]!.id],
    after: inbox({ results: [rows[2]!] }),
    first: inbox({ results: rows }),
  });
  renderWithIntl(<ApprovalInbox org={ORG} />);
  await screen.findByRole("table");
  const user = userEvent.setup();
  await user.click(screen.getByRole("checkbox", { name: "Select every request" }));
  await user.click(screen.getByRole("button", { name: "Approve (3)" }));
  expect(await screen.findByText("2 requests approved.")).toBeInTheDocument();
  expect(screen.getByText("1 request wasn't decided:")).toBeInTheDocument();
  expect(
    screen.getByText("Maya Chen: This request takes 7 days and only 5 are available."),
  ).toBeInTheDocument();
  expect(await screen.findByText("1 selected")).toBeInTheDocument();
});

it("rejects the selection with a required reason", async () => {
  const seen = serve();
  renderWithIntl(<ApprovalInbox org={ORG} />);
  await screen.findByRole("table");
  const user = userEvent.setup();
  await user.click(screen.getByRole("checkbox", { name: /^Select Omar Haddad/ }));
  await user.click(screen.getByRole("checkbox", { name: /^Select Lucie Tremblay/ }));
  await user.click(screen.getByRole("button", { name: "Reject…" }));
  const dialog = await screen.findByRole("dialog", { name: "Reject 2 requests" });
  expect(dialog).toHaveTextContent("Omar Haddad, Lucie Tremblay (the selection)");
  await user.click(within(dialog).getByRole("button", { name: "Reject" }));
  expect(within(dialog).getByText(/Say why the requests are rejected/)).toBeInTheDocument();
  expect(seen.posts).toHaveLength(0);
  await user.type(
    within(dialog).getByLabelText(/Reason/),
    "Year-end inventory count — please pick January",
  );
  await user.click(within(dialog).getByRole("button", { name: "Reject" }));
  expect(await screen.findByText("2 requests rejected.")).toBeInTheDocument();
  expect(seen.posts[0]).toEqual({
    ids: [inboxRows()[0]!.id, inboxRows()[1]!.id],
    decision: "reject",
    reason: "Year-end inventory count — please pick January",
  });
});

it("works from the keyboard: arrows, Space, Shift+↓, A and R", async () => {
  const seen = serve();
  renderWithIntl(<ApprovalInbox org={ORG} />);
  await screen.findByRole("table");
  const user = userEvent.setup();
  const row = (n: number) => document.querySelectorAll<HTMLElement>("tbody tr")[n]!;
  expect(row(0)).toHaveAttribute("tabindex", "0");
  row(0).focus();
  await user.keyboard(" ");
  expect(row(0)).toHaveAttribute("aria-selected", "true");
  await user.keyboard("{Shift>}{ArrowDown}{ArrowDown}{/Shift}");
  expect(row(2)).toHaveFocus();
  expect(screen.getByText("3 selected")).toBeInTheDocument();
  await user.keyboard("{ArrowDown}");
  expect(row(3)).toHaveFocus();
  expect(row(3)).toHaveAttribute("aria-selected", "false");
  await user.keyboard("r");
  expect(await screen.findByRole("dialog", { name: "Reject 3 requests" })).toBeInTheDocument();
  await user.keyboard("{Escape}");
  row(3).focus();
  await user.keyboard("a");
  await waitFor(() => expect(seen.posts).toHaveLength(1));
  expect(seen.posts[0]!.ids).toHaveLength(3);
  expect(seen.posts[0]!.decision).toBe("approve");
});

it("shows the decided tab and hides All pending from non-HR", async () => {
  serve({
    first: inbox({
      is_hr: false,
      results: [{ ...inboxRows(1)[0]!, ...request({ id: inboxRows(1)[0]!.id }) }],
    }),
  });
  renderWithIntl(<ApprovalInbox org={ORG} />);
  await screen.findByRole("table");
  expect(screen.queryByRole("tab", { name: /All pending/ })).toBeNull();
  await userEvent.click(screen.getByRole("tab", { name: "Decided" }));
  const table = await screen.findByRole("table");
  await waitFor(() =>
    expect(within(table).getByText("Rejected — Year-end inventory count")).toBeInTheDocument(),
  );
  expect(screen.queryByRole("checkbox")).toBeNull();
  expect(screen.getByText(/Your own requests aren't listed/)).toBeInTheDocument();
});

it("renders in Canadian French", async () => {
  serve();
  render(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <ApprovalInbox org={ORG} />
    </IntlWrapper>,
  );
  expect(
    await screen.findByRole("heading", { name: "Approbation des congés", level: 1 }),
  ).toBeInTheDocument();
  expect(screen.getByRole("tab", { name: "En attente de moi (10)" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("checkbox", { name: "Sélectionner toutes les demandes" }));
  expect(screen.getByRole("button", { name: "Approuver (10)" })).toBeInTheDocument();
});
