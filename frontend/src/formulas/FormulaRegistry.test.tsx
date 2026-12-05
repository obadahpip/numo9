import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { FormulaRegistry } from "./FormulaRegistry";
import { diffExpression, diffInputs, tokenize, unknownNames } from "./formulaText";
import type { Formula, FormulaDetail } from "./formulasApi";

/**
 * H-11-T06 — Formula Registry admin: list with status and in-use badges, the default label,
 * highlighted expression, the test console, create a draft (inputs schema editor, undeclared names
 * flagged, Check), approve (hidden for the author with the reason), version history diff.
 */
afterEach(() => vi.unstubAllGlobals());

const INPUTS = [
  { name: "D", label: "Annual demand", unit: "units/year", min: "0", max: null, exclusive_min: false, sample: "1200" },
  { name: "S", label: "Ordering cost", unit: "CAD/order", min: "0", max: null, exclusive_min: false, sample: "50" },
  { name: "H", label: "Holding cost", unit: "CAD/unit/year", min: "0", max: null, exclusive_min: true, sample: "2" },
]; // prettier-ignore

const formula = (over: Partial<Formula>): Formula => ({
  id: "f1",
  key: "inventory.eoq",
  version: 1,
  name: "Economic order quantity (Wilson)",
  description: "",
  expression: "sqrt(2*D*S/H)",
  inputs: INPUTS,
  output_unit: "units/order",
  status: "approved",
  scope: "platform",
  owner: null,
  effective_from: "2000-01-01",
  source_note: "Numo9 default — replace with client formula",
  is_default: true,
  author: null,
  approved_by: null,
  approved_at: "2026-11-12T10:00:00Z",
  retired_at: null,
  created_at: "2026-11-12T10:00:00Z",
  in_use: true,
  can_edit: false,
  can_approve: true,
  ...over,
});

const DEFAULT = formula({});
const DRAFT = formula({
  id: "f2",
  version: 1,
  scope: "organisation",
  owner: "Maple & Pine",
  status: "draft",
  expression: "sqrt(2*D*S/(H*1.1))",
  is_default: false,
  source_note: "Client EOQ memo",
  author: "Dana Lee",
  approved_at: null,
  in_use: false,
  can_edit: true,
  can_approve: false,
});

function serve() {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        if (url.endsWith("/formulas/check"))
          return { body: { variables: ["D", "S", "H"], unused: [], sample_result: "244.94897" } };
        if (url.endsWith("/formulas/f1/test"))
          return { body: { value: "244.9489742783", output_unit: "units/order", inputs: {} } };
        if (url.endsWith("/formulas/f2/test"))
          return {
            status: 400,
            body: { code: "formulas.input_range", detail: "H must be above 0." },
          };
        if (url.endsWith("/formulas/f2/approve"))
          return {
            status: 400,
            body: { code: "formulas.self_approval", detail: "Another person must approve it." },
          };
        if (url.endsWith("/formulas/f1"))
          return { body: { ...DEFAULT, history: [DEFAULT] } satisfies FormulaDetail };
        if (url.endsWith("/formulas/f2"))
          return { body: { ...DRAFT, history: [DRAFT, DEFAULT] } satisfies FormulaDetail };
        if (url.endsWith("/formulas") && method === "POST") return { status: 201, body: DRAFT };
        if (url.includes("/formulas")) return { body: { results: [DEFAULT, DRAFT] } };
        return { body: {} };
      }),
    ),
  );
  return calls;
}

test("list, default label, highlighting and the test console", async () => {
  const user = userEvent.setup();
  const calls = serve();
  renderWithIntl(<FormulaRegistry org="acme" />);
  const list = await screen.findByRole("region", { name: "Formulas" });
  expect(within(list).getAllByText("Approved")).toHaveLength(1);
  expect(within(list).getByText("In use")).toBeInTheDocument();
  expect(within(list).getByText("This organisation")).toBeInTheDocument();
  await user.click(screen.getAllByRole("button", { name: "Open inventory.eoq v1" })[0]!);
  const detail = await screen.findByRole("article", { name: "inventory.eoq v1" });
  expect(
    within(detail).getByText("Numo9 default — replace with client formula"),
  ).toBeInTheDocument();
  const code = within(detail).getByLabelText("Formula with highlighting");
  expect(code.querySelector('[data-token="function"]')).toHaveTextContent("sqrt");
  expect(code.querySelectorAll('[data-token="input"]')).toHaveLength(3);
  expect(within(detail).getByText(/Approved by Numo9 on 2026-11-12/)).toBeInTheDocument();
  const console = within(detail).getByRole("region", { name: "Test console" });
  const demand = within(console).getByLabelText("Annual demand (D, units/year)");
  expect(demand).toHaveValue("1200");
  await user.click(within(console).getByRole("button", { name: "Run test" }));
  expect(await within(console).findByRole("status")).toHaveTextContent(
    "Result: 244.9489742783 units/order",
  );
  const test = calls.find((c) => c.url.endsWith("/f1/test"))!;
  expect(test.body).toEqual({ inputs: { D: "1200", S: "50", H: "2" } });
});

