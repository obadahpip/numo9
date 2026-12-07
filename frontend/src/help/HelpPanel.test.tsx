import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import { HelpButton } from "./HelpPanel";

/** T-04-T14 — the Help panel: search "lock date" finds the guide page (usability U5/U6 style). */
it("opens from the top bar, searches the guides and links to the documentation site", async () => {
  const { container } = renderWithIntl(<HelpButton />);
  await userEvent.click(screen.getByRole("button", { name: "Help" }));
  const dialog = await screen.findByRole("dialog", { name: "Help" });
  expect(dialog).toBeInTheDocument();
  const box = await screen.findByRole("searchbox", { name: "Search the guides" });
  expect(screen.getByText(/Type what you want to do/)).toBeInTheDocument();
  await userEvent.type(box, "lock date");
  const results = await screen.findByTestId("help-results");
  const first = results.querySelector("a");
  expect(first).toHaveAttribute("href", "/docs/guides/organisation-admin/#lock-dates");
  expect(first).toHaveAttribute("target", "_blank");
  expect(first).toHaveTextContent("Lock dates");
  expect(screen.getByRole("link", { name: "Training videos" })).toHaveAttribute(
    "href",
    "/help/training",
  );
  await userEvent.clear(box);
  await userEvent.type(box, "zzqqxx");
  expect(await screen.findByText(/Nothing matches “zzqqxx”/)).toBeInTheDocument();
  await expectNoAxeViolations(container.ownerDocument.body);
});
