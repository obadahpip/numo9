// Y-02-T38 / Y-02-T39 — loans [v2.1] through the real routes (RNTL + MSW), on the API fixture
// written by backend/tests/test_mobile_loans.py from the FN-03 tie-out loan (35,000.00 at
// 6.99 %, payments 1–4 posted, as of 31 Mar 2027):
//   T38 "Balance equals FN-03 GL liability on fixture" — the card shows the API's balance (the
//       pytest proves it equals the loan account's GL balance), rate, next payment, progress,
//       interest this year; gated without Finance; empty; error + retry; fr-CA.
//   T39 "Schedule rows match web to the cent" — Jest tie-out: every line shown (payment,
//       principal, interest, balance after) is the schedule endpoint's figure, formatted, and the
//       total interest over the term is the summary's.
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { formatMoney, toCents } from "@/format";
import { entitlementsBody, entitlementsEndpoint, openMore, resetMoreState } from "@/test/more";
import { apiUrl, http, HttpResponse } from "@/test/msw";

import type { LoanCards, LoanSchedule } from "../api";
import { UPCOMING_SHOWN } from "../LoanDetailScreen";
import FIXTURE from "./fixtures/loan-fixture.json";

jest.setTimeout(30_000);

const cards = FIXTURE.cards as unknown as LoanCards;
const schedule = FIXTURE.schedule as unknown as LoanSchedule;
const LOAN = cards.loans[0]!;
const money = (value: string) => formatMoney(value, "en-CA");

function loanHandlers({
  features = ["finance.loans.read"],
  list = () => HttpResponse.json(FIXTURE.cards),
}: {
  features?: string[];
  list?: () => Response;
} = {}) {
  return [
    entitlementsEndpoint(entitlementsBody(features)),
    http.get(apiUrl("/api/v1/mobile/loans"), list),
    http.get(apiUrl(`/api/v1/o/:org/finance/loans/${LOAN.id}`), () =>
      HttpResponse.json(FIXTURE.loan),
    ),
    http.get(apiUrl(`/api/v1/o/:org/finance/loans/${LOAN.id}/schedule`), () =>
      HttpResponse.json(FIXTURE.schedule),
    ),
  ];
}

beforeEach(resetMoreState);

test("T38: the loan card shows the API figures — balance = the GL liability", async () => {
  const app = await openMore("/more", loanHandlers());
  await fireEvent.press(await screen.findByTestId("more-row-loans"));
  await waitFor(() => expect(app.getPathname()).toBe("/loans"));
  const card = await screen.findByTestId(`loan-card-${LOAN.id}`);
  expect(LOAN.balance).toBe("32976.83"); // the pytest: = the loan account's GL balance
  expect(within(card).getByTestId(`loan-balance-${LOAN.id}`)).toHaveTextContent("$32,976.83");
  expect(within(card).getByText("6.99% interest")).toBeTruthy();
  expect(within(card).getByText("Vehicle loan — RBC Royal Bank")).toBeTruthy();
  expect(within(card).getByTestId(`loan-next-${LOAN.id}`)).toHaveTextContent(
    "Next payment$692.88on 1 Apr 2027",
  );
  expect(within(card).getByTestId(`loan-interest-${LOAN.id}`)).toHaveTextContent(
    money(LOAN.interest_ytd),
  );
  const bar = within(card).getByTestId(`loan-progress-${LOAN.id}`);
  expect(bar.props.accessibilityValue).toEqual({ min: 0, max: 100, now: 6 });
  expect(bar.props.accessibilityLabel).toBe("6% of the principal repaid");
  expect(card.props.accessibilityLabel).toContain(
    "Balance thirty-two thousand nine hundred seventy-six dollars and eighty-three cents",
  );
});

