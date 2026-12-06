import { describe, expect, it } from "vitest";

import {
  offeredQuickCreates,
  QUICK_CREATE,
  quickCreateFor,
  quickCreateUrl,
  shortcutOf,
  shortcutsOf,
} from "./quickCreate";
import { shortcutFor } from "./shortcuts";

describe("quick-create registry (A-09-T06)", () => {
  it("documents the thirteen shortcuts N I, N B, N C, N Q, N P, N J, N S, N R, N A, N T, N L, N W, N U", () => {
    expect(QUICK_CREATE.map(shortcutOf)).toEqual([
      "N I",
      "N B",
      "N C",
      "N Q",
      "N P",
      "N J",
      "N S",
      "N R",
      "N A",
      "N T",
      "N L",
      "N W",
      "N U",
    ]);
    expect(new Set(QUICK_CREATE.map((e) => e.key)).size).toBe(13);
    for (const entry of QUICK_CREATE) {
      expect(entry.permission).toMatch(/^[a-z_]+\.[a-z_]+\.[a-z_]+$/);
      expect(entry.feature).toBeTruthy();
    }
  });

  it("finds the entry of a key, any case", () => {
    expect(quickCreateFor("c")?.id).toBe("contact");
    expect(quickCreateFor("Z")).toBeUndefined();
  });

  it("offers what is available and permitted, locked when the package lacks it", () => {
    const all = offeredQuickCreates(null, () => null).map((o) => o.entry.id);
    expect(all).toEqual([
      "invoice",
      "bill",
      "contact",
      "quote",
      "purchase-order",
      "journal",
      "spend",
      "receive",
      "bank-account",
      "transfer", // F-06-T08: the transfer dialog is here
      "loan", // FN-01-T15: the loan editor
      "pay-run", // N-02-T19: the pay-run wizard
      "user",
    ]);
    const none = offeredQuickCreates(new Set(["contacts.contacts.view"]), () => null);
    expect(none).toEqual([]);
    const locked = offeredQuickCreates(new Set(["contacts.contacts.manage"]), (f) =>
      f.startsWith("accounting.") ? "Part of Accounting" : null,
    );
    expect(locked).toEqual([{ entry: QUICK_CREATE[2], reason: "Part of Accounting" }]);
  });

  it("invoices (D-03a-T17): New invoice N I for people who write invoices", () => {
    expect(quickCreateFor("i")?.path).toBe("sales/invoices/new");
    const seller = offeredQuickCreates(new Set(["sales.invoices.write"]), () => null);
    expect(seller.map((o) => o.entry.id)).toEqual(["invoice"]);
  });

  it("purchase orders (E-01-T11): New purchase order N P for people who write POs", () => {
    expect(quickCreateFor("p")?.path).toBe("purchases/orders/new");
    const buyer = offeredQuickCreates(new Set(["purchases.orders.write"]), () => null);
    expect(buyer.map((o) => o.entry.id)).toEqual(["purchase-order"]);
  });

  it("bills (E-02-T16): New bill N B for people who enter bills", () => {
    expect(quickCreateFor("b")?.path).toBe("purchases/bills/new");
    const clerk = offeredQuickCreates(new Set(["purchases.bills.write"]), () => null);
    expect(clerk.map((o) => o.entry.id)).toEqual(["bill"]);
  });

  it("banking (F-01-T13): Spend money N S, Receive money N R, Add bank account N A", () => {
    expect(quickCreateFor("s")?.path).toBe("banking/spend");
    expect(quickCreateFor("r")?.path).toBe("banking/receive");
    expect(quickCreateFor("a")?.path).toBe("banking?add=1");
    const banker = offeredQuickCreates(new Set(["accounting.banking.transact"]), () => null);
    expect(banker.map((o) => o.entry.id)).toEqual(["spend", "receive"]);
    const manager = offeredQuickCreates(new Set(["accounting.banking.manage"]), () => null);
    expect(manager.map((o) => o.entry.id)).toEqual(["bank-account"]);
  });

  it("transfer money (F-06-T08): N T and Alt+T open the transfer dialog for people who transfer", () => {
    const entry = quickCreateFor("t");
    expect(entry && quickCreateUrl("acme", entry)).toBe("/o/acme/banking/transfer");
    expect(entry && shortcutsOf(entry)).toEqual(["N T", "Alt+T"]);
    const keys = { ctrlKey: false, metaKey: false };
    expect(shortcutFor({ key: "t", altKey: true, ...keys }, null, 0)).toEqual({
      kind: "create",
      entry,
    });
    // ⌥T on a Mac types "†": the physical key counts
    expect(shortcutFor({ key: "†", code: "KeyT", altKey: true, ...keys }, null, 0)).toEqual({
      kind: "create",
      entry,
    });
    expect(shortcutFor({ key: "x", code: "KeyX", altKey: true, ...keys }, null, 0)).toEqual({
      kind: "none",
    });
    expect(shortcutFor({ key: "t", altKey: true, ctrlKey: true, metaKey: false }, null, 0)).toEqual(
      { kind: "none" },
    );
    const mover = offeredQuickCreates(new Set(["accounting.banking.transfer"]), () => null);
    expect(mover.map((o) => o.entry.id)).toEqual(["transfer"]);
  });

  it("pay runs (N-02-T19): Alt+P and N W open the pay-run wizard, locked without Payroll", () => {
    const run = quickCreateFor("w");
    expect(run?.id).toBe("pay-run");
    expect(run && quickCreateUrl("acme", run)).toBe("/o/acme/payroll/runs/new");
    expect(run && shortcutsOf(run)).toEqual(["N W", "Alt+P"]);
    const keys = { ctrlKey: false, metaKey: false };
    expect(shortcutFor({ key: "p", altKey: true, ...keys }, null, 0)).toEqual({
      kind: "create",
      entry: run,
    });
    // ⌥P on a Mac types "π": the physical key counts
    expect(shortcutFor({ key: "π", code: "KeyP", altKey: true, ...keys }, null, 0)).toEqual({
      kind: "create",
      entry: run,
    });
    const preparer = offeredQuickCreates(new Set(["payroll.runs.prepare"]), (feature) =>
      feature.startsWith("payroll.") ? "Part of Payroll" : null,
    );
    expect(preparer).toEqual([{ entry: run, reason: "Part of Payroll" }]);
  });

  it("loans (FN-01-T15): Add loan with N L and Alt+Shift+L, locked without Finance", () => {
    const loan = quickCreateFor("l");
    expect(loan?.path).toBe("finance/loans/new");
    expect(loan && shortcutsOf(loan)).toEqual(["N L", "Alt+Shift+L"]);
    const keys = { ctrlKey: false, metaKey: false };
    expect(shortcutFor({ key: "L", altKey: true, shiftKey: true, ...keys }, null, 0)).toEqual({
      kind: "create",
      entry: loan,
    });
    expect(
      shortcutFor({ key: "Ò", code: "KeyL", altKey: true, shiftKey: true, ...keys }, null, 0),
    ).toEqual({ kind: "create", entry: loan });
    // Alt+L alone isn't a shortcut; Alt+Shift+T isn't the transfer's.
    expect(shortcutFor({ key: "l", altKey: true, ...keys }, null, 0)).toEqual({ kind: "none" });
    expect(shortcutFor({ key: "T", altKey: true, shiftKey: true, ...keys }, null, 0)).toEqual({
      kind: "none",
    });
    const owner = offeredQuickCreates(new Set(["finance.loans.manage"]), (f) =>
      f.startsWith("finance.") ? "Part of Finance" : null,
    );
    expect(owner).toEqual([{ entry: loan, reason: "Part of Finance" }]);
    expect(quickCreateUrl("acme", loan!)).toBe("/o/acme/finance/loans/new");
  });
});
