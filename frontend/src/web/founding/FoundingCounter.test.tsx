import { act, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";

import messages from "../../../messages/en-CA.json";
import { counterFrom, FOUNDING_URL, FoundingCounter } from "./FoundingCounter";

const founding = (remaining: number, total = 1000) => ({
  total,
  allocated: total - remaining,
  remaining,
  complete: remaining === 0,
  eligible_packages: ["growth"],
});

function renderCounter(props: Partial<Parameters<typeof FoundingCounter>[0]> = {}) {
  return render(
    <NextIntlClientProvider locale="en-CA" messages={messages}>
      <FoundingCounter
        initial={founding(412)}
        locale="en-CA"
        pricingHref="/en/pricing"
        refresh={false}
        {...props}
      />
    </NextIntlClientProvider>,
  );
}

describe("FoundingCounter (Q-01-T12)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows the U-08 value: 'x of 1,000 left' with the places taken", () => {
    renderCounter();
    expect(screen.getByRole("heading")).toHaveTextContent("412 of 1,000 founding places left");
    const meter = screen.getByRole("meter", { name: "Founding places taken" });
    expect(meter).toHaveAttribute("aria-valuenow", "588");
    expect(meter).toHaveAttribute("aria-valuemax", "1000");
  });

  it("closed state at 0: 'Founding offer complete' and the strategy hook", () => {
    renderCounter({ initial: founding(0) });
    expect(screen.getByRole("heading")).toHaveTextContent("Founding offer complete");
    expect(screen.queryByRole("meter")).toBeNull();
    expect(screen.getByRole("link", { name: "See today's packages" })).toHaveAttribute(
      "href",
      "/en/pricing",
    );
  });

  it("pill variant (pricing page) and the closed pill", () => {
    const { unmount } = renderCounter({ variant: "pill" });
    expect(screen.getByTestId("founding-counter")).toHaveTextContent(
      "412 of 1,000 founding places left— every product for the first 1,000",
    );
    unmount();
    renderCounter({ variant: "pill", initial: founding(0) });
    expect(screen.getByTestId("founding-counter")).toHaveTextContent("Founding offer complete");
  });

  it("refreshes from the public counter in the browser; a failure keeps the value", async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({ total: 1000, allocated: 600, remaining: 400, complete: false }),
        ),
      );
    vi.stubGlobal("fetch", fetcher);
    await act(async () => {
      renderCounter({ refresh: true });
    });
    expect(fetcher).toHaveBeenCalledWith(FOUNDING_URL, expect.anything());
    expect(screen.getByRole("heading")).toHaveTextContent("400 of 1,000");
  });

  it("ignores answers that aren't a counter", () => {
    expect(counterFrom({ total: 1000, remaining: 3, complete: false })).toEqual({
      total: 1000,
      remaining: 3,
      complete: false,
    });
    expect(counterFrom({ total: 1000, remaining: 0 })?.complete).toBe(true);
    expect(counterFrom({ total: 10, remaining: 11 })).toBeNull();
    expect(counterFrom({ remaining: "5" })).toBeNull();
    expect(counterFrom(null)).toBeNull();
  });
});
