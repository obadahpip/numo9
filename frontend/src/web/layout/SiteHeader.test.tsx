import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";

import messages from "../../../messages/en-CA.json";
import { SiteHeader } from "./SiteHeader";

let pathname = "/en/pricing";
vi.mock("next/navigation", () => ({ usePathname: () => pathname }));

function renderHeader(segment: "en" | "fr" = "en") {
  return render(
    <NextIntlClientProvider locale="en-CA" messages={messages}>
      <SiteHeader segment={segment} />
    </NextIntlClientProvider>,
  );
}

describe("SiteHeader (Q-01-T08)", () => {
  beforeEach(() => {
    pathname = "/en/pricing";
  });

  it("links the same page in the other language and marks the current page", () => {
    renderHeader();
    const switches = screen.getAllByRole("link", { name: "Français" });
    expect(switches[0]).toHaveAttribute("href", "/fr/pricing");
    expect(switches[0]).toHaveAttribute("hreflang", "fr-CA");
    expect(screen.getAllByRole("link", { name: "Pricing" })[0]).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getAllByRole("link", { name: "Free trial Start free trial" })[0]).toHaveAttribute(
      "href",
      "/en/start/trial",
    );
    expect(screen.getAllByRole("link", { name: "Sign in" })[0]).toHaveAttribute("href", "/login");
  });

  it("opens the Products mega-nav from the keyboard and closes it with Escape", async () => {
    const user = userEvent.setup();
    renderHeader();
    const trigger = screen.getByRole("button", { name: "Products" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    trigger.focus();
    await user.keyboard("{Enter}");
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    const panel = document.getElementById(trigger.getAttribute("aria-controls")!)!;
    expect(panel).toBeVisible();
    const payroll = screen.getByRole("link", { name: /Payroll CPP, EI/ });
    expect(payroll).toHaveAttribute("href", "/en/products/payroll");
    payroll.focus();
    fireEvent.keyDown(panel, { key: "ArrowDown" });
    expect(document.activeElement).toHaveTextContent("Inventory");
    fireEvent.keyDown(panel, { key: "Escape" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(document.activeElement).toBe(trigger);
  });

  it("ArrowDown on the trigger opens the menu on the first product", async () => {
    renderHeader();
    const trigger = screen.getByRole("button", { name: "Products" });
    await act(async () => {
      fireEvent.keyDown(trigger, { key: "ArrowDown" });
      await new Promise((resolve) => requestAnimationFrame(() => resolve(null)));
    });
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    expect(document.activeElement).toHaveTextContent("Accounting");
  });

  it("the phone menu is a disclosure with the same links", async () => {
    const user = userEvent.setup();
    renderHeader();
    const menu = screen.getByRole("button", { name: "Menu" });
    await user.click(menu);
    expect(menu).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: "Close menu" })).toBe(menu);
  });

  it("French pages link back to English", () => {
    pathname = "/fr";
    renderHeader("fr");
    expect(screen.getAllByRole("link", { name: "English" })[0]).toHaveAttribute("href", "/en");
  });
});
