/**
 * S-05-T11 — 12-month P&L, balance sheet and trial balance per organisation on the scale fixture
 * (500 organisations × 100,000 journal lines), served from the read replica.
 *
 *   k6 run -e BASE_URL=https://staging… -e PASSWORD=… tests/perf/scale-reports.js
 *
 * Every virtual user signs in as the practice admin and runs, on a random organisation of a
 * sample (SAMPLE, default 50 spread over the 500), the 12-month profit and loss, the balance sheet
 * as at today and the trial balance as at today. Reports are meant to read the replica
 * (DATABASE_REPLICA_URL + numo9.replica.using_replica, S-06-T10); at the time of writing the
 * report engine doesn't wrap its runs in using_replica() yet — a tuning item for S-05-T12, see
 * docs/perf/scale-target.md. Threshold: report p95 < 3 s (S-06 target); no failed request.
 */
import http from "k6/http";
import { check, sleep } from "k6";
import exec from "k6/execution";

import {
  BASE_URL,
  JSON_HEADERS,
  TREND_STATS,
  day,
  organisations,
  pick,
  requirePassword,
  sample,
  signIn,
  think,
  twelveMonths,
} from "./lib/scale.js";

export const options = {
  noCookiesReset: true,
  scenarios: {
    reports: {
      executor: "constant-vus",
      vus: Number(__ENV.VUS || 20),
      duration: __ENV.DURATION || "5m",
    },
  },
  thresholds: {
    "http_req_duration{endpoint:report}": ["p(95)<3000"],
    "http_req_duration{report:profit-and-loss}": ["p(95)<3000"],
    "http_req_duration{report:balance-sheet}": ["p(95)<3000"],
    "http_req_duration{report:trial-balance}": ["p(95)<3000"],
    "checks{endpoint:report}": ["rate==1"],
    http_req_failed: ["rate==0"],
  },
  summaryTrendStats: TREND_STATS,
};

const REPORTS = [
  ["profit-and-loss", () => twelveMonths()],
  ["balance-sheet", () => `as_of=${day(0)}`],
  ["trial-balance", () => `as_of=${day(0)}`],
];

let orgs = [];

export function setup() {
  requirePassword();
  signIn();
  return { orgs: sample(organisations(), Number(__ENV.SAMPLE || 50)) };
}

export default function (data) {
  if (!orgs.length) {
    signIn();
    orgs = data.orgs;
  }
  const [report, params] = REPORTS[exec.scenario.iterationInTest % REPORTS.length];
  const response = http.get(
    `${BASE_URL}/api/v1/o/${pick(orgs)}/reports/${report}/run?${params()}`,
    { headers: JSON_HEADERS, tags: { endpoint: "report", report } },
  );
  check(
    response,
    {
      [`${report}: 200`]: (r) => r.status === 200,
      [`${report}: rows`]: (r) => r.status === 200 && Array.isArray(r.json("rows")),
    },
    { endpoint: "report" },
  );
  sleep(think());
}
