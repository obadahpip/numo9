/**
 * S-05-T11 — practice directory search over 2,000 organisations on the scale database.
 *
 *   k6 run -e BASE_URL=… -e PASSWORD=… tests/perf/scale-directory.js
 *
 * The directory target is 2,000 organisations (V-01): run make_scale_practice with --orgs 2000
 * --lines 0 for a directory-only practice, or point EMAIL at the S-06-T08 2,000-org practice.
 * Mix per 20 iterations: the full list the virtualised grid loads (1), the first page with
 * facets (3), word searches (6), Business Number fragments (3), filters and sorts (7).
 * Threshold: directory p95 < 300 ms.
 */
import http from "k6/http";
import { check, sleep } from "k6";
import exec from "k6/execution";

import {
  BASE_URL,
  JSON_HEADERS,
  TREND_STATS,
  pick,
  requirePassword,
  signIn,
  think,
} from "./lib/scale.js";

export const options = {
  noCookiesReset: true,
  scenarios: {
    directory: {
      executor: "constant-vus",
      vus: Number(__ENV.VUS || 10),
      duration: __ENV.DURATION || "3m",
    },
  },
  thresholds: {
    "http_req_duration{endpoint:directory}": ["p(95)<300"],
    "checks{endpoint:directory}": ["rate==1"],
    http_req_failed: ["rate==0"],
  },
  summaryTrendStats: TREND_STATS,
};

const WORDS = ["maple", "cedar", "bakery", "dental", "plumbing", "studio", "willow", "café"];
const BN_FRAGMENTS = ["123 4", "45 67", "9 1", "800 5"];
const FILTERS = [
  "province=ON",
  "province=QC&province=NB",
  "status=active&sort=name",
  "sort=-updated",
  "archived=include",
];

let signedIn = false;

function directory(query, request) {
  const response = http.get(`${BASE_URL}/api/v1/practice/orgs?${query}`, {
    headers: JSON_HEADERS,
    tags: { endpoint: "directory", request },
  });
  check(response, { [`${request}: 200`]: (r) => r.status === 200 }, { endpoint: "directory" });
}

export function setup() {
  requirePassword();
  return {};
}

export default function () {
  if (!signedIn) {
    signIn();
    signedIn = true;
  }
  const roll = exec.scenario.iterationInTest % 20;
  if (roll === 0) directory("page_size=2000&facets=1", "full list");
  else if (roll < 4) directory("page_size=50&facets=1", "first page");
  else if (roll < 10) directory(`q=${encodeURIComponent(pick(WORDS))}&page_size=50`, "word");
  else if (roll < 13) directory(`q=${encodeURIComponent(pick(BN_FRAGMENTS))}&page_size=50`, "BN");
  else directory(`${pick(FILTERS)}&page_size=50`, "filter");
  sleep(think());
}
