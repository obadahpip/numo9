// k6 load test of the public API (W-01-T36) — the staging equivalent of public_api_load.py.
//   k6 run -e BASE=https://staging.numo9.ca -e KEY=n9_live_… tools/loadtest/public_api.k6.js
// 50 requests/s for one organisation (constant arrival rate), mixed reads; fails when p95 ≥ 300 ms
// or more than 1 % of requests fail.
import http from "k6/http";
import { check } from "k6";

export const options = {
  scenarios: {
    mixed_reads: {
      executor: "constant-arrival-rate",
      rate: 50,
      timeUnit: "1s",
      duration: "5m",
      preAllocatedVUs: 50,
      maxVUs: 200,
    },
  },
  thresholds: {
    http_req_duration: ["p(95)<300"],
    http_req_failed: ["rate<0.01"],
  },
};

const PATHS = [
  "/api/public/v1/credential",
  "/api/public/v1/organisation",
  "/api/public/v1/contacts?limit=50",
  "/api/public/v1/invoices?limit=50",
  "/api/public/v1/accounts?limit=100",
  "/api/public/v1/tax-codes",
  "/api/public/v1/items?limit=50",
  "/api/public/v1/bills?limit=50",
  "/api/public/v1/payments?limit=50",
];

export default function () {
  const path = PATHS[Math.floor(Math.random() * PATHS.length)];
  const response = http.get(`${__ENV.BASE}${path}`, {
    headers: { Authorization: `Bearer ${__ENV.KEY}` },
  });
  check(response, { "status 200": (r) => r.status === 200 });
}
