import { screen } from "@testing-library/react";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { ORG, YEAR_END, detail, shop } from "./fixtures";
import { ServiceDetail } from "./ServiceDetail";
import { ShopScreen } from "./ShopScreen";

/** P-03-T11 — not-onboarded and gated states are explicit messages: no silent redirect, no
 * silently missing button; axe on each. */
const push = vi.fn();
vi.mock("next/navigation", () => ({ usePathname: () => "/", useRouter: () => ({ push }) }));
afterEach(() => {
  vi.unstubAllGlobals();
  push.mockReset();
});

function serve(body: unknown, status = 200) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) =>
        url.endsWith("/purchases") ? { body: { count: 0, purchases: [] } } : { status, body },
      ),
    ),
  );
}

it("a practice not onboarded: services shown, 'Contact your accountant to buy', no Buy", async () => {
  serve({ ...shop, practices: [{ ...shop.practices[0]!, onboarded: false }] });
  const { container } = renderWithIntl(<ShopScreen org={ORG} />);
  expect(await screen.findByRole("heading", { name: "Services from Lakeview CPA" })).toBeVisible();
  expect(screen.getAllByRole("article")).toHaveLength(2);
  expect(screen.getAllByText("Contact your accountant to buy")).toHaveLength(3); // panel + 2 cards
  expect(screen.getByText(/hasn't set up online payments yet/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Buy" })).not.toBeInTheDocument();
  expect(push).not.toHaveBeenCalled();
  await expectNoAxeViolations(container);
});

it("may see but not buy; no Accounting → no bill, with See packages", async () => {
  serve({ ...shop, can_buy: false, bills: "no_accounting" });
  const { container } = renderWithIntl(<ShopScreen org={ORG} />);
  expect(await screen.findByText(/buying them needs the permission/)).toBeInTheDocument();
  expect(
    screen.getByText(/doesn't include Accounting, so no bill is recorded/),
  ).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "See packages" })).toHaveAttribute(
    "href",
    `/o/${ORG}/settings/package-features`,
  );
  await expectNoAxeViolations(container);
});

it("bills turned off in Settings are said, not hidden", async () => {
  serve({ ...shop, bills: "disabled" });
  renderWithIntl(<ShopScreen org={ORG} />);
  expect(await screen.findByText(/that's turned off in Settings/)).toBeInTheDocument();
});

it("403 and 402 explain themselves", async () => {
  serve({ detail: "no", code: "permission.denied" }, 403);
  renderWithIntl(<ShopScreen org={ORG} />);
  expect(await screen.findByText("You can't see the services shop")).toBeInTheDocument();
  serve({ detail: "no", code: "entitlement.feature_not_in_package" }, 402);
  renderWithIntl(<ServiceDetail org={ORG} service={YEAR_END} />);
  expect(
    await screen.findByText("The services shop isn't in this organisation's package"),
  ).toBeInTheDocument();
  expect(push).not.toHaveBeenCalled();
});

it("the detail of a service whose practice isn't onboarded has no Buy button", async () => {
  serve({ ...detail, practice: { ...detail.practice, onboarded: false } });
  const { container } = renderWithIntl(<ServiceDetail org={ORG} service={YEAR_END} />);
  expect(await screen.findByText("Contact your accountant to buy")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Buy/ })).not.toBeInTheDocument();
  expect(screen.getByTestId("quote-total")).toHaveTextContent("$2,090.50");
  await expectNoAxeViolations(container);
});
