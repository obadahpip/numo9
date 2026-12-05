import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { moved } from "./api";
import { PACK, PACK_ID, PALETTE, RUN, RUN_ID } from "./fixtures";
import { PackBuilder } from "./PackBuilder";
import { PacksHome } from "./PacksHome";

/**
 * K-06-T09 — the pack builder: the palette from the section registry (an unavailable
 * app-registered section disabled), the contents reordered with ↑ / ↓, Alt+arrows (announced)
 * and drag and drop, thumbnails in pack order, Save sends the order (= the PDF's order),
 * Generate and Publish; the packs list.
 */
interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve() {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : null;
        calls.push({ url, method, body });
        if (url.endsWith("/packs/sections")) return { body: PALETTE };
        if (url.endsWith(`/packs/${PACK_ID}/runs`) && method === "POST")
          return { status: 202, body: { ...RUN, status: "queued" } };
        if (url.endsWith(`/packs/${PACK_ID}/runs`)) return { body: { results: [RUN] } };
        if (url.endsWith(`/runs/${RUN_ID}/publish`))
          return { body: { ...RUN, state: "published" } };
        if (url.endsWith(`/packs/${PACK_ID}`) && method === "PUT")
          return { body: { ...PACK, sections: body.sections } };
        if (url.endsWith(`/packs/${PACK_ID}`)) return { body: PACK };
        if (url.endsWith("/reports/packs")) return { body: { results: [PACK] } };
        return { status: 404, body: {} };
      }),
    ),
  );
  return calls;
}

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

afterEach(() => vi.unstubAllGlobals());

it("reorders with the buttons, the keyboard and drag and drop; Save sends that order", async () => {
  const calls = serve();
  renderWithIntl(<PackBuilder org="acme" pack={PACK_ID} />);
  await screen.findByText("1. Profit and loss");
  expect(screen.getByText("2. Balance sheet")).toBeInTheDocument();
  expect(screen.getByText("3. Results")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Move Results up" }));
  expect(screen.getByText("2. Results")).toBeInTheDocument();
  expect(screen.getByText("Results moved to position 2 of 3.")).toBeInTheDocument();
  const first = document.querySelector('[data-position="1"]') as HTMLElement;
  first.focus();
  await userEvent.keyboard("{Alt>}{ArrowDown}{/Alt}");
  expect(screen.getByText("1. Results")).toBeInTheDocument();
  expect(screen.getByText("2. Profit and loss")).toBeInTheDocument();
  const thumbs = within(document.querySelector("[data-thumbnails]") as HTMLElement).getAllByRole(
    "listitem",
  );
  expect(thumbs.map((t) => t.getAttribute("aria-label"))).toEqual([
    "Page 1: Cover",
    "Page 2: Contents",
    "Page 3: Results",
    "Page 4: Profit and loss",
    "Page 5: Balance sheet",
  ]);
  await userEvent.click(screen.getByRole("button", { name: "Save pack" }));
  await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
  const put = calls.find((c) => c.method === "PUT")!.body as { sections: { id: string }[] };
  expect(put.sections.map((s) => s.id)).toEqual(["s3", "s1", "s2"]);
  expect(await screen.findByText("Pack saved.")).toBeInTheDocument();
});

it("drag and drop moves a section", async () => {
  serve();
  renderWithIntl(<PackBuilder org="acme" pack={PACK_ID} />);
  await screen.findByText("1. Profit and loss");
  const at = (n: number) => document.querySelector(`[data-position="${n}"]`) as HTMLElement;
  fireEvent.dragStart(at(3));
  fireEvent.dragOver(at(1));
  fireEvent.drop(at(1));
  expect(screen.getByText("1. Results")).toBeInTheDocument();
  expect(screen.getByText("3. Balance sheet")).toBeInTheDocument();
});

it("the palette adds sections; an app-registered section outside the package is disabled", async () => {
  serve();
  renderWithIntl(<PackBuilder org="acme" pack={PACK_ID} />);
  await screen.findByText("1. Profit and loss");
  expect(screen.getByRole("button", { name: "Add Financing" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Add Cash flow statement" }));
  expect(screen.getByText("4. Cash flow statement")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Add Key figures" }));
  expect(screen.getByText("5. Key figures")).toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Section 5 · Key figures" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Remove Key figures" }));
  expect(screen.queryByText("5. Key figures")).toBeNull();
});

it("generates with the period and book, lists the run, publishes it", async () => {
  const calls = serve();
  renderWithIntl(<PackBuilder org="acme" pack={PACK_ID} />);
  await screen.findByText("1. Profit and loss");
  const run = document.querySelector('[data-run="draft"]') as HTMLElement;
  expect(within(run).getByRole("link", { name: "Download" })).toHaveAttribute(
    "href",
    `/api/v1/o/acme/reports/packs/runs/${RUN_ID}/file`,
  );
  await userEvent.click(screen.getByRole("button", { name: "Generate pack" }));
  const dialog = await screen.findByRole("dialog", { name: "Generate Year-end pack" });
  await userEvent.type(within(dialog).getByLabelText("From"), "2026-01-01");
  await userEvent.type(within(dialog).getByLabelText("To"), "2026-12-31");
  await userEvent.click(within(dialog).getByRole("button", { name: "Generate" }));
  await waitFor(() =>
    expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/runs"))).toBe(true),
  );
  expect(calls.find((c) => c.method === "POST" && c.url.endsWith("/runs"))!.body).toEqual({
    date_from: "2026-01-01",
    date_to: "2026-12-31",
    book: "accounting",
  });
  await userEvent.click(within(run).getByRole("button", { name: "Publish" }));
  const confirm = await screen.findByRole("dialog", { name: "Publish this pack?" });
  await userEvent.click(within(confirm).getByRole("button", { name: "Publish" }));
  await waitFor(() => expect(calls.some((c) => c.url.endsWith("/publish"))).toBe(true));
});

it("the packs list links each pack with its last run", async () => {
  serve();
  renderWithIntl(<PacksHome org="acme" />);
  expect(await screen.findByRole("link", { name: "Open Year-end pack" })).toHaveAttribute(
    "href",
    `/o/acme/reports/packs/${PACK_ID}`,
  );
  expect(screen.getByText("Last run: Draft")).toBeInTheDocument();
});

it("moved() moves one item", () => {
  expect(moved(["a", "b", "c"], 2, 0)).toEqual(["c", "a", "b"]);
  expect(moved(["a", "b", "c"], 0, 5)).toEqual(["a", "b", "c"]);
});
