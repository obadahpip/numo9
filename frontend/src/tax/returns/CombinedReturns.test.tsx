import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { CombinedReturns } from "./CombinedReturns";

/**
 * G-04-T09 — the combined GST/HST + QST view: both registrations side by side, each with its
 * own frequency (quarterly GST/HST, monthly QST), each period's status, lock and net tax, and a
 * link to its return.
 */
afterEach(() => vi.unstubAllGlobals());

const period = (start: string, end: string, over: Record<string, unknown> = {}) => ({
  id: `p-${start}`,
  start,
  end,
  label: "",
  status: "open",
  due_date: end,
  locked: false,
  kind: "regular",
  frequency: "monthly",
  return: null,
  ...over,
});

const BODY = {
  year: 2026,
  registrations: [
    {
      id: "reg-rt",
      type: "rt",
      number: "123456782RT0001",
      frequency: "quarterly",
      periods: [
        period("2026-01-01", "2026-03-31", { frequency: "quarterly" }),
        period("2026-04-01", "2026-06-30", {
          frequency: "quarterly",
          return: {
            id: "ret-gst",
            status: "draft",
            version: 1,
            net_tax: "66.50",
            payment: "66.50",
            refund: "0.00",
          },
        }),
      ],
    },
    {
      id: "reg-qst",
      type: "qst",
      number: "1234567890TQ0001",
      frequency: "monthly",
      periods: [
        period("2026-05-01", "2026-05-31", {
          status: "filed",
          locked: true,
          return: {
            id: "ret-may",
            status: "filed",
            version: 1,
            net_tax: "12.00",
            payment: "12.00",
            refund: "0.00",
          },
        }),
        period("2026-06-01", "2026-06-30", {
          return: {
            id: "ret-jun",
            status: "draft",
            version: 1,
            net_tax: "54.86",
            payment: "54.86",
            refund: "0.00",
          },
        }),
        period("2026-07-01", "2026-07-31"),
      ],
    },
  ],
};

it("shows GST/HST and QST side by side, each with its own frequency", async () => {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        calls.push(url);
        return { body: BODY };
      }),
    ),
  );
  const { container } = renderWithIntl(<CombinedReturns org="acme" initialYear={2026} />);
  const gst = await screen.findByRole("region", { name: "GST/HST · quarterly" });
  const qst = screen.getByRole("region", { name: "QST · monthly" });
  expect(gst.querySelectorAll("tbody tr")).toHaveLength(2);
  expect(qst.querySelectorAll("tbody tr")).toHaveLength(3);
  const june = qst.querySelector<HTMLElement>('tr[data-period="2026-06-01"]')!;
  expect(within(june).getByText("$54.86")).toBeVisible();
  expect(within(june).getByRole("link")).toHaveAttribute("href", "/o/acme/tax/returns/ret-jun");
  const may = qst.querySelector<HTMLElement>('tr[data-period="2026-05-01"]')!;
  expect(within(may).getByRole("img", { name: "Locked: filed" })).toBeVisible();
  expect(within(may).getByText("Filed")).toBeVisible();
  const july = qst.querySelector<HTMLElement>('tr[data-period="2026-07-01"]')!;
  expect(within(july).getByText("Not started")).toBeVisible();
  expect(within(gst).getByText("$66.50")).toBeVisible();
  expect(calls.some((c) => c.endsWith("/tax/returns/combined?year=2026"))).toBe(true);
  await expectNoAxeViolations(container);
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "Year" }), "2027");
  await screen.findByRole("region", { name: "QST · monthly" });
  expect(calls.some((c) => c.endsWith("/tax/returns/combined?year=2027"))).toBe(true);
});
