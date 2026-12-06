import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";

import messages from "../../../messages/en-CA.json";
import { AccountantFunnel } from "./accountantSteps";

const authRequest = vi.fn();
vi.mock("@/auth/client", async (original) => ({
  ...(await original<typeof import("@/auth/client")>()),
  authRequest: (...args: unknown[]) => authRequest(...args),
}));

const pending = {
  status: 401,
  body: { data: { flows: [{ id: "verify_email", is_pending: true }] } },
};
const wrap = (ui: React.ReactNode) =>
  render(
    <NextIntlClientProvider locale="en-CA" messages={messages}>
      {ui}
    </NextIntlClientProvider>,
  );

async function account(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Your name"), "Dana Lee");
  await user.type(screen.getByLabelText("Email"), "dana@mapleleafcpa.ca");
  await user.type(screen.getByLabelText("Password"), "correct horse battery 42");
  await user.click(screen.getByRole("button", { name: "Continue" }));
}

describe("accountant funnel (Q-01-T15)", () => {
  beforeEach(() => authRequest.mockReset());

  it("account → practice + province → one sign-up request → check your email", async () => {
    authRequest.mockResolvedValue(pending);
    const user = userEvent.setup();
    wrap(<AccountantFunnel locale="en-CA" />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Create your free account");
    await account(user);
    expect(authRequest).not.toHaveBeenCalled(); // nothing is created before the last step
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("About your practice");
    expect(screen.getByText("Step 2 of 2")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Practice name"), "Maple Leaf CPA");
    await user.selectOptions(screen.getByLabelText("Province or territory"), "ON");
    await user.click(screen.getByRole("button", { name: "Create my practice" }));
    expect(authRequest).toHaveBeenCalledTimes(1);
    const [path, init] = authRequest.mock.calls[0]!;
    expect(path).toBe("/auth/signup");
    expect(init.body).toMatchObject({
      path: "accountant",
      name: "Dana Lee",
      email: "dana@mapleleafcpa.ca",
      practice_name: "Maple Leaf CPA",
      province: "ON",
      locale: "en-ca",
    });
    expect(screen.getByTestId("funnel-sent")).toHaveTextContent("dana@mapleleafcpa.ca");
    const steps = within(screen.getByRole("list", { name: "Sign-up steps" })).getAllByRole(
      "listitem",
    );
    expect(steps).toHaveLength(3);
    expect(steps[2]).toHaveAttribute("aria-current", "step");
  });

  it("client checks show an error summary; values survive Back", async () => {
    const user = userEvent.setup();
    wrap(<AccountantFunnel locale="en-CA" />);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Fix 3 things to continue");
    expect(screen.getByLabelText("Your name")).toHaveAttribute("aria-invalid", "true");
    await account(user);
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByLabelText("Your name")).toHaveValue("Dana Lee");
  });

  it("a server error on a field of step 1 brings the visitor back to it", async () => {
    authRequest.mockResolvedValue({
      status: 400,
      body: {
        errors: [
          {
            param: "password",
            code: "password_too_common",
            message: "This password is too common.",
          },
        ],
      },
    });
    const user = userEvent.setup();
    wrap(<AccountantFunnel locale="en-CA" />);
    await account(user);
    await user.type(screen.getByLabelText("Practice name"), "Maple Leaf CPA");
    await user.selectOptions(screen.getByLabelText("Province or territory"), "QC");
    await user.click(screen.getByRole("button", { name: "Create my practice" }));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Create your free account");
    expect(screen.getByText("This password is too common.")).toBeInTheDocument();
  });
});
