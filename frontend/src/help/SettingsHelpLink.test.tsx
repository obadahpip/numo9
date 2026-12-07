import { screen } from "@testing-library/react";

import { renderWithIntl } from "@/test/intl";

import index from "./guides-index.json";
import { SETTINGS_HELP, SettingsHelpLink, helpPathFor } from "./SettingsHelpLink";
import type { GuideSection } from "./search";

/** T-04-T14 — deep links from settings pages to their guide sections. */
it("links the lock dates page to the admin guide's lock dates section", () => {
  renderWithIntl(<SettingsHelpLink section="settings/lock-dates" />);
  const link = screen.getByRole("link", { name: /Help with this page/ });
  expect(link).toHaveAttribute("href", "/docs/guides/organisation-admin/#lock-dates");
});

it("uses the parent section for sub-pages and shows nothing without a guide", () => {
  expect(helpPathFor("settings/users-roles/roles/new")).toBe(
    "guides/organisation-admin/#users-roles",
  );
  const { container } = renderWithIntl(<SettingsHelpLink section="settings/audit-log" />);
  expect(container).toBeEmptyDOMElement();
});

it("points only at sections that exist in the guides", () => {
  const urls = new Set((index as GuideSection[]).map((s) => s.url));
  const pages = new Set([...urls].map((u) => u.split("#")[0]));
  for (const target of Object.values(SETTINGS_HELP)) {
    if (target.startsWith("api/")) continue; // the API reference is not in the guides index
    expect(target.includes("#") ? urls.has(target) : pages.has(target)).toBe(true);
  }
});
