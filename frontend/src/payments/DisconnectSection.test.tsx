import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { DisconnectSection } from "./DisconnectSection";
import { gatewayState, ORG } from "./fixtures";

/**
 * P-01-T16 — disconnect: the dialog lists pending payments and refuses (message, disabled
 * button); with nothing pending the typed DISCONNECT enables the button, the POST disconnects and
 * the screen reloads; a 409 from the server (a payment started meanwhile) shows its message.
 */
afterEach(() => vi.unstubAllGlobals());

const PENDING = {
  count: 2,
  amount: "1250.00",
  parts: [{ label: "PAD payments processing", count: 2, amount: "1250.00" }],
};

it("refuses while payments are pending", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: PENDING }))));
  renderWithIntl(<DisconnectSection org={ORG} onDisconnected={() => undefined} />);
  await userEvent.click(screen.getByRole("button", { name: "Disconnect…" }));
  const dialog = await screen.findByRole("dialog", { name: "Disconnect Stripe?" });
  expect(await within(dialog).findByRole("alert")).toHaveTextContent(
    "2 payments are still pending ($1,250.00). Wait until they settle, then disconnect.",
  );
  expect(within(dialog).getByRole("button", { name: "Disconnect" })).toBeDisabled();
});

it("disconnects after the typed confirmation; a late 409 shows the server's message", async () => {
  let answer: { status?: number; body: unknown } = { body: gatewayState("none") };
  const posts: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (init?.method === "POST") {
          posts.push(String(init.body));
          return answer;
        }
        return { body: { count: 0, amount: "0.00", parts: [] } };
      }),
    ),
  );
  const done = vi.fn();
  renderWithIntl(<DisconnectSection org={ORG} onDisconnected={done} />);
  await userEvent.click(screen.getByRole("button", { name: "Disconnect…" }));
  const dialog = await screen.findByRole("dialog");
  const button = within(dialog).getByRole("button", { name: "Disconnect" });
  const field = await within(dialog).findByLabelText("Type DISCONNECT to confirm");
  await userEvent.type(field, "disconnect");
  expect(button).toBeDisabled();
  await userEvent.clear(field);
  answer = {
    status: 409,
    body: {
      code: "payments.disconnect.pending",
      detail: "1 payment(s) are still pending ($99.00): wait until they settle, then disconnect.",
      pending: {
        count: 1,
        amount: "99.00",
        parts: [{ label: "PAD payments processing", count: 1, amount: "99.00" }],
      },
    },
  };
  await userEvent.type(field, "DISCONNECT");
  await userEvent.click(button);
  expect(await within(dialog).findByRole("alert")).toHaveTextContent(
    "1 payment(s) are still pending ($99.00)",
  );
  expect(done).not.toHaveBeenCalled();
  answer = { body: gatewayState("none") };
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  await userEvent.click(screen.getByRole("button", { name: "Disconnect…" }));
  const again = await screen.findByRole("dialog");
  await userEvent.type(
    await within(again).findByLabelText("Type DISCONNECT to confirm"),
    "DISCONNECT",
  );
  await userEvent.click(within(again).getByRole("button", { name: "Disconnect" }));
  await waitFor(() => expect(done).toHaveBeenCalled());
  expect(posts.at(-1)).toBe(JSON.stringify({ confirm: "DISCONNECT" }));
});
