/**
 * Package recommender (Q-01-T13, [EXTRA] E11): three yes/no questions → the package to suggest,
 * computed from the live catalogue (never a hard-coded package).
 *
 * Needs: Accounting always; Payroll if you pay employees; Inventory if you track stock; Tax if you
 * file GST/HST or QST returns. Rules, in order:
 * 1. only packages with a price (monthly, else yearly ÷ 12) are candidates;
 * 2. among the candidates whose products cover every need, the cheapest monthly price wins (a tie
 *    goes to the package with fewer products, then display order);
 * 3. when no package covers every need, the one covering the most needs wins (then the cheapest),
 *    and `missing` names the products no package offers;
 * 4. no candidate at all → null.
 */
import type { CataloguePackage } from "../catalogue/types";

export interface RecommenderAnswers {
  employees: boolean;
  stock: boolean;
  salesTax: boolean;
}

export interface Recommendation {
  code: string;
  covers: boolean;
  needs: string[];
  missing: string[];
}

export function needsFor(answers: RecommenderAnswers): string[] {
  return [
    "accounting",
    ...(answers.salesTax ? ["tax"] : []),
    ...(answers.employees ? ["payroll"] : []),
    ...(answers.stock ? ["inventory"] : []),
  ];
}

/** Monthly price in cents (yearly ÷ 12 when only sold yearly), or null when not sold. */
export function monthlyCents(pkg: CataloguePackage): number | null {
  if (pkg.prices.month) return pkg.prices.month.amount_cents;
  if (pkg.prices.year) return Math.round(pkg.prices.year.amount_cents / 12);
  return null;
}

export function recommend(
  answers: RecommenderAnswers,
  packages: readonly CataloguePackage[],
): Recommendation | null {
  const needs = needsFor(answers);
  const candidates = packages
    .map((pkg, order) => ({ pkg, order, price: monthlyCents(pkg) }))
    .filter((c): c is { pkg: CataloguePackage; order: number; price: number } => c.price !== null);
  if (candidates.length === 0) return null;
  const covered = (pkg: CataloguePackage) => {
    const codes = new Set(pkg.products.map((p) => p.code));
    return needs.filter((need) => codes.has(need)).length;
  };
  const ranked = [...candidates].sort(
    (a, b) =>
      covered(b.pkg) - covered(a.pkg) ||
      a.price - b.price ||
      a.pkg.products.length - b.pkg.products.length ||
      a.order - b.order,
  );
  const best = ranked[0]!.pkg;
  const offered = new Set(packages.flatMap((pkg) => pkg.products.map((p) => p.code)));
  const bestCodes = new Set(best.products.map((p) => p.code));
  return {
    code: best.code,
    covers: needs.every((need) => bestCodes.has(need)),
    needs,
    missing: needs.filter((need) => !offered.has(need)),
  };
}
