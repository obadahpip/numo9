/**
 * Client for the T619 transmitter settings (N-08-T04): `GET` / `PUT
 * /api/v1/o/<org>/payroll/year-end/transmitter`. Every call resolves (never throws on an HTTP
 * error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export const TRANSMITTER_FIELDS = [
  "transmitter_number",
  "transmitter_type",
  "transmitter_name",
  "language",
  "contact_name",
  "contact_phone",
  "contact_extension",
  "contact_email",
  "contact_email_2",
] as const;

export type TransmitterField = (typeof TRANSMITTER_FIELDS)[number];

export interface Choice {
  value: string;
  label: string;
}

export type TransmitterValues = Record<TransmitterField, string>;

export interface Transmitter extends TransmitterValues {
  saved: boolean;
  number_kind: "mm" | "bn15" | "bn9" | "trust" | "nr4" | null;
  complete: boolean;
  missing: TransmitterField[];
  choices: { transmitter_type: Choice[]; language: Choice[] };
}

export interface TransmitterRefusal {
  code?: string;
  errors?: Partial<Record<TransmitterField | "__all__", string[]>>;
  detail?: string;
}

const url = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/payroll/year-end/transmitter`;

export const transmitterApi = {
  get: (org: string): Promise<ApiResult<Transmitter>> => apiRequest<Transmitter>(url(org)),
  save: (org: string, values: Partial<TransmitterValues>): Promise<ApiResult<Transmitter>> =>
    apiRequest<Transmitter>(url(org), { method: "PUT", body: values }),
};
