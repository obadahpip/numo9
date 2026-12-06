import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import frCA from "../../messages/fr-CA.json";
import { me, meFr, ORG, slipDetail, slipRl1, slipT4, slipT4Earlier } from "./fixtures";
import { HomeCards } from "./SelfServiceHome";
import { SlipsScreen } from "./SlipsScreen";

/**
 * M-06-T08 — self-service tax slips: your issued slips (T4 / T4A / RL-1) grouped by tax year, the
 * amended chip and note, the boxes with their names and amounts, Download PDF of the employee
 * copy (none for an RL-1, which says why), only your own slips (another employee's id → "isn't
 * in your self-service", nothing of theirs shown), empty state, the home Documents card opens the
 * slips, axe clean, French.
 */
afterEach(() => vi.unstubAllGlobals());

const OTHER = "00000000-0000-4000-8000-0000000009e9";

function serve(who = me(), results = [slipT4, slipRl1, slipT4Earlier]) {
  const urls: string[] = [];
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        if (url.endsWith(`/api/v1/o/${ORG}/me`)) return { body: who };
        if (url.includes("/pdf"))
          return {
            body: {
              url: "https://files.test/t4.pdf?sig=1",
              expires_at: "2027-02-21T10:05:00Z",
              name: "T4-2026-Maya-Chen.pdf",
            },
          };
        for (const row of results)
          if (url.endsWith(`/me/slips/${row.id}`)) return { body: slipDetail(row) };
        if (url.includes("/me/slips/"))
          return { status: 404, body: { code: "self_service.not_found", detail: "Not found" } };
        if (url.endsWith("/me/slips")) return { body: { results } };
        return { body: {} };
      }),
    ),
  );
  return { urls, assign };
}

it("lists your slips by tax year and shows a slip's boxes; PDF of the copy", async () => {
  const { urls, assign } = serve();
  const { container } = renderWithIntl(<SlipsScreen org={ORG} />);
  expect(await screen.findByRole("heading", { name: "Your tax slips" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Tax slips" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("heading", { name: "Tax year 2026" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Tax year 2025" })).toBeInTheDocument();
  const t4 = container.querySelector(`[data-slip-row='${slipT4.id}']`) as HTMLElement;
  expect(t4).toHaveTextContent("T4 · ON");
  expect(t4).toHaveTextContent("Statement of Remuneration Paid");
  expect(t4).toHaveTextContent("Amended");
  await userEvent.click(t4);
  const view = await screen.findByRole("article");
  expect(within(view).getByRole("heading", { name: "T4 2026" })).toBeInTheDocument();
  expect(within(view).getByRole("note")).toHaveTextContent("replaces the one you received");
  const box14 = view.querySelector("[data-box='14']") as HTMLElement;
  expect(box14).toHaveTextContent("Employment income");
  expect(box14).toHaveTextContent("$68,100.00");
  await userEvent.click(within(view).getByRole("button", { name: "Download PDF" }));
  await waitFor(() => expect(assign).toHaveBeenCalledWith("https://files.test/t4.pdf?sig=1"));
  expect(urls.some((u) => u.endsWith(`/me/slips/${slipT4.id}/pdf?download=1`))).toBe(true);
  await expectNoAxeViolations(container);
});

it("an RL-1 shows its boxes and why there is no PDF", async () => {
  serve();
  renderWithIntl(<SlipsScreen org={ORG} initialSlip={slipRl1.id} />);
  const view = await screen.findByRole("article");
  expect(within(view).getByRole("heading", { name: "RL-1 2026" })).toBeInTheDocument();
  expect(view.querySelector("[data-box='A']")).toHaveTextContent("$96,000.00");
  expect(within(view).queryByRole("button", { name: "Download PDF" })).toBeNull();
  expect(within(view).getByText(/reported to Revenu Québec/)).toBeInTheDocument();
});

it("only your own slips: another employee's id isn't shown; no slips yet", async () => {
  serve(me(), []);
  const { container } = renderWithIntl(<SlipsScreen org={ORG} initialSlip={OTHER} />);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "This document isn't in your self-service.",
  );
  expect(container.querySelector("[data-slip-boxes]")).toBeNull();
  expect(screen.getByText("No tax slips yet")).toBeInTheDocument();
});

it("the home Documents card opens your slips", () => {
  renderWithIntl(<HomeCards org={ORG} me={me()} />);
  expect(document.querySelector("[data-card='documents']")).toHaveAttribute(
    "href",
    `/o/${ORG}/me/slips`,
  );
});

it("in French", async () => {
  serve(meFr());
  renderWithIntl(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <SlipsScreen org={ORG} initialSlip={slipT4.id} />
    </IntlWrapper>,
  );
  const view = await screen.findByRole("article");
  expect(within(view).getByText("État de la rémunération payée")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Vos feuillets fiscaux" })).toBeInTheDocument();
});
