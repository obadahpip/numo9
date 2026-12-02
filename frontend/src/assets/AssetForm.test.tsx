import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import type { AssetInput } from "./api";
import { AssetForm, PREVIEW_DEBOUNCE_MS, inputOf, valuesOf } from "./AssetForm";
import {
  CLASSES,
  DESK,
  FURNITURE,
  ORG,
  TYPES,
  asset,
  overview,
  schedule,
  serveJson,
} from "./fixtures";

/**
 * I-01-T17 — the asset form: Accounting book and Tax book (CCA) columns, the type's defaults, the
 * live schedule preview (debounced; a changed rate shows in the preview in under 300 ms), field
 * errors under their fields, register / read-only states.
 */
afterEach(() => vi.unstubAllGlobals());

interface Sent {
  url: URL;
  body: AssetInput & { id?: string };
  method: string;
}

function serve(
  handlers: {
    save?: (sent: Sent) => { status?: number; body: unknown };
    asset?: unknown;
    types?: unknown[];
  } = {},
) {
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        const body = init?.body ? (JSON.parse(String(init.body)) as Sent["body"]) : {};
        if (url.pathname.endsWith("/asset-types")) {
          return { body: { results: handlers.types ?? TYPES } };
        }
        if (url.pathname.endsWith("/assets/overview")) return { body: overview() };
        if (url.pathname.endsWith("/cca-classes")) return { body: { results: CLASSES } };
        if (url.pathname.endsWith("/schedule-preview")) {
          sent.push({ url, body, method });
          const rate = Number(body.book_rate ?? 0);
          const first =
            body.book_method === "db" && rate ? (10000 * rate * 0.005).toFixed(2) : "500.00";
          const cca = body.cca_class_no
            ? schedule()
            : schedule({ problems: { tax: ["cca_class"] } });
          return {
            body: {
              ...cca,
              rows: cca.rows.map((row, index) => ({
                ...row,
                book_charge: index === 0 ? first : row.book_charge,
                cca: body.cca_class_no ? row.cca : null,
              })),
            },
          };
        }
        if (url.pathname.endsWith(`/assets/${DESK}`) && method === "GET")
          return { body: handlers.asset ?? asset() };
        sent.push({ url, body, method });
        return handlers.save?.({ url, body, method }) ?? { status: 201, body: asset() };
      }),
    ),
  );
  return sent;
}

it("takes the type's defaults and previews both books", async () => {
  const sent = serve();
  renderWithIntl(<AssetForm org={ORG} />);
  await userEvent.selectOptions(await screen.findByLabelText("Asset type"), FURNITURE);
  expect(screen.getByLabelText(/^Useful life \(months\)/)).toHaveValue("120");
  await waitFor(() =>
    expect(screen.getByRole("combobox", { name: "CCA class" })).toHaveValue(
      "Class 8 — furniture, fixtures, most equipment",
    ),
  );
  expect(screen.getByText("Cost 1620 · Accumulated 1621 · Expense 6500")).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText(/^Cost/), "10000");
  await userEvent.type(screen.getByLabelText("In-service date"), "2026-07-01");
  const preview = await screen.findByRole("region", { name: "Five-year schedule" });
  await waitFor(() => expect(within(preview).getAllByRole("row")).toHaveLength(7));
  const [, first, second] = within(preview).getAllByRole("row");
  expect(first?.querySelector("[data-cca]")).toHaveTextContent("$1,000.00");
  expect(second?.querySelector("[data-cca]")).toHaveTextContent("$1,800.00");
  expect(screen.getByRole("group", { name: "Accounting book" })).toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Tax book (CCA)" })).toBeInTheDocument();
  await waitFor(() =>
    expect(sent.at(-1)?.body).toMatchObject({
      cost: "10000",
      cca_class_no: "8",
      useful_life_months: 120,
    }),
  );
  await expectNoAxeViolations();
});

it("starts from the published depreciation template for the type (I-04)", async () => {
  serve({
    types: TYPES.map((t) =>
      t.id === FURNITURE
        ? {
            ...t,
            starting: {
              book_method: "db",
              book_rate: "20.00",
              useful_life_months: null,
              convention: "full_month",
              residual_pct: "0.00",
              cca_class_no: "8",
              half_year_rule: true,
              template: { id: "v1", level: "organisation", tax_year: 2026, number: 1 },
            },
          }
        : t,
    ),
  });
  renderWithIntl(<AssetForm org={ORG} />);
  await userEvent.selectOptions(await screen.findByLabelText("Asset type"), FURNITURE);
  expect(screen.getByLabelText("Amortization method")).toHaveValue("db");
  expect(screen.getByLabelText(/^Rate \(%\)/)).toHaveValue("20.00");
  await waitFor(() =>
    expect(screen.getByRole("combobox", { name: "CCA class" })).toHaveValue(
      "Class 8 — furniture, fixtures, most equipment",
    ),
  );
});

