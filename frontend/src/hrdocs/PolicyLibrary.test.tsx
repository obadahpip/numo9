import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import type { PolicyDetail } from "./api";
import { CONDUCT, HARASSMENT, ORG, SAFETY } from "./fixtures";
import { PolicyLibrary } from "./PolicyLibrary";

/**
 * M-05-T09 — the policy library: the acknowledged count and percent shown as the server computes
 * them (count, percent, bar value, ✓ at 100 %); Remind posts and shows how many were reminded
 * with the refreshed numbers; the outstanding list explains each person; publishing a draft asks
 * for confirmation with the reset warning and shows the reset percentage; a new policy is created
 * as a draft; accessibility.
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  method: string;
  url: string;
  body: Record<string, unknown> | undefined;
}

function serve(overrides: (call: Call) => { status?: number; body: unknown } | null = () => null) {
  const calls: Call[] = [];
  const all: Record<string, PolicyDetail> = {
    [HARASSMENT.id]: HARASSMENT,
    [SAFETY.id]: SAFETY,
    [CONDUCT.id]: CONDUCT,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const call: Call = {
          method: init?.method ?? "GET",
          url,
          body: init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : undefined,
        };
        calls.push(call);
        const custom = overrides(call);
        if (custom) return custom;
        if (url.endsWith("/policies") && call.method === "GET")
          return { body: { results: [CONDUCT, SAFETY, HARASSMENT] } };
        const detail = /\/policies\/([0-9a-f-]+)$/.exec(url);
        if (detail && call.method === "GET") return { body: all[detail[1]!] };
        if (url.endsWith("/departments")) return { body: { results: [] } };
        return { status: 404, body: {} };
      }),
    ),
  );
  return calls;
}

const rowOf = (title: string) =>
  screen.getByRole("rowheader", { name: title }).closest("tr") as HTMLElement;

test("the acknowledgement percent is shown exactly as computed, with ✓ at 100 %", async () => {
  serve();
  renderWithIntl(<PolicyLibrary org={ORG} />);
  await screen.findByRole("table");
  const harassment = rowOf("Workplace harassment and violence");
  expect(within(harassment).getByText("37 of 42 (88 %)")).toBeInTheDocument();
  const bar = within(harassment).getByRole("progressbar", {
    name: "Workplace harassment and violence: 88 % acknowledged",
  });
  expect(bar).toHaveAttribute("aria-valuenow", "88");
  expect(within(harassment).getByRole("button", { name: /^Remind 5/ })).toBeInTheDocument();
  const safety = rowOf("Health and safety");
  expect(within(safety).getByText("42 of 42 (100 %) ✓")).toBeInTheDocument();
  expect(within(safety).queryByRole("button", { name: /Remind/ })).toBeNull();
  const conduct = rowOf("Code of conduct");
  expect(within(conduct).getByText("v3 · v4 draft")).toBeInTheDocument();
  expect(within(conduct).getByRole("button", { name: /^Publish v4…/ })).toBeInTheDocument();
});

test("remind posts and refreshes the numbers; the outstanding list explains each person", async () => {
  const after: PolicyDetail = {
    ...HARASSMENT,
    acknowledged: 38,
    percent: 90,
    outstanding: 4,
    not_acknowledged: HARASSMENT.not_acknowledged.slice(1),
  };
  const calls = serve((call) =>
    call.url.endsWith(`/policies/${HARASSMENT.id}/remind`)
      ? { body: { reminded: 4, policy: after } }
      : null,
  );
  renderWithIntl(<PolicyLibrary org={ORG} initial={HARASSMENT.id} />);
  const panel = await screen.findByRole("region", { name: "Workplace harassment and violence" });
  expect(await within(panel).findByText("Not acknowledged yet (5)")).toBeInTheDocument();
  const notes = within(panel)
    .getAllByRole("listitem")
    .map((li) => li.textContent);
  expect(notes).toContain("Arjun MehtaReminded 28 Nov 2026");
  expect(notes).toContain("Priya NairOn leave");
  expect(notes).toContain("Sofia RossiHired 1 Dec 2026 — not asked yet");
  expect(notes).toContain("v2 · 37 acknowledged before the next version · 4 Jan 2026");

  await userEvent.click(within(panel).getByRole("button", { name: "Send reminder to 5" }));
  await waitFor(() => expect(screen.getByText("4 reminders sent.")).toBeInTheDocument());
  const post = calls.find((c) => c.url.endsWith("/remind"))!;
  expect(post.method).toBe("POST");
  expect(
    within(rowOf("Workplace harassment and violence")).getByText("38 of 42 (90 %)"),
  ).toBeInTheDocument();
});

test("publishing a draft warns that acknowledgements reset, then shows the new percent", async () => {
  const published: PolicyDetail = {
    ...CONDUCT,
    current: { ...CONDUCT.draft!, status: "published", published_at: "2026-12-06T15:00:00Z" },
    draft: null,
    acknowledged: 0,
    percent: 0,
    outstanding: 42,
  };
  const calls = serve((call) => {
    if (call.method === "PATCH") return { body: { ...CONDUCT.draft, ...call.body } };
    if (call.url.endsWith(`/policy-versions/${CONDUCT.draft!.id}/publish`))
      return { body: published };
    return null;
  });
  renderWithIntl(<PolicyLibrary org={ORG} initial={CONDUCT.id} />);
  const panel = await screen.findByRole("region", { name: "Code of conduct" });
  const text = await within(panel).findByLabelText("Policy text");
  await userEvent.clear(text);
  await userEvent.type(text, "Be kind, honest and safe.");
  await userEvent.click(within(panel).getByRole("button", { name: "Publish v4…" }));
  const dialog = await screen.findByRole("dialog", {
    name: "Publish version 4 of Code of conduct?",
  });
  expect(dialog).toHaveTextContent(
    "⚠ Publishing resets acknowledgements: all 42 employees it applies to will be asked to acknowledge again.",
  );
  await userEvent.click(within(dialog).getByRole("button", { name: "Publish" }));
  await waitFor(() =>
    expect(
      screen.getByText("Version 4 published. Employees were asked to acknowledge it."),
    ).toBeInTheDocument(),
  );
  const saved = calls.find((c) => c.method === "PATCH")!;
  expect(saved.body).toMatchObject({ body: "Be kind, honest and safe." });
  expect(within(rowOf("Code of conduct")).getByText("0 of 42 (0 %)")).toBeInTheDocument();
});

test("a new policy is created as a draft; no axe violations", async () => {
  const made: PolicyDetail = {
    ...CONDUCT,
    id: "99999999-9999-4999-8999-999999999999",
    title: "Remote work",
    current: null,
    draft: { ...CONDUCT.draft!, version: 1, body: "Two days a week." },
    acknowledged: 0,
    percent: 0,
    outstanding: 0,
    versions: [],
  };
  const calls = serve((call) => {
    if (call.url.endsWith("/policies") && call.method === "POST")
      return { status: 201, body: made };
    if (call.url.endsWith(`/policies/${made.id}`)) return { body: made };
    return null;
  });
  const { container } = renderWithIntl(<PolicyLibrary org={ORG} />);
  await screen.findByRole("table");
  await expectNoAxeViolations(container);
  await userEvent.click(screen.getByRole("button", { name: "+ New policy" }));
  const dialog = await screen.findByRole("dialog", { name: "New policy" });
  await userEvent.type(within(dialog).getByLabelText("Title"), "Remote work");
  await userEvent.type(within(dialog).getByLabelText("Policy text"), "Two days a week.");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create draft" }));
  await waitFor(() =>
    expect(
      screen.getByText("Remote work created as a draft. Publish it when it's ready."),
    ).toBeInTheDocument(),
  );
  expect(calls.find((c) => c.method === "POST")!.body).toMatchObject({
    title: "Remote work",
    audience: "all_employees",
    departments: [],
    body: "Two days a week.",
  });
  expect(within(rowOf("Remote work")).getByText("Not published yet")).toBeInTheDocument();
});
