// Y-02-T37: the feature matrix ("What's in my package") from the U-01 catalogue export
// GET /o/{org}/package-features — grouped and searched exactly like the web page
// (frontend/src/catalogue/PackageFeaturesScreen.tsx): products with features, in the API's order,
// each with its features; a search keeps the features whose description, key and product name
// contain every word (accents and case ignored). Which package includes a feature is the API's
// `packages` list of the row — never decided here.
import type { Schema } from "@/api";

export type OrganisationMatrix = Schema<"OrganisationMatrix">;
export type MatrixProduct = Schema<"Product">;
export type MatrixRow = Schema<"MatrixRow">;

export interface MatrixGroup {
  product: MatrixProduct;
  rows: MatrixRow[];
}

export const normalise = (text: string) =>
  text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLocaleLowerCase();

export function matrixGroups(matrix: OrganisationMatrix, query = ""): MatrixGroup[] {
  const words = normalise(query).split(/\s+/).filter(Boolean);
  return matrix.products
    .filter((product) => product.feature_count > 0)
    .map((product) => ({
      product,
      rows: matrix.features.filter((row) => {
        if (row.product !== product.code) return false;
        const text = normalise(`${row.description} ${row.key} ${row.product_name}`);
        return words.every((word) => text.includes(word));
      }),
    }))
    .filter((group) => group.rows.length > 0);
}

/** Is `row` included in package `code`? (the API's answer) */
export const includedIn = (row: MatrixRow, code: string) => row.packages.includes(code);
