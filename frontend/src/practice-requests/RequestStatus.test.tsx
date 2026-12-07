import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { DocRequestDetail } from "./api";
import { detail, item, json, REQUEST } from "./fixtures";
import { RequestStatus, reviewActions } from "./RequestStatus";

/**
 * O-03-T10 — the accountant's request status view (wireframe o03-621). Acceptance: Accept
 * updates the completion bar in place (no reload). Also: status chips as text, the latest file
 * with version / uploader / earlier versions, review actions only where the item allows them,
 * reject needs a comment, the server's refusal is shown, cancel asks for a reason.
 */

afterEach(() => vi.restoreAllMocks());

const accepted: DocRequestDetail = detail({
  progress: {
    ...detail().progress,
    done: 1,
    required_done: 1,
    percent: 50,
    uploaded: 0,
    accepted: 1,
  },
  items: detail().items.map((row) =>
    row.id === "i2" ? { ...row, status: "accepted", status_label: "Accepted" } : row,
  ),
});

function mockApi(answers: Record<string, (body: Record<string, unknown>) => Response>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.includes("/auth/csrf")) return json({ csrfToken: "t" });
    const method = (init?.method ?? "GET").toUpperCase();
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
    const answer = answers[`${method} ${url}`];
    return answer ? answer(body) : json({ detail: "unexpected" }, 500);
  });
}

it("offers only the moves each item allows", () => {
  expect(reviewActions(item({ status: "uploaded" }), true)).toEqual(["accept", "reject", "na"]);
  expect(reviewActions(item({ status: "pending" }), true)).toEqual(["na"]);
  expect(reviewActions(item({ status: "na" }), true)).toEqual(["reopen", "reject"]);
  expect(reviewActions(item({ status: "accepted" }), true)).toEqual(["reject"]);
  expect(reviewActions(item({ status: "uploaded" }), false)).toEqual([]); // not sent / closed
});

it("accept updates the completion bar in place", async () => {
  const base = `/api/v1/practice/document-requests/${REQUEST}`;
  const fetch = mockApi({
    [`GET ${base}`]: () => json(detail()),
    [`POST ${base}/items/i2/review`]: (body) =>
      body.action === "accept" ? json(accepted) : json({ detail: "no" }, 400),
  });
  const user = userEvent.setup();
  const { container } = renderWithIntl(<RequestStatus requestId={REQUEST} />);
  await screen.findByRole("heading", { level: 1, name: "Year-end 2026 documents" });
  const bar = screen.getByRole("progressbar", { name: "Completion" });
  expect(bar).toHaveAttribute("aria-valuenow", "0");
  expect(screen.getByText("0 % · 0 of 2 required items accepted or not applicable")).toBeVisible();
  const row = container.querySelector('[data-row="i2"]') as HTMLElement;
  expect(within(row).getByText("Uploaded")).toBeVisible();
  expect(within(row).getByText("td-dec.pdf · version 2 · Ana Owner")).toBeVisible();
  expect(within(row).getByText("1 earlier version kept")).toBeVisible();
  // Pending item: only N/A; nothing to accept.
  const pending = container.querySelector('[data-row="i1"]') as HTMLElement;
  expect(within(pending).queryByRole("button", { name: /Accept/ })).toBeNull();
  expect(
    within(pending).getByRole("button", { name: "Mark “T4 slips” not applicable" }),
  ).toBeVisible();
  await expectNoAxeViolations(container);

  await user.click(screen.getByRole("button", { name: "Accept “December bank statements”" }));
  await waitFor(() => expect(bar).toHaveAttribute("aria-valuenow", "50"));
  expect(screen.getByText("50 % · 1 of 2 required items accepted or not applicable")).toBeVisible();
  expect(within(row).getByText("Accepted")).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent(
    "“December bank statements”: Accepted. Completion 50 %.",
  );
  // In place: one GET only.
  const reads = fetch.mock.calls.filter(
    ([url, init]) => String(url) === base && (init?.method ?? "GET") === "GET",
  );
  expect(reads).toHaveLength(1);
});

it("reject asks for a comment; refusals are shown; cancel asks why", async () => {
  const base = `/api/v1/practice/document-requests/${REQUEST}`;
  mockApi({
    [`GET ${base}`]: () => json(detail()),
    [`POST ${base}/items/i2/review`]: (body) =>
      body.action === "reject"
        ? json(
            {
              detail: "You uploaded this file: someone else must accept it.",
              code: "practice.request.own_upload",
            },
            409,
          )
        : json({}, 500),
    [`POST ${base}/cancel`]: () =>
      json(
        detail({ status: "cancelled", status_label: "Cancelled", cancelled_reason: "Client left" }),
      ),
  });
  const user = userEvent.setup();
  renderWithIntl(<RequestStatus requestId={REQUEST} />);
  await screen.findByRole("heading", { level: 1 });
  await user.click(screen.getByRole("button", { name: "Reject “December bank statements”" }));
  const dialog = await screen.findByRole("dialog", { name: "Reject “December bank statements”" });
  const confirm = within(dialog).getByRole("button", { name: "Reject" });
  expect(confirm).toBeDisabled();
  await user.type(within(dialog).getByLabelText("Comment for the client (required)"), "Page 2");
  await user.click(confirm);
  expect(await within(dialog).findByRole("alert")).toHaveTextContent(
    "You uploaded this file: someone else must accept it.",
  );
  await user.click(within(dialog).getByRole("button", { name: "Keep it" }));
  await user.click(screen.getByRole("button", { name: "Cancel request…" }));
  const cancel = await screen.findByRole("dialog", { name: "Cancel REQ-0001" });
  await user.type(within(cancel).getByLabelText("Why is it cancelled? (required)"), "Client left");
  await user.click(within(cancel).getByRole("button", { name: "Cancel the request" }));
  expect(await screen.findByText("Cancelled: Client left")).toBeVisible();
  expect(screen.queryByRole("button", { name: /Accept/ })).toBeNull(); // closed: no review
});
