import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

import { fireEvent, render, screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { IntlWrapper, renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import frCA from "../../messages/fr-CA.json";
import { home, json, mockFetch, ORG, ORGS, session } from "./fixtures";
import { PortalHome } from "./home/PortalHome";
import { PortalShell } from "./PortalShell";

/**
 * O-05-T18 — i18n, mobile and axe pass of the portal: the shell and home in French (every text
 * from the fr-CA catalogue, no key leaks), the phone layout (menu button → drawer with the six
 * items, every nav target ≥ 44 px), no fixed width wider than a 360 px screen in any portal
 * component, the language button. Playwright mobile (360 px no horizontal scroll) not executed —
 * see the commit; every portal screen test also runs axe.
 */

vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/home`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const BASE = `/api/v1/o/${ORG}/portal/`;

function answers() {
  return mockFetch({
    [`GET ${BASE}session`]: () => json(session()),
    [`GET ${BASE}home`]: () => json(home()),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
  });
}

afterEach(() => vi.restoreAllMocks());

it("renders the shell and home in French", async () => {
  answers();
  const { container } = render(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <PortalShell org={ORG}>
        <PortalHome />
      </PortalShell>
    </IntlWrapper>,
  );
  await screen.findByRole("heading", { level: 1, name: "Bonjour, Ana" });
  await screen.findByText("3 éléments vous attendent");
  const nav = screen.getAllByRole("navigation", { name: "Portail" })[0]!;
  expect(
    within(nav)
      .getAllByRole("link")
      .map((l) => l.textContent),
  ).toEqual(["Accueil", "À approuver (1)", "Argent", "Documents", "Messages", "Compte"]);
  expect(screen.getByRole("heading", { name: "Ce qui vous attend" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Signer maintenant" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Passer à l’anglais" })).toHaveTextContent("English");
  // No message id leaked into the page (a missing key would show its dotted id).
  expect(container.textContent ?? "").not.toMatch(/portal(Shell|Home)\.[a-zA-Z]+/);
  await expectNoAxeViolations(container);
});

it("on a phone the navigation is a drawer with the six items", async () => {
  answers();
  renderWithIntl(
    <PortalShell org={ORG}>
      <PortalHome />
    </PortalShell>,
  );
  const menu = await screen.findByRole("button", { name: "Open navigation" });
  expect(menu).toHaveClass("md:hidden", "min-h-touch-target");
  fireEvent.click(menu);
  const drawer = document.getElementById("portal-drawer") as HTMLElement;
  const links = within(drawer).getAllByRole("link");
  expect(links).toHaveLength(6);
  for (const link of links) expect(link).toHaveClass("min-h-touch-target");
  expect(screen.getByRole("button", { name: "Close navigation" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
});

it("no portal component sets a width wider than a 360 px screen", () => {
  const root = join(process.cwd(), "src", "portal");
  const files: string[] = [];
  const walk = (dir: string) => {
    for (const name of readdirSync(dir)) {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) walk(path);
      else if (name.endsWith(".tsx") && !name.endsWith(".test.tsx")) files.push(path);
    }
  };
  walk(root);
  const wide: string[] = [];
  for (const file of files) {
    for (const match of readFileSync(file, "utf8").matchAll(/(?:min-)?w-\[(\d+)px\]/g)) {
      if (Number(match[1]) > 360) wide.push(`${file}: ${match[0]}`);
    }
  }
  expect(files.length).toBeGreaterThan(10);
  expect(wide).toEqual([]);
});
