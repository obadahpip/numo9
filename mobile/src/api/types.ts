// Y-01-T12: names for the generated OpenAPI types (src/api/schema.d.ts, never edited by hand).
import type { components, operations, paths } from "./schema";

export type { components, operations, paths };

/** A component schema of the internal API, e.g. `Schema<"Me">`. */
export type Schema<Name extends keyof components["schemas"]> = components["schemas"][Name];
