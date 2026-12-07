import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";

import messages from "../../../messages/en-CA.json";
import { DemoLauncher } from "./DemoLauncher";

const apiRequest = vi.fn();
vi.mock("@/auth/client", async (original) => ({
  ...(await original<typeof import("@/auth/client")>()),
  apiRequest: (...args: unknown[]) => apiRequest(...args),
}));

const wrap = (navigate: (url: string) => void) =>
  render(
    <NextIntlClientProvider locale="en-CA" messages={messages}>
      <DemoLauncher navigate={navigate} />
    </NextIntlClientProvider>,
  );

describe("DemoLauncher (Q-01-T18)", () => {
  beforeEach(() => apiRequest.mockReset());

  it("opens a demo with a progress state, then goes to its home", async () => {
    let finish: (value: unknown) => void = () => undefined;
    apiRequest.mockReturnValue(new Promise((resolve) => (finish = resolve)));
    const navigate = vi.fn();
    const user = userEvent.setup();
    wrap(navigate);
    await user.click(screen.getByRole("button", { name: "Open the demo" }));
    expect(screen.getByTestId("demo-progress")).toHaveTextContent("Setting up your demo…");
    expect(screen.getByRole("button", { name: "Open the demo" })).toBeDisabled();
    expect(apiRequest).toHaveBeenCalledWith("/api/v1/demo", { method: "POST" });
    await act(async () =>
      finish({ status: 201, body: { organisation: "1b6f", name: "Maple Demo", anonymous: true } }),
    );
    expect(navigate).toHaveBeenCalledWith("/o/1b6f/home");
    expect(screen.getByTestId("demo-progress")).toHaveTextContent(
      "Your demo is ready. Opening Maple Demo…",
    );
  });

  it("explains the rate limit and lets the visitor retry", async () => {
    apiRequest.mockResolvedValue({ status: 429, body: { code: "demo.too_many" } });
    const user = userEvent.setup();
    wrap(vi.fn());
    await user.click(screen.getByRole("button", { name: "Open the demo" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Too many demos");
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("shows a support reference on server errors", async () => {
    apiRequest.mockResolvedValue({ status: 500, body: {}, requestId: "req-42" });
    const user = userEvent.setup();
    wrap(vi.fn());
    await user.click(screen.getByRole("button", { name: "Open the demo" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Reference for support: req-42");
  });
});
