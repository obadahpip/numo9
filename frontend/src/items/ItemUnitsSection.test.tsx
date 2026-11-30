import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import type { Conversion } from "./api";
import { CHAIR, ORG, UNITS, item, serveJson } from "./fixtures";
import { ItemEditor, fieldErrors, inputOf, valuesOf } from "./ItemEditor";
import { ItemUnitsSection, type ItemUnitValues } from "./ItemUnitsSection";

/**
 * H-02-T12 — the item editor's Units section: base, purchase and sales units and precision; the
 * item's conversions with the global ones (add, remove); the live tester shows "2 box = 24 ea"
 * with the path; a locked base unit says why; the 409 base-unit lock lands on the field.
 */
afterEach(() => vi.unstubAllGlobals());

const ref = (code: string) => {
  const unit = UNITS.find((u) => u.code === code)!;
  return { id: unit.id, code: unit.code, name: unit.name };
};
const BOX_EA: Conversion = {
  id: "cv-1",
  item: { id: CHAIR, code: "CH-100", name: "Oak dining chair" },
  scope: "item",
  from_unit: ref("box"),
  to_unit: ref("ea"),
  factor: "12",
  label: "1 box = 12 ea",
};
const CASE_BOX: Conversion = {
  ...BOX_EA,
  id: "cv-2",
  from_unit: ref("case"),
  to_unit: ref("box"),
  factor: "2",
  label: "1 case = 2 box",
};
const KG_G: Conversion = {
  ...BOX_EA,
  id: "cv-3",
  item: null,
  scope: "global",
  from_unit: ref("kg"),
  to_unit: ref("g"),
  factor: "1000",
  label: "1 kg = 1000 g",
};

function serve() {
  const sent: { path: string; method: string; body: Record<string, unknown>; query: string }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
        sent.push({ path: url.pathname, method, body, query: url.search });
        if (url.pathname.endsWith("/units/convert")) {
          const qty = url.searchParams.get("qty") ?? "";
          if (qty.includes("kg"))
            return {
              status: 400,
              body: {
                code: "inventory.unit.no_conversion",
                detail: "Numo9 doesn't know how many ea are in a kg for CH-100 Oak dining chair.",
              },
            };
          const cases = qty.includes("case");
          return {
            body: {
              quantity: "2",
              from: ref(cases ? "case" : "box"),
              to: ref("ea"),
              factor: cases ? "24" : "12",
              result: cases ? "48" : "24",
              residual: "0",
              path: cases ? ["case", "box", "ea"] : ["box", "ea"],
              steps: [],
              text: cases ? "2 case = 48 ea" : "2 box = 24 ea",
            },
          };
        }
        if (url.pathname.endsWith("/conversions") && method === "POST")
          return { status: 201, body: CASE_BOX };
        if (url.pathname.endsWith("/conversions")) return { body: { results: [BOX_EA, KG_G] } };
        if (url.pathname.includes("/conversions/")) return { status: 204, body: null };
        if (url.pathname.endsWith("/inventory/units")) return { body: { results: UNITS } };
        return { body: { results: [] } };
      }),
    ),
  );
  return sent;
}

const VALUES: ItemUnitValues = {
  base_unit: "unit-ea",
  purchase_unit: "unit-box",
  sales_unit: null,
  quantity_precision: "0",
};

function Harness({ locked = null }: { locked?: string | null }) {
  return (
    <ItemUnitsSection
      org={ORG}
      itemId={CHAIR}
      values={VALUES}
      onChange={() => undefined}
      locked={locked}
      delay={0}
    />
  );
}

test("the live tester shows 2 box = 24 ea", async () => {
  const sent = serve();
  const user = userEvent.setup();
  renderWithIntl(<Harness />);
  await screen.findByText("1 box = 12 ea");
  await user.type(screen.getByLabelText("Quantity with a unit"), "2 box");
  const result = await screen.findByText("2 box = 24 ea");
  expect(result).toBeInTheDocument();
  const call = sent.filter((s) => s.path.endsWith("/units/convert")).at(-1)!;
  expect(new URLSearchParams(call.query).get("item")).toBe(CHAIR);
  expect(new URLSearchParams(call.query).get("to")).toBe("ea");
});