it("updates the preview within 300 ms of changing the rate", async () => {
  const sent = serve();
  renderWithIntl(<AssetForm org={ORG} />);
  await userEvent.selectOptions(await screen.findByLabelText("Asset type"), FURNITURE);
  await userEvent.selectOptions(screen.getByLabelText("Amortization method"), "db");
  const rate = screen.getByLabelText("Rate (%)");
  fireEvent.change(rate, { target: { value: "20" } });
  const preview = await screen.findByRole("region", { name: "Five-year schedule" });
  await waitFor(() =>
    expect(within(preview).getAllByRole("row")[1]).toHaveTextContent("$1,000.00"),
  );
  const changed = performance.now();
  fireEvent.change(rate, { target: { value: "30" } });
  await waitFor(
    () => expect(within(preview).getAllByRole("row")[1]).toHaveTextContent("$1,500.00"),
    { timeout: 300, interval: 10 },
  );
  expect(performance.now() - changed).toBeLessThan(300);
  expect(PREVIEW_DEBOUNCE_MS).toBeLessThan(300);
  expect(sent.at(-1)?.body).toMatchObject({ book_method: "db", book_rate: "30" });
});

it("names what the preview still needs", async () => {
  serve();
  renderWithIntl(<AssetForm org={ORG} />);
  await userEvent.selectOptions(await screen.findByLabelText("Asset type"), FURNITURE);
  const picker = screen.getByRole("combobox", { name: "CCA class" });
  await waitFor(() => expect(picker).not.toHaveValue(""));
  picker.focus();
  await userEvent.keyboard("{Escape}{Escape}");
  expect(await screen.findByText("Can't calculate yet: the CCA class.")).toBeInTheDocument();
});

it("shows refusals under their fields and saves and registers", async () => {
  let refuse = true;
  const sent = serve({
    save: () =>
      refuse
        ? {
            status: 400,
            body: { cost: ["Enter the cost: an asset is registered with a cost above zero."] },
          }
        : { status: 201, body: asset() },
  });
  const navigate = vi.fn();
  renderWithIntl(<AssetForm org={ORG} navigate={navigate} />);
  await userEvent.selectOptions(await screen.findByLabelText("Asset type"), FURNITURE);
  await userEvent.type(screen.getByLabelText(/^Name/), "Reception desk");
  await userEvent.click(screen.getByRole("button", { name: "Save and register" }));
  expect(await screen.findByText("Review the fields marked below.")).toBeInTheDocument();
  expect(screen.getByLabelText(/^Cost/)).toHaveAttribute("aria-invalid", "true");
  expect(
    screen.getByText("Enter the cost: an asset is registered with a cost above zero."),
  ).toBeInTheDocument();
  refuse = false;
  await userEvent.type(screen.getByLabelText(/^Cost/), "10000");
  await userEvent.click(screen.getByRole("button", { name: "Save and register" }));
  await waitFor(() =>
    expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/accounting/fixed-assets/${DESK}`),
  );
  const created = sent.find((s) => s.method === "POST" && s.url.pathname.endsWith("/assets"));
  expect(created?.body).toMatchObject({ name: "Reception desk", register: true });
});

it("opens a draft with Register and Delete, a disposed asset read-only", async () => {
  serve({ asset: asset({ status: "draft", can_register: true, can_delete: true }) });
  const { unmount } = renderWithIntl(<AssetForm org={ORG} id={DESK} />);
  expect(await screen.findByRole("heading", { name: "FA-0001 · Reception desk" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Register" })).toBeEnabled();
  expect(screen.getByRole("button", { name: "Delete draft" })).toBeEnabled();
  unmount();
  serve({ asset: asset({ status: "disposed", can_edit: false }) });
  renderWithIntl(<AssetForm org={ORG} id={DESK} />);
  expect(
    await screen.findByText("This asset is disposed: its record is read-only."),
  ).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
  expect(screen.getByLabelText(/^Name/)).toBeDisabled();
});

it("converts values to the API's input and back", () => {
  const values = valuesOf(
    asset({ book_method: "db", book_rate: "20.00", useful_life_months: null }),
  );
  const input = inputOf({ ...values, cost: "$12,500.00", residual_value: "" });
  expect(input).toMatchObject({
    cost: "12500.00",
    residual_value: "0",
    book_method: "db",
    book_rate: "20.00",
    useful_life_months: null,
    cca_class_no: "8",
  });
});
