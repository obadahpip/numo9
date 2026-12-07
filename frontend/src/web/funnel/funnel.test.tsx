import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";

import messages from "../../../messages/en-CA.json";
import { SAMPLE } from "../pricing/testCatalogue";
import { AccountantFunnel } from "./accountantSteps";
import { PENDING_SUBSCRIPTION_KEY, readPendingSubscription } from "./subscribeIntent";
import { bnLooksValid, TrialFunnel } from "./trialSteps";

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

  it("sends the visit's first touch (Q-02-T06), not the funnel page's", async () => {
    window.sessionStorage.setItem(
      "numo9.firstTouch",
      JSON.stringify({ utm_source: "google", utm_medium: "cpc", landing_path: "/en/accountants" }),
    );
    window.history.pushState({}, "", "/en/start/accountant?utm_source=other");
    authRequest.mockResolvedValue(pending);
    const user = userEvent.setup();
    wrap(<AccountantFunnel locale="en-CA" />);
    await account(user);
    await user.type(screen.getByLabelText("Practice name"), "Maple Leaf CPA");
    await user.selectOptions(screen.getByLabelText("Province or territory"), "ON");
    await user.click(screen.getByRole("button", { name: "Create my practice" }));
    expect(authRequest.mock.calls[0]![1].body).toMatchObject({
      utm_source: "google",
      utm_medium: "cpc",
      landing_path: "/en/accountants",
    });
    window.sessionStorage.clear();
    window.history.pushState({}, "", "/");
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

describe("organisation trial funnel (Q-01-T16)", () => {
  beforeEach(() => {
    authRequest.mockReset();
    window.localStorage.clear();
  });

  it("checks the BN like CRA's check digit (server decides)", () => {
    expect(bnLooksValid("123456782")).toBe(true);
    expect(bnLooksValid("123 456 782 RT0001")).toBe(true);
    expect(bnLooksValid("123456789")).toBe(false);
    expect(bnLooksValid("12345")).toBe(false);
  });

  it("account → business (province, BN) → package pre-selected → sign-up with package and interval", async () => {
    authRequest.mockResolvedValue(pending);
    const user = userEvent.setup();
    wrap(
      <TrialFunnel
        packages={SAMPLE.packages}
        locale="en-CA"
        initialPackage="growth"
        initialInterval="year"
        subscribe={false}
      />,
    );
    await account(user);
    await user.type(screen.getByLabelText("Business name"), "Refined Interiors Inc.");
    await user.selectOptions(screen.getByLabelText("Province or territory"), "QC");
    await user.type(screen.getByLabelText(/Business Number/), "123456789");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(screen.getByText(/Enter the 9-digit Business Number/)).toBeInTheDocument();
    await user.clear(screen.getByLabelText(/Business Number/));
    await user.type(screen.getByLabelText(/Business Number/), "123 456 782");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Choose a package");
    expect(screen.getByRole("radio", { name: /Growth \(sample\)/ })).toBeChecked();
    expect(screen.getByRole("radio", { name: "Yearly" })).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Start my trial" }));
    expect(authRequest.mock.calls[0]![1].body).toMatchObject({
      path: "organisation",
      organisation_name: "Refined Interiors Inc.",
      province: "QC",
      business_number: "123 456 782",
      package: "growth",
      interval: "year",
    });
    expect(screen.getByTestId("funnel-sent")).toBeInTheDocument();
    expect(window.localStorage.getItem(PENDING_SUBSCRIPTION_KEY)).toBeNull(); // not "subscribe now"
  });

  it("a BN that already had a trial: back to step 2 with the server's message", async () => {
    authRequest.mockResolvedValue({
      status: 400,
      body: {
        errors: [
          {
            param: "business_number",
            code: "trial_already_used",
            message:
              "A free trial was already used with this Business Number. Choose a package to start using Numo9 with this organisation.",
          },
        ],
      },
    });
    const user = userEvent.setup();
    wrap(
      <TrialFunnel
        packages={SAMPLE.packages}
        locale="en-CA"
        initialPackage=""
        initialInterval="month"
        subscribe={false}
      />,
    );
    await account(user);
    await user.type(screen.getByLabelText("Business name"), "Refined Interiors Inc.");
    await user.selectOptions(screen.getByLabelText("Province or territory"), "ON");
    await user.type(screen.getByLabelText(/Business Number/), "123456782");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await user.click(screen.getByRole("button", { name: "Start my trial" }));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("About your business");
    expect(screen.getByLabelText(/Business Number/)).toHaveAttribute("aria-invalid", "true");
    expect(screen.getAllByText(/already used with this Business Number/).length).toBeGreaterThan(0);
  });

  it("'Subscribe now' remembers the chosen package for Stripe Checkout after sign-in", async () => {
    authRequest.mockResolvedValue(pending);
    const user = userEvent.setup();
    wrap(
      <TrialFunnel
        packages={SAMPLE.packages}
        locale="en-CA"
        initialPackage="complete"
        initialInterval="month"
        subscribe
      />,
    );
    await account(user);
    await user.type(screen.getByLabelText("Business name"), "Refined Interiors Inc.");
    await user.selectOptions(screen.getByLabelText("Province or territory"), "ON");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await user.click(
      screen.getByRole("button", { name: "Create my account and continue to payment" }),
    );
    expect(readPendingSubscription()).toEqual({ package: "complete", interval: "month" });
    expect(screen.getByText(/secure payment/)).toBeInTheDocument();
  });
});
