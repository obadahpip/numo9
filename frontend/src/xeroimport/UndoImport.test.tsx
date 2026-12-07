import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { Batch } from "./api";
import { UndoImport } from "./UndoImport";

/** T-01-T48 — undo with a reason; disabled after finalise. */
let bodies: string[];
beforeEach(() => {
  bodies = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((_url, init) => {
        bodies.push(String(init?.body));
        return { body: { counts: { invoices_voided: 2 } } };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

it("undoes the import with the reason given", async () => {
  const user = userEvent.setup();
  const onUndone = vi.fn();
  renderWithIntl(
    <UndoImport org="acme" batch={{ id: "b1", status: "imported" } as Batch} onUndone={onUndone} />,
  );
  const button = screen.getByRole("button", { name: "Undo the import" });
  expect(button).toBeDisabled(); // a reason first
  await user.type(screen.getByLabelText("Why are you undoing it?"), "Wrong conversion date");
  await user.click(button);
  expect(await screen.findByRole("status")).toHaveTextContent("The import is undone.");
  expect(bodies[0]).toContain("Wrong conversion date");
  expect(onUndone).toHaveBeenCalled();
});

it("is disabled once the import is finalised", () => {
  renderWithIntl(<UndoImport org="acme" batch={{ id: "b1", status: "finalised" } as Batch} />);
  expect(screen.getByRole("button", { name: "Undo the import" })).toBeDisabled();
  expect(screen.getByText("This import is finalised: it can't be undone.")).toBeInTheDocument();
});
