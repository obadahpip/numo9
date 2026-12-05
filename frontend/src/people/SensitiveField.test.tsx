import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import { ORG, TEST_SIN, WORKER_ID } from "./fixtures";
import { SensitiveField } from "./SensitiveField";

/**
 * M-01-T13 — the SIN / bank MaskedField in the app: masked and announced as masked; Reveal asks
 * the audited endpoint; a 401 opens "Confirm it's you" (wrong password stays, right password
 * reveals); 403 explains the missing permission; no Reveal without permission.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(revealStatus: () => number, passwordOk: (password: string) => boolean) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push(url);
        if (url.endsWith("/auth/reauthenticate")) {
          const { password } = JSON.parse(String(init?.body)) as { password: string };
          return passwordOk(password)
            ? { status: 200, body: { status: 200, data: {} } }
            : { status: 400, body: { status: 400, errors: [{ message: "Incorrect password." }] } };
        }
        if (url.endsWith("/reveal-bank"))
          return { body: { institution: "003", transit: "12345", account: "0004521" } };
        const status = revealStatus();
        return status === 200
          ? { body: { value: TEST_SIN } }
          : {
              status,
              body: {
                code: status === 401 ? "security.reauthentication_required" : "permission.denied",
              },
            };
      }),
    ),
  );
  return calls;
}

it("asks for the password once, then reveals the SIN formatted", async () => {
  let confirmed = false;
  const calls = serve(
    () => (confirmed ? 200 : 401),
    (password) => {
      confirmed = password === "correct horse";
      return confirmed;
    },
  );
  renderWithIntl(
    <SensitiveField
      org={ORG}
      workerId={WORKER_ID}
      kind="sin"
      value={{ masked: "*** *** 286", has_value: true }}
    />,
  );
  expect(screen.getByText("*** *** 286")).toHaveAccessibleDescription("SIN, masked, ends in 286");
  await expectNoAxeViolations();
  await userEvent.click(screen.getByRole("button", { name: "Reveal — SIN" }));
  const dialog = await screen.findByRole("dialog", { name: "Confirm it's you" });
  await userEvent.type(within(dialog).getByLabelText("Password"), "wrong");
  await userEvent.click(within(dialog).getByRole("button", { name: "Confirm" }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent("That password isn't right");
  await userEvent.clear(within(dialog).getByLabelText("Password"));
  await userEvent.type(within(dialog).getByLabelText("Password"), "correct horse");
  await userEvent.click(within(dialog).getByRole("button", { name: "Confirm" }));
  expect(await screen.findByText("046 454 286")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Hide · 1:00/ })).toBeInTheDocument();
  expect(calls.filter((url) => url.endsWith("/reveal-sin"))).toHaveLength(2);
});

it("explains a missing permission and offers no Reveal without it", async () => {
  serve(
    () => 403,
    () => true,
  );
  const { rerender } = renderWithIntl(
    <SensitiveField
      org={ORG}
      workerId={WORKER_ID}
      kind="sin"
      value={{ masked: "*** *** 286", has_value: true }}
    />,
  );
  await userEvent.click(screen.getByRole("button", { name: "Reveal — SIN" }));
  expect(
    await screen.findByText("You don't have permission to see the full value."),
  ).toBeInTheDocument();
  expect(screen.getByText("*** *** 286")).toBeInTheDocument();
  rerender(
    <SensitiveField
      org={ORG}
      workerId={WORKER_ID}
      kind="sin"
      value={{ masked: "*** *** 286", has_value: true }}
      canReveal={false}
    />,
  );
  expect(screen.queryByRole("button", { name: /Reveal/ })).not.toBeInTheDocument();
});

it("reveals bank details and shows the empty state", async () => {
  serve(
    () => 200,
    () => true,
  );
  const { rerender } = renderWithIntl(
    <SensitiveField
      org={ORG}
      workerId={WORKER_ID}
      kind="bank"
      value={{ masked: "•••• 4521", has_value: true }}
    />,
  );
  await userEvent.click(screen.getByRole("button", { name: "Reveal — Bank account" }));
  expect(await screen.findByText("003-12345-0004521")).toBeInTheDocument();
  rerender(
    <SensitiveField
      org={ORG}
      workerId={WORKER_ID}
      kind="bank"
      value={{ masked: "", has_value: false }}
    />,
  );
  expect(screen.getByText("No bank details on file")).toBeInTheDocument();
});
