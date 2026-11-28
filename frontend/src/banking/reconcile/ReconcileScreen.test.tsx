import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { bankAccount, ORG, serveJson } from "../fixtures";
import type { Match, ReconcileLine, ReconcileSettings, Suggestion } from "./api";
import { ReconcileScreen } from "./ReconcileScreen";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

/**
 * F-05-T12 — the two-pane reconcile screen: optional notice, progress ("1 of 4 lines
 * reconciled"), confidence chips, keyboard (J/K, Enter = OK, 1–4, F, S, Ctrl+Z), the Undo
 * snackbar (unreconcile with reason "Undone"), refusals shown plainly, and the screen hidden when
 * the account has reconciliation off.
 */
afterEach(() => {
  vi.unstubAllGlobals();
  push.mockReset();
});

const ID = bankAccount().id;
const BASE = `/api/v1/o/${ORG}/bank-accounts/${ID}`;

const line = (n: number, amount: string, over: Partial<ReconcileLine> = {}): ReconcileLine => ({
  id: `l${n}`,
  date: `2026-05-1${n}`,
  amount,
  description: `LINE ${n}`,
  payee: "",
  reference: n === 1 ? "8812-4410" : "",
  status: "uncoded",
  reconciled: false,
  match: null,
  ...over,
});

const ledgerSuggestion = (n: number, amount: string, score = 98): Suggestion => ({
  kind: "ledger",
  score,
  reasons: { amount: 40, date: 30, contact: 15, reference: 13 },
  amount,
  date: `2026-05-1${n}`,
  days_apart: 1,
  ledger_line: {
    ref: `j${n}:2`,
    journal: { id: `j${n}`, number: `JE-00001${n}` },
    line: 2,
    date: `2026-05-1${n}`,
    amount,
    kind: "receive",
    source: { type: "banking.banktransaction", id: `t${n}` },
    contact: "Northwind Design Ltd.",
    description: `Payment ${n}`,
  },
});

interface State {
  settings: ReconcileSettings;
  lines: ReconcileLine[];
  reconciled: number;
  posts: { url: string; body: Record<string, unknown> }[];
  refuse?: { status: number; body: unknown };
}

function makeMatch(id: string, lines: ReconcileLine[]): Match {
  return {
    id,
    kind: "one_to_one",
    source: "manual",
    total: lines[0]!.amount,
    date: lines[0]!.date,
    matched_by: null,
    matched_at: "2026-06-01T12:00:00Z",
    reversed_at: null,
    reason: "",
    statement_lines: lines.map((l) => ({ ...l, reconciled: true })),
    ledger_lines: [],
  };
}

function serve(state: State) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const path = url.split("?")[0]!;
        const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
        if (init?.method && init.method !== "GET") state.posts.push({ url: path, body });
        if (path === BASE) return { body: bankAccount({ display_name: "Business Chequing" }) };
        if (path.endsWith("/reconcile/settings")) {
          if (init?.method === "PATCH") state.settings = { ...state.settings, ...body };
          return { body: state.settings };
        }
        if (path.endsWith("/reconcile/lines")) {
          const left = state.lines;
          return {
            body: {
              results: left,
              counts: {
                reconciled: state.reconciled,
                unreconciled: left.length,
                total: left.length + state.reconciled,
              },
            },
          };
        }
        if (path.endsWith("/reconcile/suggestions")) {
          const id = new URL(url, "http://x").searchParams.get("line")!;
          const n = Number(id.slice(1));
          const found = state.lines.find((l) => l.id === id)!;
          return {
            body: {
              line: found,
              suggestions: n === 4 ? [] : [ledgerSuggestion(n, found.amount)],
            },
          };
        }
        if (path.endsWith("/reconcile/match") || path.endsWith("/reconcile/create-from-line")) {
          if (state.refuse) return state.refuse;
          const ids = (body.statement_lines as string[] | undefined) ?? [
            body.statement_line as string,
          ];
          const done = state.lines.filter((l) => ids.includes(l.id));
          state.lines = state.lines.filter((l) => !ids.includes(l.id));
          state.reconciled += done.length;
          const made = makeMatch(`m-${ids.join("-")}`, done);
          return {
            status: 201,
            body: path.endsWith("/match") ? made : { match: made, transaction: null },
          };
        }
        if (path.endsWith("/reconcile/find")) {
          const suggestion = ledgerSuggestion(1, "1130.00");
          return { body: { invoices: [], bills: [], ledger_lines: [suggestion.ledger_line] } };
        }
        if (path.endsWith("/reconcile/unreconcile")) {
          return { body: { ...makeMatch(String(body.match), [line(1, "1130.00")]) } };
        }
        return { status: 404, body: {} };
      }),
    ),
  );
}

