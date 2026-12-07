/**
 * S-05-T11 — 50 concurrent users per organisation on sampled organisations: ORGS organisations
 * (default 5) each get USERS virtual users (default 50) working at once — a mix of the
 * organisation home, journal and invoice lists, a 12-month report and the trial balance — so the
 * per-organisation paths (row locks, caches, the per-organisation rate limit) are loaded while
 * other organisations stay responsive.
 *
 *   k6 run -e BASE_URL=… -e PASSWORD=… tests/perf/scale-concurrency.js
 *
 * The per-organisation rate limit (S-06-T05, default 600 requests/min) applies: with 50 users the
 * default THINK of 4–6 s keeps one organisation at ~600/min; a lower THINK measures the 429
 * behaviour instead (`rate_limited` rate). Thresholds: report p95 < 3 s, dashboard p95 < 1.5 s,
 * lists p95 < 1 s, no 5xx.
 */
import http from "k6/http";
import { check, sleep } from "k6";
import exec from "k6/execution";
import { Rate } from "k6/metrics";

import {
  BASE_URL,
  JSON_HEADERS,
  TREND_STATS,
  day,
  organisations,
  requirePassword,
  sample,
  signIn,
  twelveMonths,
} from "./lib/scale.js";

const ORGS = Number(__ENV.ORGS || 5);
const USERS = Number(__ENV.USERS || 50);
const [THINK_MIN, THINK_MAX] = (__ENV.THINK || "4-6").split("-").map(Number);
const rateLimited = new Rate("rate_limited");
const serverErrors = new Rate("server_errors");

export const options = {
  noCookiesReset: true,
  scenarios: {
    per_org: {
      executor: "constant-vus",
      vus: ORGS * USERS,
      duration: __ENV.DURATION || "5m",
    },
  },
  thresholds: {
    "http_req_duration{endpoint:report}": ["p(95)<3000"],
    "http_req_duration{endpoint:dashboard}": ["p(95)<1500"],
    "http_req_duration{endpoint:list}": ["p(95)<1000"],
    server_errors: ["rate==0"],
  },
  summaryTrendStats: TREND_STATS,
};

const STEPS = [
  ["dashboard", (base) => `${base}/dashboard`],
  ["list", (base) => `${base}/journals?page_size=50`],
  ["list", (base) => `${base}/invoices?page_size=50`],
  ["report", (base) => `${base}/reports/profit-and-loss/run?${twelveMonths()}`],
  ["report", (base) => `${base}/reports/trial-balance/run?as_of=${day(0)}`],
];

let organisation = "";

export function setup() {
  requirePassword();
  signIn();
  return { orgs: sample(organisations(), ORGS) };
}

export default function (data) {
  if (!organisation) {
    signIn();
    // Users are spread evenly: VU n works on organisation n mod ORGS.
    organisation = data.orgs[(exec.vu.idInTest - 1) % data.orgs.length];
  }
  const base = `${BASE_URL}/api/v1/o/${organisation}`;
  const [endpoint, url] = STEPS[exec.vu.iterationInScenario % STEPS.length];
  const response = http.get(url(base), {
    headers: JSON_HEADERS,
    tags: { endpoint, organisation },
    responseCallback: http.expectedStatuses(200, 402, 429),
  });
  rateLimited.add(response.status === 429);
  serverErrors.add(response.status >= 500);
  check(response, { [`${endpoint}: answered`]: (r) => r.status < 500 }, { endpoint });
  sleep(THINK_MIN + Math.random() * (THINK_MAX - THINK_MIN));
}
