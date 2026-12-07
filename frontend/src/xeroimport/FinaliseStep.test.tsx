import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { Batch, FinaliseChecklist } from "./api";
import { FinaliseStep } from "./FinaliseStep";

/** T-01-T49 — the checklist, the typed confirmation, the locks shown once finalised. */
let checklist: FinaliseChecklist;
beforeEach(() => {
  checklist = {
    status: "imported",
    organisation: "Refined Interiors Inc.",
    ready: true,
    finalise: null,
    items: [
      {
        code: "xero_import.finalise.difference",
        ok: true,
        message: "The difference with Xero is 0.00.",
      },
      {
        code: "xero_import.finalise.decisions",
        ok: true,
        message: "Every mapping decision is made.",
      },
    ],
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((_url, init) => {
        if (init?.method === "POST") {
          checklist = {
            ...checklist,
            status: "finalised",
            finalise: { locks: ["gl", "ar"], lock_date: "2026-06-30", archived: [] },
          };
          return { body: { locks: ["gl", "ar"], lock_date: "2026-06-30" } };
        }
        return { body: checklist };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

it("finalises only once the organisation's name is typed", async () => {
  const user = userEvent.setup();
  renderWithIntl(<FinaliseStep org="acme" batch={{ id: "b1" } as Batch} />);
  expect(await screen.findByText("Done: The difference with Xero is 0.00.")).toBeInTheDocument();
  const button = screen.getByRole("button", { name: "Finalise" });
  expect(button).toBeDisabled();
  await user.type(
    screen.getByLabelText("Type Refined Interiors Inc. to confirm"),
    "refined interiors inc.",
  );
  expect(button).toBeEnabled();
  await user.click(button);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Finalised. Locked up to 2026-06-30: gl, ar.",
  );
});

it("stays disabled while a check fails", async () => {
  checklist = {
    ...checklist,
    ready: false,
    items: [
      {
        code: "xero_import.finalise.difference",
        ok: false,
        message: "The difference with Xero is 0.01: it must be 0.00.",
      },
    ],
  };
  const user = userEvent.setup();
  renderWithIntl(<FinaliseStep org="acme" batch={{ id: "b1" } as Batch} />);
  expect(
    await screen.findByText("To do: The difference with Xero is 0.01: it must be 0.00."),
  ).toBeInTheDocument();
  await user.type(
    screen.getByLabelText("Type Refined Interiors Inc. to confirm"),
    "Refined Interiors Inc.",
  );
  expect(screen.getByRole("button", { name: "Finalise" })).toBeDisabled();
});
