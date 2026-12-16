// Y-02-T37 (gap-61) — "What's in my package": the U-01 feature matrix
// (GET /o/{org}/package-features) shown like the web's Settings ▸ Package and features: the same
// products in the same order (products without features left out), the same features under each,
// a tick exactly where the API's row lists the package, the organisation's package selected first
// ("You are here"), "Kept after a downgrade" on read features, the same search (accents and case
// ignored, every word). Acceptance "Matrix equals web matrix" — RNTL + MSW.
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { entitlementsBody, entitlementsEndpoint, openMore, resetMoreState } from "@/test/more";
import { apiUrl, http, HttpResponse } from "@/test/msw";

import { matrixGroups } from "../matrix";

jest.setTimeout(30_000);

function product(code: string, name: string, featureCount: number, billable = true) {
  return {
    code,
    name,
    name_i18n_key: `catalogue.products.${code}`,
    kind: billable ? "product" : "free_set",
    kind_label: "",
    status: "active",
    status_label: "Active",
    billable,
    sort: 0,
    feature_count: featureCount,
  };
}

function feature(key: string, description: string, productCode: string, packages: string[]) {
  const names: Record<string, string> = {
    accounting: "Accounting",
    payroll: "Payroll",
    practice: "Practice",
  };
  return {
    key,
    description,
    description_i18n_key: `catalogue.features.${key}`,
    area: key.split(".")[1] ?? "",
    action: key.endsWith(".read") ? "read" : "write",
    is_read_only: key.endsWith(".read"),
    product: productCode,
    product_name: names[productCode] ?? productCode,
    packages,
  };
}

const MATRIX = {
  products: [
    product("accounting", "Accounting", 3),
    product("payroll", "Payroll", 2),
    product("finance", "Finance", 0),
    product("practice", "Practice", 1, false),
  ],
  packages: [
    { code: "start", name: "Start", products: ["accounting"] },
    { code: "grow", name: "Grow", products: ["accounting", "payroll"] },
    { code: "scale", name: "Scale", products: ["accounting", "payroll", "practice"] },
  ],
  features: [
    feature("accounting.invoices.write", "Send invoices and reminders", "accounting", [
      "start",
      "grow",
      "scale",
    ]),
    feature("accounting.invoices.read", "See invoices", "accounting", ["start", "grow", "scale"]),
    feature("accounting.approvals.approve", "Approve bills", "accounting", ["grow", "scale"]),
    feature("payroll.pay_runs.write", "Run payroll", "payroll", ["grow", "scale"]),
    feature("payroll.leave.write", "Manage leave and vacation pay", "payroll", ["grow", "scale"]),
    feature("practice.clients.read", "Clients' files (réservé)", "practice", ["scale"]),
  ],
  current_package: "grow",
};

const handlers = (matrix: unknown = MATRIX) => [
  entitlementsEndpoint(entitlementsBody(["accounting.core.read"])),
  http.get(apiUrl("/api/v1/o/:org/package-features"), () =>
    HttpResponse.json(matrix as Record<string, unknown>),
  ),
  http.get(apiUrl("/api/v1/o/:org/billing"), () =>
    HttpResponse.json({ detail: "No.", code: "permission_denied" }, { status: 403 }),
  ),
];

beforeEach(resetMoreState);

/** What the app shows: per product, per feature, ✓ or — for the selected package. */
function shownMarks(): Record<string, string> {
  const marks: Record<string, string> = {};
  for (const row of MATRIX.features) {
    const mark = screen.queryByTestId(`matrix-mark-${row.key}`, { includeHiddenElements: true });
    if (mark) marks[row.key] = String(mark.props.children);
  }
  return marks;
}

test("the matrix equals the web matrix: products, features and a tick per package", async () => {
  const app = await openMore("/subscription", handlers());
  await fireEvent.press(await screen.findByTestId("subscription-matrix"));
  await waitFor(() => expect(app.getPathname()).toBe("/subscription/features"));

  // products in the API's order, the one without features left out (web: feature_count > 0)
  await screen.findByTestId("matrix-product-accounting");
  expect(screen.getByTestId("matrix-product-payroll")).toBeTruthy();
  expect(screen.queryByTestId("matrix-product-finance")).toBeNull();
  expect(
    within(screen.getByTestId("matrix-product-practice")).getByText(
      "Free for every practice and organisation",
    ),
  ).toBeTruthy();

  // the organisation's package first, "You are here"
  expect(screen.getByTestId("package-you-are-here")).toBeTruthy();
  for (const pkg of MATRIX.packages) {
    await fireEvent.press(screen.getByTestId(`package-picker-${pkg.code}`));
    const expected = Object.fromEntries(
      MATRIX.features.map((row) => [row.key, row.packages.includes(pkg.code) ? "✓" : "—"]),
    );
    expect(shownMarks()).toEqual(expected);
    const count = MATRIX.features.filter((row) => row.packages.includes(pkg.code)).length;
    expect(screen.getByTestId("package-included-count")).toHaveTextContent(
      `${count} features included`,
    );
    expect(screen.queryByTestId("package-you-are-here") !== null).toBe(pkg.code === "grow");
  }

  // screen readers hear the words, not the mark
  await fireEvent.press(screen.getByTestId("package-picker-start"));
  expect(screen.getByLabelText(/Approve bills.*Not in Start/)).toBeTruthy();
  expect(
    screen.getByLabelText(/See invoices.*Included in Start.*Kept after a downgrade/),
  ).toBeTruthy();
});

test("search works like the web's: every word, accents and case ignored", async () => {
  await openMore("/subscription/features", handlers());
  await fireEvent.changeText(await screen.findByTestId("package-search"), "PAYROLL leave");
  expect(screen.getByTestId("package-results")).toHaveTextContent(
    "1 feature matches “PAYROLL leave”.",
  );
  expect(screen.getByTestId("matrix-feature-payroll.leave.write")).toBeTruthy();
  expect(screen.queryByTestId("matrix-product-accounting")).toBeNull();
  await fireEvent.changeText(screen.getByTestId("package-search"), "reserve");
  expect(screen.getByTestId("matrix-feature-practice.clients.read")).toBeTruthy();
  // the same groups as the shared grouping function (the web algorithm, frontend PackageFeaturesScreen)
  expect(matrixGroups(MATRIX as never, "reserve").map((g) => g.product.code)).toEqual(["practice"]);
});

test("no packages published yet: every feature under its product, no marks", async () => {
  await openMore(
    "/subscription/features",
    handlers({ ...MATRIX, packages: [], current_package: null }),
  );
  expect(await screen.findByTestId("package-matrix-no-packages")).toBeTruthy();
  expect(screen.getByTestId("matrix-feature-payroll.pay_runs.write")).toBeTruthy();
  expect(shownMarks()).toEqual({});
});

test("error with retry", async () => {
  let calls = 0;
  await openMore("/subscription/features", [
    ...handlers().slice(0, 1),
    http.get(apiUrl("/api/v1/o/:org/package-features"), () => {
      calls += 1;
      return calls === 1
        ? HttpResponse.json({ detail: "Down", code: "server_error" }, { status: 500 })
        : HttpResponse.json(MATRIX);
    }),
  ]);
  await fireEvent.press(await screen.findByText("Try again"));
  expect(await screen.findByTestId("matrix-product-accounting")).toBeTruthy();
});

test("fr-CA", async () => {
  await openMore("/subscription/features", handlers(), "fr-CA");
  expect(await screen.findByText("Vous êtes ici")).toBeTruthy();
  expect(screen.getByTestId("package-included-count")).toHaveTextContent(
    "5 fonctionnalités incluses",
  );
});
