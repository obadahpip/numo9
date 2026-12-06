import { screen } from "@testing-library/react";

import { renderWithIntl, testFormatMessage } from "@/test/intl";

import { CmsPageView } from "./CmsPageView";
import { cmsPageFixture } from "./fixtures";

describe("CmsPageView (Q-03-T08, T13)", () => {
  it("shows the preview banner with a way out only in preview", () => {
    const fm = testFormatMessage();
    const { unmount } = renderWithIntl(
      <CmsPageView
        page={cmsPageFixture({ preview: true, version: 4 })}
        fm={fm}
        path="/cms/en-ca/pricing"
      />,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Preview: version 4, not published yet.");
    expect(screen.getByRole("link", { name: "Leave preview" })).toHaveAttribute(
      "href",
      "/api/cms/preview/exit?path=%2Fcms%2Fen-ca%2Fpricing",
    );
    unmount();
    renderWithIntl(<CmsPageView page={cmsPageFixture()} fm={fm} path="/cms/en-ca/pricing" />);
    expect(screen.queryByRole("status")).toBeNull();
    // the first block is a hero: its heading is the page's h1
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(
      screen.getByRole("heading", { level: 1, name: "Numbers build a brighter tomorrow" }),
    ).toBeInTheDocument();
  });
});

it("a page that doesn't open with a hero keeps its title as a hidden h1", () => {
  renderWithIntl(
    <CmsPageView
      page={cmsPageFixture({
        blocks: [{ id: "rich-text-1", type: "rich_text", data: { html: "<p>x</p>" } }],
      })}
      fm={testFormatMessage()}
      path="/cms/en-ca/pricing"
    />,
  );
  expect(screen.getByRole("heading", { level: 1, name: "Pricing" })).toBeInTheDocument();
});