function fresh(over: Partial<State> = {}): State {
  return {
    settings: { enabled: true, opening_balance: "0.00", opening_date: null, date_window: 7 },
    lines: [line(1, "1130.00"), line(2, "-86.92"), line(3, "4402.50"), line(4, "-12.00")],
    reconciled: 1,
    posts: [],
    ...over,
  };
}

const selected = () =>
  within(screen.getByRole("listbox", { name: "Statement lines to reconcile" }))
    .getAllByRole("option")
    .find((o) => o.getAttribute("aria-selected") === "true")!;

it("shows the optional notice, the progress, the focused line and its confidence chip", async () => {
  serve(fresh());
  renderWithIntl(<ReconcileScreen org={ORG} account={ID} />);
  expect(
    await screen.findByRole("heading", { name: "Reconcile Business Chequing" }),
  ).toBeInTheDocument();
  const notice = screen.getByRole("region", { name: "Reconciliation is optional" });
  expect(notice).toHaveTextContent(
    "Reconciliation is optional: it never blocks posting, reports, payroll or payments.",
  );
  expect(screen.getByText("1 of 5 lines reconciled")).toBeInTheDocument();
  expect(screen.getByRole("progressbar", { name: "Reconciliation progress" })).toHaveAttribute(
    "aria-valuenow",
    "1",
  );
  expect(selected()).toHaveTextContent("LINE 1");
  expect(selected()).toHaveTextContent("Ref 8812-4410");
  for (const name of ["Match", "Create", "Find & match", "Split"])
    expect(screen.getByRole("tab", { name })).toBeInTheDocument();
  expect(await screen.findByText("98 % match")).toBeInTheDocument();
  expect(screen.getByRole("radio", { checked: true })).toHaveTextContent(
    "JE-000011 · Northwind Design Ltd. · Payment 1",
  );
});

it("reconciles lines with the keyboard only: J / K move, Enter = OK", async () => {
  const state = fresh();
  serve(state);
  const user = userEvent.setup();
  renderWithIntl(<ReconcileScreen org={ORG} account={ID} />);
  await screen.findByText("98 % match");

  await user.keyboard("j");
  expect(selected()).toHaveTextContent("LINE 2");
  await user.keyboard("j");
  expect(selected()).toHaveTextContent("LINE 3");
  await user.keyboard("k");
  await user.keyboard("k");
  await user.keyboard("k"); // stays on the first line
  expect(selected()).toHaveTextContent("LINE 1");

  for (const n of [1, 2, 3]) {
    await screen.findByRole("radio", { name: new RegExp(`JE-00001${n}`) });
    await user.keyboard("{Enter}");
    await waitFor(() => expect(screen.queryByText(`LINE ${n}`)).not.toBeInTheDocument());
  }
  expect(state.posts.map((p) => p.body)).toEqual([
    { statement_lines: ["l1"], ledger_lines: ["j1:2"] },
    { statement_lines: ["l2"], ledger_lines: ["j2:2"] },
    { statement_lines: ["l3"], ledger_lines: ["j3:2"] },
  ]);
  expect(screen.getByText("4 of 5 lines reconciled")).toBeInTheDocument();
  expect(await screen.findByText("Matched to JE-000013")).toBeInTheDocument();
  // The last line has no suggestion: Enter does nothing.
  expect(await screen.findByText(/No suggested match/)).toBeInTheDocument();
  await user.keyboard("{Enter}");
  expect(state.posts).toHaveLength(3);
});

it("Undo in the snackbar unreconciles the match with the reason Undone", async () => {
  const state = fresh();
  serve(state);
  const user = userEvent.setup();
  renderWithIntl(<ReconcileScreen org={ORG} account={ID} />);
  await screen.findByText("98 % match");
  await user.click(screen.getByRole("button", { name: "OK (Enter)" }));
  // The toast's swipe handling needs pointer capture, which jsdom lacks: a plain click.
  fireEvent.click(await screen.findByRole("button", { name: "Undo (Ctrl+Z)" }));
  await waitFor(() =>
    expect(state.posts.at(-1)).toEqual({
      url: `${BASE}/reconcile/unreconcile`,
      body: { match: "m-l1", reason: "Undone" },
    }),
  );
  expect(await screen.findByText("Match undone")).toBeInTheDocument();
});

it("Ctrl+Z undoes the last match", async () => {
  const state = fresh();
  serve(state);
  const user = userEvent.setup();
  renderWithIntl(<ReconcileScreen org={ORG} account={ID} />);
  await screen.findByText("98 % match");
  await user.keyboard("{Enter}");
  await screen.findByText("Matched to JE-000011");
  await user.keyboard("{Control>}z{/Control}");
  await waitFor(() =>
    expect(state.posts.at(-1)?.body).toEqual({ match: "m-l1", reason: "Undone" }),
  );
});

