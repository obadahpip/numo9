// Y-01-T12: header names the backend reads or sends.

/** The backend's active-organisation header (numo9.tenancy.middleware, A-01-T03). */
export const ORG_HEADER = "X-Numo9-Org";
/** Support reference: sent by the client, echoed by the API (numo9.audit.context, A-04-T04). */
export const REQUEST_ID_HEADER = "X-Request-ID";
export const CLIENT_HEADER = "X-Client";
export const IDEMPOTENCY_HEADER = "Idempotency-Key";
