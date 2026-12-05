import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import { AddWorkerWizard } from "./AddWorkerWizard";
import { ORG, WORKER_ID, worker } from "./fixtures";

/**
 * M-01-T14 — the add-employee wizard: essentials with the SIN formatted and checked inline
 * (temporary SIN asks its expiry), Draft saved after step 1 with server field errors shown,
 * TD1 placeholder, optional bank (Skip), invitation + activation, then the profile opens.
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  method: string;
  url: string;
  body: Record<string, unknown> | undefined;
}

function serve(handler?: (call: Call) => { status?: number; body: unknown } | undefined) {
  const calls: Call[] = [];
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
        const answer = handler?.(call);
        if (answer) return answer;
        if (url.endsWith("/invitations")) return { status: 201, body: {} };
        if (call.method === "POST" && url.endsWith("/workers"))
          return { status: 201, body: worker({ status: "draft", allowed_actions: ["activate"] }) };
        return { body: worker() };
      }),
    ),
  );
  return calls;
}

async function fillEssentials(sin = "046454286") {
  await userEvent.type(screen.getByLabelText("Legal first name"), "Priya");
  await userEvent.type(screen.getByLabelText("Legal last name"), "Singh");
  await userEvent.type(screen.getByLabelText("Email"), "priya.singh@mapleandpine.ca");
  await userEvent.selectOptions(screen.getByLabelText("Province of employment"), "AB");
  await userEvent.type(screen.getByLabelText("Hire date"), "2026-11-02");
  if (sin) await userEvent.type(screen.getByLabelText("SIN"), sin);
}

it("adds an Alberta employee in four steps and opens the profile", async () => {
  const calls = serve();
  const navigate = vi.fn();
  renderWithIntl(<AddWorkerWizard org={ORG} navigate={navigate} />);
  expect(screen.getByRole("status")).toHaveTextContent("Step 1 of 4: Essentials");
  await fillEssentials();
  expect(screen.getByLabelText("SIN")).toHaveValue("046 454 286");
  expect(screen.getByText("Valid SIN: the check digit is right.")).toBeInTheDocument();
  await expectNoAxeViolations();
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Step 2 of 4"));
  const created = calls.find((c) => c.method === "POST" && c.url.endsWith("/workers"));
  expect(created?.body).toMatchObject({
    legal_first_name: "Priya",
    province_of_employment: "AB",
    hire_date: "2026-11-02",
    sin: "046454286",
  });
  expect(screen.getByText(/basic personal amount \(claim code 1\)/)).toBeInTheDocument();
  expect(screen.getByText(/Saved as a draft/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  await userEvent.click(screen.getByRole("button", { name: "Skip" }));
  expect(screen.getByLabelText(/Send maya.chen@mapleandpine.ca an invitation/)).toBeChecked();
  await userEvent.click(screen.getByRole("button", { name: "Add employee" }));
  await waitFor(() =>
    expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/people/employees/${WORKER_ID}`),
  );
  expect(calls.find((c) => c.url.endsWith("/status"))?.body).toEqual({ action: "activate" });
  expect(calls.find((c) => c.url.endsWith("/invitations"))?.body).toMatchObject({
    role: "employee",
    kind: "organisation_user",
  });
});

it("checks the SIN inline, asks a temporary SIN's expiry and shows server errors", async () => {
  serve((call) =>
    call.method === "POST" && call.url.endsWith("/workers")
      ? {
          status: 400,
          body: { sin: ["Maya Chen (E-0007) already has this SIN in this organisation."] },
        }
      : undefined,
  );
  renderWithIntl(<AddWorkerWizard org={ORG} />);
  await fillEssentials("046454287");
  expect(screen.getByText(/doesn't pass the CRA check-digit test/)).toBeInTheDocument();
  await userEvent.clear(screen.getByLabelText("SIN"));
  await userEvent.type(screen.getByLabelText("SIN"), "912345675");
  expect(screen.getByLabelText("SIN expiry date")).toBeInTheDocument();
  await userEvent.clear(screen.getByLabelText("SIN"));
  await userEvent.type(screen.getByLabelText("SIN"), "046454286");
  expect(screen.queryByLabelText("SIN expiry date")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(
    await screen.findByText("Maya Chen (E-0007) already has this SIN in this organisation."),
  ).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("Step 1 of 4");
});

it("saves bank details on step 3", async () => {
  const calls = serve();
  renderWithIntl(<AddWorkerWizard org={ORG} />);
  await fillEssentials("");
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  await screen.findByText(/claim code 1/);
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  await userEvent.type(screen.getByLabelText("Institution (3 digits)"), "003");
  await userEvent.type(screen.getByLabelText("Transit (5 digits)"), "12345");
  await userEvent.type(screen.getByLabelText("Account (7–12 digits)"), "0004521");
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  await waitFor(() =>
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
      bank: { institution: "003", transit: "12345", account: "0004521" },
    }),
  );
  expect(
    calls.find((c) => c.method === "POST" && c.url.endsWith("/workers"))?.body,
  ).not.toHaveProperty("sin");
});
