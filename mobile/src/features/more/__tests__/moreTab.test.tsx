// Y-02-T09 (integration) — the More tab lists Banking (BANKING_ROUTE) first in "Money and
// business", and the row opens the bank accounts screen; French label.
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { BANKING_ROUTE } from "@/features/banking";
import { openMore, resetMoreState } from "@/test/more";

jest.setTimeout(30_000);

beforeEach(() => resetMoreState());

test("More › Banking opens the bank accounts screen", async () => {
  const app = await openMore("/more", []);
  const row = await screen.findByTestId("more-row-banking", {}, { timeout: 5000 });
  expect(within(row).getByText("Banking")).toBeTruthy();
  expect(
    within(row).getByText("Bank balances, transactions, spend and receive money"),
  ).toBeTruthy();
  const money = screen.getByTestId("more-money");
  expect(within(money).getAllByTestId(/^more-row-/)[0]).toBe(row);
  await fireEvent.press(row);
  await waitFor(() => expect(app.getPathname()).toBe(BANKING_ROUTE));
});

test("fr-CA: the row reads Banque", async () => {
  await openMore("/more", [], "fr-CA");
  const row = await screen.findByTestId("more-row-banking", {}, { timeout: 5000 });
  expect(within(row).getByText("Banque")).toBeTruthy();
});