it("number keys switch tabs; F and S open Find & match and Split", async () => {
  serve(fresh());
  const user = userEvent.setup();
  renderWithIntl(<ReconcileScreen org={ORG} account={ID} />);
  await screen.findByText("98 % match");
  await user.keyboard("2");
  expect(screen.getByRole("tab", { name: "Create" })).toHaveAttribute("aria-selected", "true");
  await user.keyboard("1");
  expect(screen.getByRole("tab", { name: "Match" })).toHaveAttribute("aria-selected", "true");
  await user.keyboard("f");
  // The window hides the screen from assistive tech while it is open.
  expect(screen.getByRole("tab", { name: "Find & match", hidden: true })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  expect(await screen.findByRole("dialog", { name: /^Find & match — LINE 1/ })).toBeInTheDocument();
  await user.keyboard("s"); // the window has the keyboard: no shortcut
  expect(screen.queryByRole("dialog", { name: /^Split/ })).not.toBeInTheDocument();
  await user.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  await user.keyboard("s");
  expect(screen.getByRole("tab", { name: "Split", hidden: true })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  expect(await screen.findByRole("dialog", { name: /^Split — LINE 1/ })).toBeInTheDocument();
});

it("Find & match from the screen: the match is posted and the line leaves the list", async () => {
  const state = fresh();
  serve(state);
  const user = userEvent.setup();
  renderWithIntl(<ReconcileScreen org={ORG} account={ID} />);
  await screen.findByText("98 % match");
  await user.keyboard("f");
  await user.click(await screen.findByRole("checkbox", { name: "Select JE-000011 · Payment 1" }));
  await user.click(screen.getByRole("button", { name: "Match" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  expect(state.posts[0]).toEqual({
    url: `${BASE}/reconcile/match`,
    body: { statement_lines: ["l1"], ledger_lines: ["j1:2"], invoices: [], bills: [] },
  });
  expect(screen.queryByText("LINE 1")).not.toBeInTheDocument();
  expect(await screen.findByText("Matched to JE-000011 · Payment 1")).toBeInTheDocument();
});

it("shows a refused match plainly: the difference, or that bills can't be paid yet", async () => {
  const state = fresh({
    refuse: {
      status: 422,
      body: { code: "banking.reconcile.difference", detail: "…", difference: "-0.05" },
    },
  });
  serve(state);
  const user = userEvent.setup();
  renderWithIntl(<ReconcileScreen org={ORG} account={ID} />);
  await screen.findByText("98 % match");
  await user.keyboard("{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "The amounts differ by $0.05: they must be equal to the cent.",
  );
  expect(screen.getByText("LINE 1")).toBeInTheDocument();
  state.refuse = {
    status: 422,
    body: { code: "banking.reconcile.bill_payment_unavailable", detail: "server text" },
  };
  await user.keyboard("{Enter}");
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Bills can't be paid from reconciliation yet.",
    ),
  );
});

it("a line coded by a rule offers its coding with the Rule chip; OK creates from the line", async () => {
  const state = fresh({ lines: [line(4, "-86.92", { status: "coded" })] });
  serve(state);
  const user = userEvent.setup();
  renderWithIntl(<ReconcileScreen org={ORG} account={ID} />);
  const option = await screen.findByRole("radio", { name: /Post the line's coding/ });
  expect(within(option).getByText("Rule")).toBeInTheDocument();
  await user.keyboard("{Enter}");
  await waitFor(() =>
    expect(state.posts[0]).toEqual({
      url: `${BASE}/reconcile/create-from-line`,
      body: { statement_line: "l4" },
    }),
  );
  expect(await screen.findByText("Every statement line is reconciled")).toBeInTheDocument();
});

it("is hidden when the account has reconciliation off", async () => {
  serve(
    fresh({
      settings: { enabled: false, opening_balance: "0.00", opening_date: null, date_window: 7 },
    }),
  );
  renderWithIntl(<ReconcileScreen org={ORG} account={ID} />);
  expect(
    await screen.findByRole("heading", { name: "This account isn't reconciled" }),
  ).toBeInTheDocument();
  expect(screen.queryByRole("tab")).not.toBeInTheDocument();
  expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
});

it("Mark account as not reconciled turns it off and goes back to the account", async () => {
  const state = fresh();
  serve(state);
  const user = userEvent.setup();
  renderWithIntl(<ReconcileScreen org={ORG} account={ID} />);
  await user.click(await screen.findByRole("button", { name: "Mark account as not reconciled" }));
  await waitFor(() => expect(push).toHaveBeenCalledWith(`/o/${ORG}/banking/${ID}`));
  expect(state.posts[0]).toEqual({ url: `${BASE}/reconcile/settings`, body: { enabled: false } });
});