test("the tester shows the path of a chain and explains a missing conversion", async () => {
  serve();
  const user = userEvent.setup();
  renderWithIntl(<Harness />);
  await screen.findByText("1 box = 12 ea");
  const probe = screen.getByLabelText("Quantity with a unit");
  await user.type(probe, "2 case");
  expect(await screen.findByText("2 case = 48 ea")).toBeInTheDocument();
  expect(screen.getByText("via case → box → ea")).toBeInTheDocument();
  await user.clear(probe);
  await user.type(probe, "3 kg");
  expect(await screen.findByText(/doesn't know how many ea are in a kg/)).toBeInTheDocument();
  await user.clear(probe);
  await user.type(probe, "2 crate");
  expect(await screen.findByText(/doesn't know the unit “crate”/)).toBeInTheDocument();
});

test("the conversion table lists the item's and the global ones; add and remove", async () => {
  const sent = serve();
  const user = userEvent.setup();
  renderWithIntl(<Harness />);
  const table = await screen.findByRole("table");
  expect(within(table).getByText("1 box = 12 ea")).toBeInTheDocument();
  expect(within(table).getByText("All items (global)")).toBeInTheDocument();
  // A global conversion can't be removed from here.
  expect(screen.queryByRole("button", { name: "Remove 1 kg = 1000 g" })).not.toBeInTheDocument();
  await user.selectOptions(screen.getByLabelText("From unit"), "unit-case");
  await user.type(screen.getByLabelText("Factor"), "2");
  await user.selectOptions(screen.getByLabelText("To unit"), "unit-box");
  await user.click(screen.getByRole("button", { name: "Add conversion" }));
  await waitFor(() =>
    expect(sent.find((s) => s.method === "POST")?.body).toEqual({
      item: CHAIR,
      from_unit: "unit-case",
      to_unit: "unit-box",
      factor: "2",
    }),
  );
  await user.click(screen.getByRole("button", { name: "Remove 1 box = 12 ea" }));
  await waitFor(() =>
    expect(sent.some((s) => s.method === "DELETE" && s.path.endsWith("/conversions/cv-1"))).toBe(
      true,
    ),
  );
});

test("a locked base unit is disabled and says why", async () => {
  serve();
  renderWithIntl(<Harness locked="CH-100 Oak dining chair has stock movements." />);
  await screen.findByText("1 box = 12 ea");
  expect(screen.getByLabelText("Base unit (stock is held in it)")).toBeDisabled();
  expect(
    screen.getByText("Base unit locked — CH-100 Oak dining chair has stock movements."),
  ).toBeInTheDocument();
});

test("the editor sends the units and maps the 409 base-unit lock to the field", () => {
  const saved = item({
    base_unit: ref("ea"),
    purchase_unit: ref("box"),
    sales_unit: null,
    quantity_precision: 0,
  });
  const values = valuesOf(saved);
  expect(values).toMatchObject({
    base_unit: "unit-ea",
    purchase_unit: "unit-box",
    quantity_precision: "0",
  });
  expect(inputOf(values)).toMatchObject({
    base_unit: "unit-ea",
    purchase_unit: "unit-box",
    sales_unit: null,
    quantity_precision: 0,
  });
  expect(inputOf({ ...values, base_unit: null })).not.toHaveProperty("base_unit");
  expect(
    fieldErrors({ code: "inventory.item.base_unit_locked", detail: "Locked.", field: "base_unit" }),
  ).toEqual({ base_unit: "Locked." });
});

test("the item editor has a Units section", async () => {
  serve();
  renderWithIntl(<ItemEditor org={ORG} navigate={() => undefined} inventoryIncluded />);
  expect(await screen.findByText("Units", { selector: "summary" })).toBeInTheDocument();
  expect(
    await screen.findByText("Save the item first, then add its conversions."),
  ).toBeInTheDocument();
});
