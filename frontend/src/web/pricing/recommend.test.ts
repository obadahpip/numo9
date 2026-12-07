import type { CataloguePackage } from "../catalogue/types";
import { monthlyCents, needsFor, recommend } from "./recommend";

function pkg(
  code: string,
  products: string[],
  month: number | null,
  year?: number,
): CataloguePackage {
  const price = (cents: number) => ({
    amount_cents: cents,
    currency: "CAD",
    effective_from: "2026-01-01",
    next: null,
  });
  return {
    code,
    name: code,
    description: "",
    products: products.map((p) => ({ code: p, name: p })),
    free_products: [],
    limits: { max_org_users: null },
    founding_eligible: false,
    prices: { month: month === null ? null : price(month), year: year ? price(year) : null },
  };
}

const STARTER = pkg("starter", ["accounting"], 2900);
const BOOKS = pkg("books", ["accounting", "tax"], 3900);
const GROWTH = pkg("growth", ["accounting", "tax", "payroll"], 5900);
const COMPLETE = pkg("complete", ["accounting", "tax", "payroll", "inventory", "finance"], 9900);
const ALL = [STARTER, BOOKS, GROWTH, COMPLETE];

const no = { employees: false, stock: false, salesTax: false };

describe("package recommender rules (Q-01-T13)", () => {
  it("needs: accounting always, then tax / payroll / inventory from the answers", () => {
    expect(needsFor(no)).toEqual(["accounting"]);
    expect(needsFor({ employees: true, stock: true, salesTax: true })).toEqual([
      "accounting",
      "tax",
      "payroll",
      "inventory",
    ]);
  });

  it("three no's → the cheapest package with accounting", () => {
    expect(recommend(no, ALL)).toEqual({
      code: "starter",
      covers: true,
      needs: ["accounting"],
      missing: [],
    });
  });

  it("sales tax only → the cheapest package with tax", () => {
    expect(recommend({ ...no, salesTax: true }, ALL)?.code).toBe("books");
  });

  it("employees → a package with Payroll (Payroll implies the cheapest that has it)", () => {
    expect(recommend({ ...no, employees: true }, ALL)?.code).toBe("growth");
  });

  it("stock → the only package with Inventory", () => {
    expect(recommend({ employees: true, stock: true, salesTax: true }, ALL)?.code).toBe("complete");
  });

  it("is driven by live data: a cheaper covering package wins when the catalogue changes", () => {
    const payrollLite = pkg("payroll-lite", ["accounting", "payroll"], 4500);
    expect(recommend({ ...no, employees: true }, [...ALL, payrollLite])?.code).toBe("payroll-lite");
  });

  it("price ties go to fewer products, then display order", () => {
    const a = pkg("a", ["accounting", "tax", "finance"], 3900);
    expect(recommend({ ...no, salesTax: true }, [a, BOOKS])?.code).toBe("books");
    const b = pkg("b", ["accounting", "tax"], 3900);
    expect(recommend({ ...no, salesTax: true }, [b, BOOKS])?.code).toBe("b");
  });

  it("uses yearly ÷ 12 when a package isn't sold monthly; unsold packages are skipped", () => {
    const yearly = pkg("yearly", ["accounting"], null, 24000); // 20.00 a month
    expect(monthlyCents(yearly)).toBe(2000);
    expect(recommend(no, [STARTER, yearly])?.code).toBe("yearly");
    const unsold = pkg("unsold", ["accounting"], null);
    expect(recommend(no, [unsold])).toBeNull();
  });

  it("nothing covers every need → the closest package, with what no package offers", () => {
    const result = recommend({ employees: true, stock: true, salesTax: false }, [STARTER, GROWTH]);
    expect(result).toEqual({
      code: "growth",
      covers: false,
      needs: ["accounting", "payroll", "inventory"],
      missing: ["inventory"],
    });
  });

  it("an empty catalogue recommends nothing", () => {
    expect(recommend(no, [])).toBeNull();
  });
});
