import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { SessionDetail, SessionRow } from "./api";
import { TrainingLibrary } from "./TrainingLibrary";

/** T-03-T15 — Help › Training: list, search over chapters (usability U6), role filter, badges. */
const rows: SessionRow[] = [
  {
    id: "S01",
    title: "Platform owner: the console",
    audience: "Platform owner (core)",
    core: ["platform_owner"],
    optional: [],
    minutes: 35,
    chapters: 1,
    published: true,
    watched: true,
  },
  {
    id: "S04",
    title: "Core books",
    audience: "Accountant, org user (core)",
    core: ["accountant", "org_user"],
    optional: ["org_owner"],
    minutes: 50,
    chapters: 2,
    published: false,
    watched: false,
  },
];
const details: Record<string, Partial<SessionDetail>> = {
  S01: { id: "S01", chapters: [{ title: "Feature flags", start: 0 }] },
  S04: {
    id: "S04",
    chapters: [
      { title: "Chart of accounts", start: 0 },
      { title: "Sales and the invoice revision 101 → 101-1", start: 840 },
    ],
  },
};

afterEach(() => vi.unstubAllGlobals());

function serve() {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        if (url.endsWith("/training/sessions")) return { body: { sessions: rows } };
        const id = url.split("/").pop() ?? "";
        return details[id] ? { body: details[id] } : { status: 404, body: {} };
      }),
    ),
  );
}

it("lists sessions with badges and finds a chapter on invoice revisions by search", async () => {
  serve();
  const { container } = renderWithIntl(<TrainingLibrary />);
  expect(
    await screen.findByRole("link", { name: "S01 — Platform owner: the console" }),
  ).toHaveAttribute("href", "/help/training/S01");
  expect(screen.getByText("2 sessions")).toBeInTheDocument();
  const s04 = screen.getByRole("link", { name: "S04 — Core books" }).closest("li")!;
  expect(within(s04).getByText("Recording coming")).toBeInTheDocument();
  expect(within(s04).getByText("Core for Accountant, Organisation user")).toBeInTheDocument();
  const s01 = screen.getByRole("link", { name: /S01/ }).closest("li")!;
  expect(within(s01).getByText(/Watched/)).toBeInTheDocument();
  await userEvent.type(
    screen.getByRole("searchbox", { name: "Search sessions and chapters" }),
    "invoice revision",
  );
  expect(screen.getByText("1 session")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "S04 — Core books" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /S01/ })).not.toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("shows an error with Try again when the library doesn't load", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ status: 500, body: {} }))));
  renderWithIntl(<TrainingLibrary />);
  expect(await screen.findByRole("alert")).toHaveTextContent("didn't load");
  expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
});