test("T39: the schedule rows tie out to the API to the cent, with the total interest", async () => {
  const app = await openMore("/loans", loanHandlers());
  await fireEvent.press(await screen.findByTestId(`loan-card-${LOAN.id}`));
  await waitFor(() => expect(app.getPathname()).toBe(`/loans/${LOAN.id}`));
  await screen.findByTestId("loan-totals");
  expect(screen.getByTestId("loan-balance")).toHaveTextContent("$32,976.83");
  expect(screen.getByTestId("loan-total-interest")).toHaveTextContent(
    `Total interest over the term${money(schedule.summary.total_interest as string)}`,
  );
  expect(screen.getByTestId("loan-remaining")).toHaveTextContent("56 payments left");
  // the fixture is consistent: the lines' interest adds up to the summary (cents, no floats)
  const sum = schedule.lines.reduce((acc, l) => acc + toCents(l.interest as string), 0);
  expect(sum).toBe(toCents(schedule.summary.total_interest as string));

  await fireEvent.press(screen.getByTestId("loan-show-all"));
  const past = screen.getByTestId("loan-past");
  for (const line of schedule.lines) {
    const row = screen.getByTestId(`loan-line-${line.n}`);
    for (const part of ["payment", "principal", "interest", "closing"] as const) {
      expect(within(row).getByTestId(`loan-line-${line.n}-${part}`)).toHaveTextContent(
        money(line[part] as string),
      );
    }
    // posted lines are the past payments
    expect(within(past).queryByTestId(`loan-line-${line.n}`) !== null).toBe(
      line.status === "posted",
    );
  }
  expect(schedule.lines.filter((l) => l.status === "posted").map((l) => l.n)).toEqual([1, 2, 3, 4]);
});

test("T39: upcoming payments show the first ones, then the rest on request", async () => {
  await openMore(`/loans/${LOAN.id}`, loanHandlers());
  const upcoming = await screen.findByTestId("loan-upcoming");
  const ahead = schedule.lines.filter((l) => l.status !== "posted");
  expect(within(upcoming).getByTestId(`loan-line-${ahead[UPCOMING_SHOWN - 1]!.n}`)).toBeTruthy();
  expect(within(upcoming).queryByTestId(`loan-line-${ahead[UPCOMING_SHOWN]!.n}`)).toBeNull();
  expect(screen.getByTestId("loan-show-all")).toHaveTextContent(
    `Show ${ahead.length - UPCOMING_SHOWN} more payments`,
  );
});

test("T38: gated without the Finance product, no loan request", async () => {
  let calls = 0;
  await openMore(
    "/loans",
    loanHandlers({
      features: ["accounting.core.read"],
      list: () => {
        calls += 1;
        return HttpResponse.json(FIXTURE.cards);
      },
    }),
  );
  const card = await screen.findByTestId("loans-gated");
  expect(within(card).getAllByText(/Finance/).length).toBeGreaterThan(0);
  expect(within(card).queryByText("See packages on the web")).toBeNull();
  expect(calls).toBe(0);
});

test("T38: no loans → empty state; error → retry", async () => {
  await openMore(
    "/loans",
    loanHandlers({ list: () => HttpResponse.json({ ...FIXTURE.cards, count: 0, loans: [] }) }),
  );
  expect(await screen.findByTestId("loans-empty")).toBeTruthy();
});

test("T38: error with retry", async () => {
  let calls = 0;
  await openMore(
    "/loans",
    loanHandlers({
      list: () => {
        calls += 1;
        return calls === 1
          ? HttpResponse.json({ detail: "Down", code: "server_error" }, { status: 500 })
          : HttpResponse.json(FIXTURE.cards);
      },
    }),
  );
  await fireEvent.press(await screen.findByText("Try again"));
  expect(await screen.findByTestId(`loan-card-${LOAN.id}`)).toBeTruthy();
});

test("fr-CA", async () => {
  await openMore(`/loans/${LOAN.id}`, loanHandlers(), "fr-CA");
  await screen.findByTestId("loan-totals");
  expect(screen.getByTestId("loan-balance")).toHaveTextContent("32 976,83 $");
  expect(screen.getByText("Intérêts totaux sur la durée")).toBeTruthy();
  expect(screen.getByText("Paiements passés")).toBeTruthy();
});
