import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { BOOKKEEPING, ORG, PURCHASE, YEAR_END, detail, purchase, shop } from "./fixtures";
import { PurchaseOutcome } from "./PurchaseOutcome";
import { ServiceDetail } from "./ServiceDetail";
import { ShopScreen } from "./ShopScreen";

/** P-03-T09 — portal shop, service detail (quote, buy, price changed, cancelled) and the page
 * Stripe Checkout returns to (paid, confirming, failed, expired); axe on each. */
const push = vi.fn();
vi.mock("next/navigation", () => ({ usePathname: () => "/", useRouter: () => ({ push }) }));
afterEach(() => {
  vi.unstubAllGlobals();
  push.mockReset();
});

it("lists the practice's services on the client card and the purchases", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) =>
        url.endsWith("/purchases") ? { body: { count: 1, purchases: [purchase] } } : { body: shop },
      ),
    ),
  );
  const { container } = renderWithIntl(<ShopScreen org={ORG} />);
  expect(await screen.findByRole("heading", { name: "Services from Lakeview CPA" })).toBeVisible();
  expect(screen.getAllByRole("article")).toHaveLength(2);
  expect(screen.getByText("$1,850.00")).toBeInTheDocument();
  expect(screen.getAllByText("+ tax")).toHaveLength(2);
  await userEvent.click(screen.getAllByRole("button", { name: "Buy" })[1]!);
  expect(push).toHaveBeenCalledWith(`/o/${ORG}/portal/services/${YEAR_END}`);
  expect(await screen.findByRole("link", { name: "T2 year-end package" })).toHaveAttribute(
    "href",
    `/o/${ORG}/portal/services/purchases/${PURCHASE}`,
  );
  expect(screen.getByText("Paid · ENG-0012")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("shows the quote and buys at the total; a changed price must be confirmed", async () => {
  const posts: unknown[] = [];
  let first = true;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (!url.endsWith("/buy")) return { body: detail };
        posts.push(JSON.parse(String(init?.body)));
        if (first) {
          first = false;
          return {
            status: 409,
            body: {
              code: "payments.shop.price_changed",
              detail: "changed",
              quote: {
                ...detail.quote,
                subtotal: "1900.00",
                tax_lines: [{ ...detail.quote.tax_lines[0]!, amount: "247.00" }],
                tax_total: "247.00",
                total: "2147.00",
              },
            },
          };
        }
        return {
          body: {
            purchase: { ...purchase, status: "open" },
            checkout_url: "https://checkout.stripe.com/c/pay/cs_1",
          },
        };
      }),
    ),
  );
  const go = vi.fn();
  const { container } = renderWithIntl(
    <ServiceDetail org={ORG} service={YEAR_END} cancelled go={go} />,
  );
  expect(await screen.findByRole("heading", { name: "T2 year-end package" })).toBeVisible();
  expect(screen.getByText("Checkout cancelled. Nothing was charged.")).toBeInTheDocument();
  expect(screen.getByText("T2 corporate return (filed)")).toBeInTheDocument();
  expect(screen.getByText("HST 13 %")).toBeInTheDocument();
  expect(screen.getByTestId("quote-total")).toHaveTextContent("$2,090.50");
  expect(screen.getByText(/asks for a signed engagement letter/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Buy — $2,090.50" }));
  expect(await screen.findByText("Price changed")).toBeInTheDocument();
  expect(screen.getByTestId("quote-total")).toHaveTextContent("$2,147.00");
  expect(go).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Continue at $2,147.00" }));
  await waitFor(() => expect(go).toHaveBeenCalledWith("https://checkout.stripe.com/c/pay/cs_1"));
  expect(posts).toEqual([{ expected_total: "2090.50" }, { expected_total: "2147.00" }]);
  await expectNoAxeViolations(container);
});

it("the page Stripe returns to: paid with the engagement and the bill", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: purchase }))));
  const { container } = renderWithIntl(<PurchaseOutcome org={ORG} purchase={PURCHASE} />);
  expect(await screen.findByRole("heading", { name: "Payment received" })).toBeVisible();
  expect(
    screen.getByText(
      "You paid $2,090.50 to Lakeview CPA for T2 year-end package. Your receipt is on its way by email.",
    ),
  ).toBeInTheDocument();
  expect(screen.getByText("Open engagement ENG-0012")).toBeInTheDocument();
  expect(
    screen.getByText("Bill BILL-0007 is recorded in your books and marked paid."),
  ).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("confirming, then failed or expired — nothing charged, try again", async () => {
  let calls = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson(() => {
        calls += 1;
        return calls === 1
          ? { body: { ...purchase, status: "open", engagement: null, checkout_url: "" } }
          : {
              body: {
                ...purchase,
                status: "failed",
                failure_message: "Card declined.",
                engagement: null,
              },
            };
      }),
    ),
  );
  renderWithIntl(<PurchaseOutcome org={ORG} purchase={PURCHASE} pollMs={10} />);
  expect(await screen.findByRole("heading", { name: "Confirming your payment…" })).toBeVisible();
  expect(await screen.findByRole("heading", { name: "Payment didn't go through" })).toBeVisible();
  expect(screen.getByText("Nothing was charged. Card declined.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Try again" })).toHaveAttribute(
    "href",
    `/o/${ORG}/portal/services/${YEAR_END}`,
  );
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: { ...purchase, status: "expired" } }))));
  renderWithIntl(<PurchaseOutcome org={ORG} purchase={BOOKKEEPING} />);
  expect(
    await screen.findByText(/Nothing was charged and nothing was created/),
  ).toBeInTheDocument();
});
