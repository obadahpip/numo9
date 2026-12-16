// Y-01-T37: the entitlement decision — bootstrap + the 402s of the session.
import { GatedError, type ApiErrorInit } from "@/api";

import { clearGated, gatedStore, recordGatedError } from "../store";
import { decideEntitlement, isWrite, productOf, type Entitlements } from "../decide";

function entitlements(over: Partial<Entitlements> = {}): Entitlements {
  return {
    organisation: "org-1",
    mode: "full",
    reason: "active",
    since: null,
    grace_until: null,
    trial_ends_at: null,
    trial_days_left: null,
    package: "complete",
    package_name: "Complete",
    status: "active",
    founding: false,
    products: ["accounting", "payroll"],
    read_products: [],
    features: [
      "payroll.hr_leave.read",
      "payroll.hr_leave.write",
      "accounting.expense_claims.read",
      "accounting.expense_claims.write",
    ],
    version: "v1",
    product_names: { payroll: "Payroll", accounting: "Accounting" },
    packages_by_product: { payroll: [{ code: "complete", name: "Complete" }] },
    time_zone: "America/Toronto",
    viewer: { can_change_package: true },
    ...over,
  } as Entitlements;
}

function gatedError(body: Record<string, unknown>): GatedError {
  const init: ApiErrorInit = {
    status: 402,
    code: typeof body.code === "string" ? body.code : null,
    message: "Payroll isn't in your package.",
    reference: "mob-1",
    body,
  };
  return new GatedError(init, body);
}

const PAYROLL_402 = {
  code: "entitlement.feature_not_in_package",
  feature: "payroll.hr_leave.write",
  product: "payroll",
  product_name: "Payroll",
  packages: [{ code: "complete", name: "Complete" }],
};

afterEach(() => clearGated());

test("product and write of a feature key", () => {
  expect(productOf("payroll.pay_runs.write")).toBe("payroll");
  expect(productOf("app.bank.feeds.read")).toBe("app.bank");
  expect(isWrite("payroll.core.read")).toBe(false);
  expect(isWrite("purchases.expenses.own")).toBe(true);
});

test("the bootstrap decides when the session saw no 402", () => {
  const data = entitlements({ features: ["accounting.expense_claims.write"] });
  expect(decideEntitlement({ feature: "@core", data }).state).toBe("allowed");
  expect(decideEntitlement({ feature: "accounting.expense_claims.write", data }).state).toBe(
    "allowed",
  );
  const leave = decideEntitlement({ feature: "payroll.hr_leave.write", data });
  expect(leave).toMatchObject({ state: "gated", reason: "package", productName: "Payroll" });
  expect(leave.packages).toEqual([{ code: "complete", name: "Complete" }]);
  // no bootstrap: loading while it loads, allowed when unavailable (the server still refuses)
  expect(decideEntitlement({ feature: "payroll.core.read", loading: true }).state).toBe("loading");
  expect(decideEntitlement({ feature: "payroll.core.read" }).state).toBe("allowed");
});

test("a write 402 newer than the bootstrap gates the product's writes, not its reads", () => {
  expect(recordGatedError("org-1", gatedError(PAYROLL_402), 2_000)).toBe(true);
  const { refused } = gatedStore.getState();
  const input = { data: entitlements(), dataUpdatedAt: 1_000, refused: refused["org-1"] };
  expect(decideEntitlement({ ...input, feature: "payroll.core.write" })).toMatchObject({
    state: "gated",
    reason: "package",
    productName: "Payroll",
  });
  expect(decideEntitlement({ ...input, feature: "payroll.hr_leave.read" }).state).toBe("allowed");
  expect(decideEntitlement({ ...input, feature: "accounting.expense_claims.write" }).state).toBe(
    "allowed",
  );
  // a newer bootstrap that includes Payroll again (upgraded on the web) wins
  expect(
    decideEntitlement({ ...input, dataUpdatedAt: 3_000, feature: "payroll.hr_leave.write" }).state,
  ).toBe("allowed");
  // other organisations are not affected
  expect(gatedStore.getState().refused["org-2"]).toBeUndefined();
});

test("a read 402 gates reads too; a read-only 402 gates every write", () => {
  recordGatedError("org-1", gatedError({ ...PAYROLL_402, feature: "payroll.core.read" }), 2_000);
  recordGatedError(
    "org-1",
    gatedError({ code: "entitlement.organisation_read_only", reason: "payment_failed" }),
    2_000,
  );
  const s = gatedStore.getState();
  const input = {
    data: entitlements(),
    dataUpdatedAt: 1_000,
    refused: s.refused["org-1"],
    readOnly: s.readOnly["org-1"] ?? null,
  };
  expect(decideEntitlement({ ...input, feature: "payroll.core.read" }).state).toBe("gated");
  expect(decideEntitlement({ ...input, feature: "accounting.expense_claims.write" })).toMatchObject(
    { state: "gated", reason: "read_only" },
  );
  expect(decideEntitlement({ ...input, feature: "accounting.expense_claims.read" }).state).toBe(
    "allowed",
  );
  expect(recordGatedError("org-1", new Error("boom"))).toBe(false);
  expect(recordGatedError(null, gatedError(PAYROLL_402))).toBe(false);
  clearGated("org-1");
  expect(gatedStore.getState()).toEqual({ refused: {}, readOnly: {} });
});
