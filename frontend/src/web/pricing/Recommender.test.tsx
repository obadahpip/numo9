import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";

import messages from "../../../messages/en-CA.json";
import { PricingView } from "./PricingView";
import { SAMPLE } from "./testCatalogue";

describe("Recommender in the pricing view (Q-01-T13)", () => {
  it("three answers → a suggestion from the live packages, highlighted card", async () => {
    const user = userEvent.setup();
    render(
      <NextIntlClientProvider locale="en-CA" messages={messages}>
        <PricingView
          packages={SAMPLE.packages}
          founding={SAMPLE.founding}
          locale="en-CA"
          trialBase="/en/start/trial"
          recommender
          productNames={{
            accounting: "Accounting",
            tax: "Tax",
            payroll: "Payroll",
            inventory: "Inventory",
          }}
        />
      </NextIntlClientProvider>,
    );
    expect(screen.getByTestId("recommendation")).toHaveTextContent("Answer all three");
    const yes = screen.getAllByRole("radio", { name: "Yes" });
    const no = screen.getAllByRole("radio", { name: "No" });
    await user.click(yes[0]!); // employees
    await user.click(no[1]!); // stock
    await user.click(yes[2]!); // sales tax
    expect(screen.getByTestId("recommendation")).toHaveTextContent("We suggest Growth (sample).");
    expect(screen.getByTestId("recommendation")).toHaveTextContent("Accounting, Tax and Payroll");
    const growth = screen
      .getAllByTestId("package-card")
      .find((c) => c.dataset.package === "growth")!;
    expect(growth).toHaveAttribute("data-suggested", "true");
    await user.click(yes[1]!); // now stock too
    expect(screen.getByTestId("recommendation")).toHaveTextContent("We suggest Complete (sample).");
  });
});
