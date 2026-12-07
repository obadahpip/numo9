import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import { ChainPayLink } from "./ChainPayLink";

/**
 * D-08-T08 — the invoice page's chain pay link: status chip, the URL with "Copy link" (copied to
 * the clipboard and announced), the QR preview (the PDF's code), views; the other states explain
 * why there is no link; revoked → "Issue a new link"; axe.
 */
const URL = "https://app.numo9.ca/pay/k3VfR8tq2bW9mZx4LpA7nC5yE1uJ6hG0dS8fQwTzY2o";
const SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 29 29"><path d="M4 4h1v1h-1z"/></svg>';
afterEach(() => vi.unstubAllGlobals());

it("copies the link, announces it and previews the QR", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
  const { container } = renderWithIntl(
    <ChainPayLink
      chain={{
        status: "active",
        id: "c1",
        url: URL,
        qr_svg: SVG,
        views: 3,
        last_viewed_at: "2026-12-06T10:00:00Z",
      }}
    />,
  );
  expect(screen.getByText("Active")).toBeInTheDocument();
  expect(screen.getByDisplayValue(URL)).toBeInTheDocument();
  const qr = screen.getByRole("img", { name: "QR code printed on the invoice PDF" });
  expect(qr.style.backgroundImage).toContain(encodeURIComponent(SVG));
  expect(screen.getByText("Opened 3 times · last opened 2026-12-06")).toBeInTheDocument();
  await expectNoAxeViolations(container);
  await userEvent.click(screen.getByRole("button", { name: "Copy link" }));
  expect(writeText).toHaveBeenCalledWith(URL);
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Link copied."));
});

it("says when copying isn't possible", async () => {
  vi.stubGlobal("navigator", { ...navigator, clipboard: undefined });
  renderWithIntl(
    <ChainPayLink
      chain={{ status: "active", url: URL, qr_svg: null, views: 0, last_viewed_at: null }}
    />,
  );
  expect(screen.getByText("Not opened yet")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Copy link" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent(
      "Couldn't copy: select the link and copy it.",
    ),
  );
});

it.each([
  ["unavailable", "Online payments off", "Connect Stripe in Settings ▸ Payments"],
  ["not_included", "Not included", "Turned off for this invoice, its contact or the organisation."],
  ["paid", "Paid", "Nothing is owing"],
  ["none", "Not approved", "added when the invoice is approved"],
] as const)("state %s explains why there is no link", (status, chip, text) => {
  renderWithIntl(
    <ChainPayLink chain={{ status, url: null, qr_svg: null, views: 0, last_viewed_at: null }} />,
  );
  expect(screen.getByText(chip)).toBeInTheDocument();
  expect(screen.getByText(new RegExp(text.replace(/[.▸]/g, ".")))).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Copy link" })).toBeNull();
});

it("revoked → issue a new link", async () => {
  const onCreate = vi.fn();
  renderWithIntl(
    <ChainPayLink
      chain={{ status: "revoked", url: null, qr_svg: null, views: 0, last_viewed_at: null }}
      onCreate={onCreate}
    />,
  );
  expect(screen.getByText("Revoked")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Issue a new link" }));
  expect(onCreate).toHaveBeenCalledTimes(1);
});
