import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { transmitter } from "./fixtures";
import { TransmitterSettingsPanel } from "./TransmitterSettingsPanel";

/**
 * N-08-T04 — transmitter settings panel: prefilled before the first save with the "check" chip,
 * Save sends the fields (PUT) and shows the recognised number kind and the ready chip; a refused
 * field shows its message under the field.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(put: (body: Record<string, unknown>) => { status?: number; body: unknown }) {
  const sent: Record<string, unknown>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((_url, init) => {
        if ((init?.method ?? "GET") === "GET") return { body: transmitter() };
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        sent.push(body);
        return put(body);
      }),
    ),
  );
  return sent;
}

it("saves the transmitter settings", async () => {
  const sent = serve((body) => ({
    body: transmitter({
      ...(body as object),
      transmitter_number: "MM123456",
      saved: true,
      number_kind: "mm",
      complete: true,
      missing: [],
    }),
  }));
  const { container } = renderWithIntl(<TransmitterSettingsPanel org="acme" />);
  const number = await screen.findByLabelText("Transmitter number");
  expect(screen.getByText(/2 fields are still empty/)).toBeInTheDocument();
  expect(screen.getByText(/prefilled from your organisation settings/)).toBeInTheDocument();
  expect(screen.getByLabelText("Transmitter name")).toHaveValue("Maple & Pine Supply Co. Ltd.");
  await userEvent.type(number, "mm123456");
  await userEvent.type(screen.getByLabelText("Contact name"), "Omar Haddad");
  await userEvent.selectOptions(screen.getByLabelText("Filing language"), "F");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("saved"));
  expect(sent[0]).toMatchObject({
    transmitter_number: "mm123456",
    contact_name: "Omar Haddad",
    language: "F",
    contact_email: "hr@mapleandpine.ca",
  });
  expect(screen.getByText(/Ready for the T619/)).toBeInTheDocument();
  expect(screen.getByText("Recognised as: CRA transmitter number")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("shows a refused field under the field", async () => {
  serve(() => ({
    status: 400,
    body: {
      code: "yearend.transmitter.invalid",
      errors: { contact_phone: ["Enter a Canadian or US telephone number with its area code."] },
    },
  }));
  renderWithIntl(<TransmitterSettingsPanel org="acme" />);
  const phone = await screen.findByLabelText("Telephone");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(
    await screen.findByText("Enter a Canadian or US telephone number with its area code."),
  ).toBeInTheDocument();
  expect(phone).toHaveAttribute("aria-invalid", "true");
  expect(screen.getByRole("alert")).toHaveTextContent("couldn't be saved");
});
