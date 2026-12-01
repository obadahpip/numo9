import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import type { Continuation, Line } from "./engine";
import parity from "./parity.json";
import { WhatIfSlider } from "./WhatIfSlider";

/**
 * FN-02-T18 — the what-if slider: the server's continuation is fetched once, every move is
 * projected in the browser (TypeScript engine) in well under 100 ms; interest saved and the new
 * payoff date are the Python engine's (parity cases); keyboard steps; the states (zero, pays off
 * in one go, posted payments, line of credit without a slider).
 */
interface Case {
  id: string;
  start: Continuation;
  extra: string;
  lines: Line[];
}
const cases = parity.whatIf as unknown as Case[];
const base = cases.find((c) => c.id === "car_loan@2027-06-15+0")!;
const withExtra = cases.find((c) => c.id === "car_loan@2027-06-15+692.88")!;

function interest(lines: Line[]): number {
  return lines.reduce((sum, l) => sum + Math.round(Number(l.interest) * 100), 0);
}

function serve(status = 200) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        calls.push(url);
        return status === 200
          ? { body: { start: base.start, extra: "0.00", lines: [] } }
          : { status, body: { code: "finance.schedule.revolving", detail: "No schedule." } };
      }),
    ),
  );
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

async function ready() {
  const plan = vi.fn();
  const view = renderWithIntl(<WhatIfSlider org="acme" id="loan-1" currency="CAD" onPlan={plan} />);
  await screen.findByTestId("what-if");
  return { ...view, plan };
}

it("starts at zero: nothing saved, the current payoff date", async () => {
  const calls = serve();
  const { container } = await ready();
  expect(calls.filter((u) => u.includes("/what-if"))).toEqual([
    "/api/v1/o/acme/finance/loans/loan-1/what-if?extra=0",
  ]);
  expect(screen.getByTestId("what-if-saved")).toHaveTextContent("$0.00");
  expect(screen.getByTestId("what-if-payoff")).toHaveTextContent("1 Nov 2031");
  expect(screen.getByTestId("what-if-outflow")).toHaveTextContent("$692.88");
  expect(screen.getByText(/starts with payment 8/)).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("updates in the browser in under 100 ms with the server's numbers", async () => {
  const calls = serve();
  await ready();
  const field = screen.getByLabelText("Extra amount");
  const started = performance.now();
  act(() => {
    fireEvent.change(field, { target: { value: "692.88" } });
  });
  const elapsed = performance.now() - started;
  expect(elapsed).toBeLessThan(100);
  const saved = interest(base.lines) - interest(withExtra.lines);
  expect(screen.getByTestId("what-if-saved")).toHaveTextContent(
    `$${(saved / 100).toLocaleString("en-CA", { minimumFractionDigits: 2 })}`,
  );
  expect(screen.getByTestId("what-if-payoff")).toHaveTextContent("1 Jul 2029");
  expect(screen.getByText(/28 payments sooner/)).toBeInTheDocument();
  expect(screen.getByTestId("what-if-outflow")).toHaveTextContent("$1,385.76");
  // no further server call while trying amounts
  expect(calls.filter((u) => u.includes("/what-if"))).toHaveLength(1);
});

it("each of 50 slider moves projects in under 100 ms", async () => {
  serve();
  await ready();
  const slider = screen.getByRole("slider", { name: "Extra with every payment" });
  let worst = 0;
  for (let value = 10; value <= 500; value += 10) {
    const started = performance.now();
    act(() => {
      fireEvent.change(slider, { target: { value: String(value) } });
    });
    worst = Math.max(worst, performance.now() - started);
  }
  expect(worst).toBeLessThan(100);
  expect(screen.getByTestId("what-if-outflow")).toHaveTextContent("$1,192.88");
});

it("keyboard: arrows ±10, Page Up/Down ±100, stops at the balance", async () => {
  serve();
  await ready();
  const slider = screen.getByRole("slider", { name: "Extra with every payment" });
  fireEvent.keyDown(slider, { key: "ArrowRight" });
  expect(slider).toHaveValue("10");
  fireEvent.keyDown(slider, { key: "PageUp" });
  expect(slider).toHaveValue("110");
  fireEvent.keyDown(slider, { key: "ArrowLeft" });
  expect(slider).toHaveValue("100");
  fireEvent.change(screen.getByLabelText("Extra amount"), { target: { value: "999999" } });
  expect(Number((slider as HTMLInputElement).value)).toBe(Math.ceil(Number(base.start.balance)));
});

it("pays off in one go, reset and make it a plan", async () => {
  serve();
  const { plan } = await ready();
  fireEvent.change(screen.getByLabelText("Extra amount"), { target: { value: "40000" } });
  expect(screen.getByText("This pays the loan off with the next payment.")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Extra amount"), { target: { value: "250" } });
  fireEvent.click(screen.getByRole("button", { name: "Make it a plan" }));
  expect(plan).toHaveBeenCalledWith({ amount: "250.00", recurring: true });
  fireEvent.click(screen.getByRole("button", { name: "Reset" }));
  expect(screen.getByTestId("what-if-saved")).toHaveTextContent("$0.00");
});

it("a line of credit has no slider", async () => {
  serve(409);
  const { container } = renderWithIntl(
    <WhatIfSlider org="acme" id="loc" currency="CAD" onPlan={null} />,
  );
  await waitFor(() => expect(container).toBeEmptyDOMElement());
});