test("create a draft: inputs editor, undeclared names flagged, check and save", async () => {
  const user = userEvent.setup();
  const calls = serve();
  renderWithIntl(<FormulaRegistry org="acme" />);
  await screen.findByRole("region", { name: "Formulas" });
  await user.click(screen.getByRole("button", { name: "New formula" }));
  const dialog = await screen.findByRole("dialog", { name: "New formula" });
  await user.type(within(dialog).getByLabelText("Key"), "inventory.eoq");
  await user.type(within(dialog).getByLabelText("Name"), "Client EOQ");
  await user.type(within(dialog).getByRole("textbox", { name: /^Formula/ }), "sqrt(2*D*S/H)");
  expect(within(dialog).getByText("Not declared as inputs: D, S, H")).toBeInTheDocument();
  await user.type(within(dialog).getByLabelText("Name of input 1"), "D");
  await user.type(within(dialog).getByLabelText("Sample of input 1"), "1200");
  await user.click(within(dialog).getByRole("button", { name: "Add input" }));
  await user.type(within(dialog).getByLabelText("Name of input 2"), "S");
  await user.click(within(dialog).getByRole("button", { name: "Add input" }));
  await user.type(within(dialog).getByLabelText("Name of input 3"), "H");
  await user.click(within(dialog).getByLabelText("Above min of input 3"));
  expect(within(dialog).queryByText(/Not declared as inputs/)).toBeNull();
  await user.click(within(dialog).getByRole("button", { name: "Verify" }));
  expect(await within(dialog).findByRole("status")).toHaveTextContent(
    "Valid. On the samples it gives 244.94897",
  );
  await user.click(within(dialog).getByRole("button", { name: "Save draft" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  const post = calls.find((c) => c.url.endsWith("/formulas") && c.method === "POST")!;
  expect(post.body).toMatchObject({
    key: "inventory.eoq",
    name: "Client EOQ",
    expression: "sqrt(2*D*S/H)",
    inputs: [{ name: "D", sample: "1200" }, { name: "S" }, { name: "H", exclusive_min: true }],
  });
  expect(await screen.findByText("Draft saved.")).toBeInTheDocument();
});

test("author sees why approval needs someone else; history diff", async () => {
  const user = userEvent.setup();
  serve();
  renderWithIntl(<FormulaRegistry org="acme" />);
  await screen.findByRole("region", { name: "Formulas" });
  const row = screen.getAllByRole("button", { name: "Open inventory.eoq v1" })[1]!;
  await user.click(row);
  const detail = await screen.findByRole("article", { name: "inventory.eoq v1" });
  expect(within(detail).getByText("Client EOQ memo")).toBeInTheDocument();
  expect(within(detail).queryByRole("button", { name: "Approve" })).toBeNull();
  expect(
    within(detail).getByText("Another person must approve a version you wrote."),
  ).toBeInTheDocument();
  expect(within(detail).getByRole("button", { name: "Edit draft" })).toBeInTheDocument();
  const diff = detail.querySelector("[data-diff-expression]")!;
  const added = [...diff.querySelectorAll("ins")];
  expect(added.map((e) => e.lastChild?.textContent)).toEqual(["(", "* 1.1", ")"]);
  expect(added[0]!.querySelector(".sr-only")).toHaveTextContent("added");
  expect(diff.querySelector("del")).toBeNull();
  expect(within(detail).getByText("Changes from v1 to v1")).toBeInTheDocument();
  await user.click(within(detail).getByRole("button", { name: "Run test" }));
  expect(await within(detail).findByRole("alert")).toHaveTextContent("H must be above 0.");
});

test("text helpers: tokens, unknown names, diffs", () => {
  expect(tokenize("max(a, 2)", ["a"]).map((t) => t.kind)).toEqual([
    "function",
    "paren",
    "input",
    "comma",
    "space",
    "number",
    "paren",
  ]);
  expect(unknownNames("sqrt(x) + y*x + sqrt", ["y"])).toEqual(["x", "sqrt"]);
  expect(diffExpression("d*L + SS", "d*L + SS*1.2")).toEqual([
    { op: "same", text: "d * L + SS" },
    { op: "add", text: "* 1.2" },
  ]);
  expect(diffInputs(INPUTS, [{ ...INPUTS[0]!, unit: "units/yr" }, INPUTS[1]!])).toEqual([
    { name: "D", change: "changed", fields: ["unit"] },
    { name: "H", change: "removed", fields: [] },
  ]);
});
