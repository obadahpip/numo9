/**
 * The public catalogue as the website reads it (Q-01-T06/T07): `GET /api/public/v1/catalogue/`
 * — packages with monthly / yearly prices (whole cents, CAD, before GST/HST), products, the
 * in-app feature matrix (gap-61) and the founding counter (U-08).
 */
export interface NextPrice {
  amount_cents: number;
  effective_from: string;
}

export interface CataloguePrice {
  amount_cents: number;
  currency: string;
  effective_from: string;
  next: NextPrice | null;
}

export type Interval = "month" | "year";

export interface ProductRef {
  code: string;
  name: string;
}

export interface CataloguePackage {
  code: string;
  name: string;
  description: string;
  products: ProductRef[];
  free_products: ProductRef[];
  limits: { max_org_users: number | null };
  founding_eligible: boolean;
  prices: Record<Interval, CataloguePrice | null>;
}

export interface CatalogueProduct {
  code: string;
  name: string;
  kind: "main" | "free_set" | "companion" | string;
  status: string;
  billable: boolean;
}

export interface MatrixProduct {
  code: string;
  name: string;
  kind: string;
  status: string;
  sort: number;
}

export interface MatrixRow {
  key: string;
  description: string;
  area: string;
  action: string;
  is_read_only: boolean;
  product: string;
  product_name: string;
  packages: string[];
}

export interface FeatureMatrix {
  products: MatrixProduct[];
  packages: { code: string; name: string; products: string[] }[];
  features: MatrixRow[];
}

export interface Founding {
  total: number;
  allocated: number;
  remaining: number;
  complete: boolean;
  eligible_packages: string[];
}

export interface Catalogue {
  version: number;
  currency: string;
  tax_behaviour: string;
  as_of: string;
  generated_at: string;
  locale: string;
  packages: CataloguePackage[];
  products: CatalogueProduct[];
  feature_matrix: FeatureMatrix;
  founding: Founding;
}

/** Where the catalogue on a page came from: the live API, or the build-time snapshot. */
export type CatalogueSource = "live" | "snapshot";

export interface CatalogueResult {
  catalogue: Catalogue;
  source: CatalogueSource;
}
