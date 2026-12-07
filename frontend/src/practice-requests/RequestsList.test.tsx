import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { detail, json, PRACTICE } from "./fixtures";
import { filtersFor, RequestsList } from "./RequestsList";

/** O-03-T10 / T13 — the practice's request list and its filters (the tile's drill-down). */

afterEach(() => vi.restoreAllMocks());

it("maps views to the API's filters", () => {
  expect(filtersFor("outstanding", true)).toEqual({ outstanding: "yes", scope: "mine" });
  expect(filtersFor("draft", false)).toEqual({ status: ["draft"] });
  expect(filtersFor("all", false)).toEqual({});
});

it("lists requests and refilters", async () => {
  const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
    json({
      count: 1,
      counts: {},
      requests: [detail({ progress: { ...detail().progress, percent: 40 } })],
    }),
  );
  const user = userEvent.setup();
  const { container } = renderWithIntl(
    <RequestsList practice={PRACTICE} initialView="outstanding" initialMine />,
  );
  expect(await screen.findByRole("link", { name: "Year-end 2026 documents" })).toHaveAttribute(
    "href",
    `/p/${PRACTICE}/document-requests/${detail().id}`,
  );
  expect(screen.getByText("1 request")).toBeVisible();
  expect(screen.getByText("40 %")).toBeVisible();
  expect(String(fetch.mock.calls[0]?.[0])).toContain("outstanding=yes");
  expect(String(fetch.mock.calls[0]?.[0])).toContain("scope=mine");
  await expectNoAxeViolations(container);
  await user.selectOptions(screen.getByLabelText("Status"), "completed");
  await waitFor(() => expect(String(fetch.mock.calls.at(-1)?.[0])).toContain("status=completed"));
  expect(screen.getByRole("link", { name: "New request" })).toHaveAttribute(
    "href",
    `/p/${PRACTICE}/document-requests/new`,
  );
});
