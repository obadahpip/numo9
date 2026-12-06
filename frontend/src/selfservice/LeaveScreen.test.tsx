import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { balance, POLICIES, preview, request, VACATION_ID } from "@/leave/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import frCA from "../../messages/fr-CA.json";
import { me, meFr, ORG } from "./fixtures";
import { LeaveScreen } from "./LeaveScreen";

/**
 * M-06-T09 — self-service leave with the M-03 components: your balance cards, your requests with
 * status chips and the approver's reason, cancel; Request time off opens the M-03 request modal
 * on the self-service endpoints — no employee picker, the live preview from /me/leave/preview,
 * the request submitted to /me/leave/requests (acceptance: request submitted); nothing goes to
 * the organisation's leave API; axe clean; French.
 */
afterEach(() => vi.unstubAllGlobals());

const SUBMITTED = request({ id: "00000000-0000-4000-8000-0000000007a1", status: "submitted" });
const REJECTED = request({
  id: "00000000-0000-4000-8000-0000000007a2",
  status: "rejected",
  start_date: "2026-03-02",
  end_date: "2026-03-02",
  days: "1",
  decision_reason: "Inventory count that day",
  allowed_actions: [],
});

function serve(who = me()) {
  const seen = { urls: [] as string[], posts: [] as { url: string; body: unknown }[] };
  let filed = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        seen.urls.push(url);
        if (init?.method === "POST") {
          seen.posts.push({ url, body: JSON.parse(String(init.body ?? "{}")) });
          if (url.endsWith("/me/leave/requests")) {
            filed = true;
            return { status: 201, body: SUBMITTED };
          }
          if (url.endsWith("/cancel")) return { body: { ...SUBMITTED, status: "cancelled" } };
        }
        if (url.endsWith(`/api/v1/o/${ORG}/me`)) return { body: who };
        if (url.includes("/me/leave/preview")) return { body: preview() };
        if (url.endsWith("/me/leave"))
          return {
            body: {
              as_of: "2026-12-06",
              policies: POLICIES,
              balances: [balance({ days: "8.5", pending: "1", available: "7.5" })],
              requests: filed ? [SUBMITTED, REJECTED] : [REJECTED],
            },
          };
        return { status: 404, body: {} };
      }),
    ),
  );
  return seen;
}

describe("Self-service LeaveScreen", () => {
  it("shows your balances and requests, and files a request for yourself", async () => {
    const seen = serve();
    const user = userEvent.setup();
    const { container } = renderWithIntl(<LeaveScreen org={ORG} />);
    expect(await screen.findByText("7.5 days available")).toBeInTheDocument();
    expect(screen.getByText("8.5 balance · 1 pending approval")).toBeInTheDocument();
    const rejected = container.querySelector("[data-request-row='rejected']") as HTMLElement;
    expect(rejected).toHaveTextContent("Rejected");
    expect(rejected).toHaveTextContent("Reason: Inventory count that day");
    await expectNoAxeViolations(container);

    await user.click(screen.getByRole("button", { name: "Request time off" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByLabelText("Employee")).toBeNull(); // no picker: it's you
    await within(dialog).findByRole("option", { name: "☀ Vacation (Ontario)" });
    await user.selectOptions(within(dialog).getByLabelText("Type"), VACATION_ID);
    fireEvent.change(within(dialog).getByLabelText("First day"), {
      target: { value: "2026-12-28" },
    });
    fireEvent.change(within(dialog).getByLabelText("Last day"), {
      target: { value: "2026-12-31" },
    });
    await waitFor(() => expect(seen.urls.some((u) => u.includes("/me/leave/preview"))).toBe(true));
    const submit = within(dialog).getByRole("button", { name: /Submit/ });
    await waitFor(() => expect(submit).toBeEnabled());
    await user.click(submit);
    await waitFor(() =>
      expect(seen.posts.map((p) => p.url)).toEqual([`/api/v1/o/${ORG}/me/leave/requests`]),
    );
    const body = seen.posts[0]!.body as Record<string, unknown>;
    expect(body).toMatchObject({
      policy: VACATION_ID,
      start_date: "2026-12-28",
      end_date: "2026-12-31",
      submit: true,
    });
    expect(body).not.toHaveProperty("worker");
    expect(await screen.findByText("Your request was sent for approval.")).toBeInTheDocument();
    expect(container.querySelector("[data-request-row='submitted']")).not.toBeNull();
    expect(seen.urls.some((u) => u.includes("/leave/policies") || u.includes("/people/"))).toBe(
      false,
    );
  });

  it("cancels a submitted request", async () => {
    const seen = serve();
    const user = userEvent.setup();
    renderWithIntl(<LeaveScreen org={ORG} />);
    await screen.findByText("7.5 days available");
    expect(screen.queryByRole("button", { name: "Cancel request" })).toBeNull(); // rejected: no
    seen.posts.length = 0;
    // A submitted request can be cancelled.
    vi.unstubAllGlobals();
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url, init) => {
          if (init?.method === "POST") {
            seen.posts.push({ url, body: {} });
            return { body: { ...SUBMITTED, status: "cancelled" } };
          }
          if (url.endsWith("/me/leave"))
            return {
              body: {
                as_of: "2026-12-06",
                policies: POLICIES,
                balances: [],
                requests: [SUBMITTED],
              },
            };
          return { body: me() };
        }),
      ),
    );
    renderWithIntl(<LeaveScreen org={ORG} />);
    await user.click(await screen.findByRole("button", { name: "Cancel request" }));
    await waitFor(() =>
      expect(seen.posts.map((p) => p.url)).toContain(
        `/api/v1/o/${ORG}/me/leave/requests/${SUBMITTED.id}/cancel`,
      ),
    );
    expect(await screen.findByText(/was cancelled/)).toBeInTheDocument();
  });

  it("reads in French", async () => {
    serve(meFr());
    renderWithIntl(
      <IntlWrapper locale="fr-CA" messages={frCA}>
        <LeaveScreen org={ORG} />
      </IntlWrapper>,
    );
    expect(await screen.findByText("7,5 jours disponibles")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Demander un congé" })).toBeInTheDocument();
  });
});
