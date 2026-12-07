import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { Batch, ImportFile } from "./api";
import { MoveToNumo9 } from "./MoveToNumo9";

/**
 * T-01-T25 — wizard steps 1–2 (Flow A steps 1–3): start with a conversion date, drop several
 * files at once, each card shows the detected type / encoding / rows / date format, refused and
 * unreadable files say why, the check step corrects the type or date format and previews 20
 * rows; loading, error, empty and locked states.
 */
const BATCH: Batch = {
  id: "b1",
  source: "xero",
  kind: "conversion",
  conversion_date: "2026-07-01",
  status: "draft",
  stats: {},
  created_at: "2026-12-07T10:00:00Z",
  files: [],
};

function file(overrides: Partial<ImportFile> = {}): ImportFile {
  return {
    id: "f1",
    name: "refined_manual_journals.csv",
    size: 900,
    mime: "text/csv",
    export_type: "manual_journals",
    encoding: "utf-8",
    delimiter: ",",
    sheet: "",
    header_row: 1,
    date_format: "dmy",
    row_count: 7,
    columns: {},
    status: "uploaded",
    row_stats: {},
    check: {
      headers: ["*Narration", "*Date", "*Amount"],
      title_rows: [],
      header_row: 1,
      dates: { format: "dmy", row: 7, value: "15-06-2026", ambiguous: false },
      preview: [
        {
          row: 2,
          cells: {
            "*Narration": "Ontario Corporation",
            "*Date": "03-06-2026",
            "*Amount": "300.00",
          },
        },
        {
          row: 3,
          cells: { "*Narration": "Ontario Corporation", "*Date": "03-06-2026", "*Amount": "26.99" },
        },
      ],
    },
    ...overrides,
  };
}

let batches: Batch[];
let calls: { method: string; url: string; body: unknown }[];
let uploads: Record<string, { status: number; body: unknown }>;

beforeEach(() => {
  calls = [];
  uploads = {};
  batches = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body =
          init?.body instanceof FormData
            ? init.body
            : init?.body
              ? JSON.parse(String(init.body))
              : null;
        calls.push({ method, url, body });
        if (url.endsWith("/batches") && method === "GET") return { body: { results: batches } };
        if (url.endsWith("/batches") && method === "POST") return { status: 201, body: BATCH };
        if (url.endsWith("/batches/b1")) return { body: BATCH };
        if (url.endsWith("/files") && method === "POST") {
          const name = ((body as FormData).get("file") as File).name;
          return uploads[name] ?? { status: 201, body: { files: [file({ name })] } };
        }
        if (url.includes("/files/f1") && method === "PATCH") {
          return { body: { ...file(), ...(body as object) } };
        }
        return { status: 404, body: {} };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

const csv = (name: string) => new File(["a,b\r\n1,2\r\n"], name, { type: "text/csv" });

it("starts a batch with its conversion date, then shows the checklist and the empty state", async () => {
  const user = userEvent.setup();
  renderWithIntl(<MoveToNumo9 org="acme" />);
  const date = await screen.findByLabelText("Conversion date");
  await user.type(date, "2026-07-01");
  await user.click(screen.getByRole("button", { name: "Start" }));
  expect(await screen.findByText("Files to export from Xero — 0 of 12 added")).toBeInTheDocument();
  expect(calls.find((c) => c.method === "POST")?.body).toEqual({ conversion_date: "2026-07-01" });
  expect(screen.getByText("No files yet")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Verify my files" })).toBeDisabled();
});

it("drops several files: cards with detected type, details, refusal and unreadable file", async () => {
  batches = [BATCH];
  uploads["eicar.csv"] = {
    status: 422,
    body: {
      code: "xero_import.file.infected",
      detail: "eicar.csv contains a virus (Eicar) and wasn't uploaded.",
    },
  };
  uploads["empty.csv"] = {
    status: 201,
    body: {
      files: [
        file({
          id: "f2",
          name: "empty.csv",
          check: { error: { code: "imports.file.empty", detail: "The file is empty." } },
        }),
      ],
    },
  };
  renderWithIntl(<MoveToNumo9 org="acme" />);
  const zone = await screen.findByTestId("drop-zone");
  fireEvent.drop(zone, {
    dataTransfer: {
      files: [csv("refined_manual_journals.csv"), csv("eicar.csv"), csv("empty.csv")],
    },
  });
  expect(await screen.findByText("Manual journals")).toBeInTheDocument();
  expect(await screen.findByText(/contains a virus/)).toBeInTheDocument();
  expect(await screen.findByText("empty.csv can't be read")).toBeInTheDocument();
  expect(screen.getByText(/utf-8 · 7 rows · Day first/)).toBeInTheDocument();
  expect(screen.getByText("Manual journals (added)")).toBeInTheDocument();
  expect(screen.getByText("Files to export from Xero — 1 of 12 added")).toBeInTheDocument();
  expect(calls.filter((c) => c.method === "POST" && c.url.endsWith("/files"))).toHaveLength(3);
});

it("check step: why the date format, correct it, preview the first rows", async () => {
  const user = userEvent.setup();
  batches = [BATCH];
  renderWithIntl(<MoveToNumo9 org="acme" />);
  await user.upload(
    await screen.findByLabelText("Xero export files"),
    csv("refined_manual_journals.csv"),
  );
  await screen.findByText("Manual journals");
  await user.click(screen.getByRole("button", { name: "Verify my files" }));
  expect(document.querySelector('[aria-current="step"]')?.getAttribute("data-step-key")).toBe(
    "check",
  );
  expect(screen.getByText("Decided by row 7: 15-06-2026")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Preview refined_manual_journals.csv" }));
  const table = screen.getByRole("table", {
    name: "Preview of refined_manual_journals.csv (first 2 rows)",
  });
  expect(within(table).getAllByRole("row")).toHaveLength(3);
  expect(within(table).getAllByText("Ontario Corporation")).toHaveLength(2);
  await user.selectOptions(screen.getByRole("combobox", { name: "Date format" }), "mdy");
  await waitFor(() =>
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ date_format: "mdy" }),
  );
});

it("error, loading-to-error and locked states", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ status: 500, body: {} }))));
  renderWithIntl(<MoveToNumo9 org="acme" />);
  expect(await screen.findByText("The import couldn't be loaded")).toBeInTheDocument();
  vi.stubGlobal(
    "fetch",
    vi.fn(serveJson(() => ({ body: { results: [{ ...BATCH, status: "finalised" }] } }))),
  );
  renderWithIntl(<MoveToNumo9 org="other" />);
  expect(await screen.findByText(/move from Xero was finalised on 2026-07-01/)).toBeInTheDocument();
});

it("verify step opens the column mapping of a file", async () => {
  const user = userEvent.setup();
  batches = [BATCH];
  renderWithIntl(<MoveToNumo9 org="acme" />);
  await user.upload(
    await screen.findByLabelText("Xero export files"),
    csv("refined_manual_journals.csv"),
  );
  await screen.findByText("Manual journals");
  await user.click(screen.getByRole("button", { name: "Verify my files" }));
  await user.click(
    screen.getByRole("button", { name: "Map columns of refined_manual_journals.csv" }),
  );
  await waitFor(() => expect(calls.some((c) => c.url.includes("/files/f1/columns"))).toBe(true));
});

it("links the Move from Xero guide from step 1 (T-01-T59)", async () => {
  renderWithIntl(<MoveToNumo9 org="acme" />);
  const link = await screen.findByRole("link", { name: /Read the guide/ });
  expect(link).toHaveAttribute("href", "/docs/user-guide/move-from-xero/");
});
