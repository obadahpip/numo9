import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { resetCsrfToken } from "@/auth/client";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { UatRunDetail } from "./api";
import { SignOffBlock } from "./SignOffBlock";

/**
 * T-02-T05 — sign-off block: exports of the rows on screen (same filters), delivery date and
 * deemed-acceptance date, typed-name signature with the decision and the minor-defect list; a
 * tester (no uat.sign) sees no signature form. Export contents and the signature rules are
 * tested against the API: backend/tests/test_uat_export.py, test_uat_api.py.
 */

const run = (overrides: Partial<UatRunDetail> = {}): UatRunDetail => ({
  id: "run-1",
  name: "Phase 5 UAT",
  phase: 5,
  environment: "staging",
  environment_url: "",
  status: "open",
  delivered_at: "2026-12-01",
  deemed_acceptance_on: "2026-12-15",
  signed_by: null,
  signed_name: "",
  signed_at: null,
  minor_defects: "",
  progress: { total: 2, not_started: 0, passed: 1, failed: 1, blocked: 0 },
  components: [],
  rows: [],
  can_sign: true,
  ...overrides,
});

const calls: { url: string; method: string; body: unknown }[] = [];

beforeEach(() => {
  resetCsrfToken();
  calls.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      const json = (data: unknown, status = 200) =>
        new Response(JSON.stringify(data), {
          status,
          headers: { "Content-Type": "application/json" },
        });
      if (url.includes("auth/csrf")) return json({ csrfToken: "t" });
      if (url.endsWith("/sign")) {
        const body = JSON.parse(String(init?.body));
        if (body.decision === "signed")
          return json(
            {
              code: "uat.sign.open_defects",
              detail: "1 rows failed or are blocked. Sign as accepted with minor defects.",
            },
            400,
          );
        return json(run({ status: "accepted_minor" }));
      }
      return json(run());
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

test("exports carry the screen's filters; dates shown", async () => {
  const { container } = renderWithIntl(
    <SignOffBlock run={run()} filters={{ status: ["failed"] }} onChange={() => {}} />,
  );
  expect(screen.getByRole("link", { name: "Export XLSX" })).toHaveAttribute(
    "href",
    "/api/v1/platform/uat/runs/run-1/export/xlsx?status=failed",
  );
  expect(screen.getByRole("link", { name: "Export PDF" })).toHaveAttribute(
    "href",
    "/api/v1/platform/uat/runs/run-1/export/pdf?status=failed",
  );
  expect(screen.getByText("15 Dec 2026")).toBeVisible();
  await expectNoAxeViolations(container);
});

test("decision-maker signs with typed name; open defects need the minor list", async () => {
  const user = userEvent.setup();
  const onChange = vi.fn();
  renderWithIntl(<SignOffBlock run={run()} filters={{}} onChange={onChange} />);
  const sign = screen.getByRole("button", { name: "Sign off" });
  expect(sign).toBeDisabled();
  await user.type(screen.getByLabelText("Your full name (typed signature)"), "Jane Client");
  await user.click(sign);
  expect(await screen.findByRole("alert")).toHaveTextContent("Sign as accepted with minor defects");

  await user.click(screen.getByLabelText("Accepted with minor defects (list them below)"));
  await user.type(screen.getByLabelText("Minor defects the client accepts"), "#41 label typo");
  await user.click(sign);
  await waitFor(() => expect(onChange).toHaveBeenCalled());
  expect(calls.filter((c) => c.url.endsWith("/sign")).at(-1)?.body).toEqual({
    name: "Jane Client",
    decision: "accepted_minor",
    minor_defects: "#41 label typo",
  });
});

test("delivery date saved by the decision-maker", async () => {
  const user = userEvent.setup();
  renderWithIntl(<SignOffBlock run={run()} filters={{}} onChange={() => {}} />);
  const field = screen.getByLabelText("Delivered to the client on");
  await user.clear(field);
  await user.type(field, "2026-12-02");
  await user.click(screen.getByRole("button", { name: "Save delivery date" }));
  await waitFor(() =>
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ delivered_at: "2026-12-02" }),
  );
});

test("tester sees no signature form; a signed run shows the signature", () => {
  const { rerender } = renderWithIntl(
    <SignOffBlock run={run({ can_sign: false })} filters={{}} onChange={() => {}} />,
  );
  expect(screen.queryByRole("button", { name: "Sign off" })).not.toBeInTheDocument();
  expect(screen.getByText("Waiting for the client's decision-maker to sign.")).toBeVisible();
  rerender(
    <SignOffBlock
      run={run({
        can_sign: false,
        status: "accepted_minor",
        signed_name: "Jane Client",
        signed_at: "2026-12-16T15:00:00Z",
        minor_defects: "#41 label typo",
      })}
      filters={{}}
      onChange={() => {}}
    />,
  );
  expect(
    screen.getByText(/Accepted with minor defects and signed by Jane Client on 16 Dec 2026/),
  ).toBeVisible();
  expect(screen.getByText("#41 label typo")).toBeVisible();
});
