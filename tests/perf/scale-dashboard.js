/**
 * S-05-T11 — dashboards on the scale fixture: the practice home over every organisation, and the
 * organisation home (layout + every widget, as the page loads it) on sampled organisations.
 *
 *   k6 run -e BASE_URL=… -e PASSWORD=… tests/perf/scale-dashboard.js
 *
 * Thresholds: practice dashboard p95 < 1.5 s; organisation home page load (layout + widgets in
 * parallel, the `page_load` trend) p95 < 1.5 s; no failed request.
 */
import http from "k6/http";
import { check, sleep } from "k6";
import exec from "k6/execution";
import { Trend } from "k6/metrics";

import {
  BASE_URL,
  JSON_HEADERS,
  TREND_STATS,
  organisations,
  pick,
  requirePassword,
  sample,
  signIn,
  think,
} from "./lib/scale.js";

const pageLoad = new Trend("page_load", true);

export const options = {
  noCookiesReset: true,
  scenarios: {
    dashboards: {
      executor: "constant-vus",
      vus: Number(__ENV.VUS || 10),
      duration: __ENV.DURATION || "3m",
    },
  },
  thresholds: {
    "http_req_duration{endpoint:practice-dashboard}": ["p(95)<1500"],
    page_load: ["p(95)<1500"],
    "checks{endpoint:practice-dashboard}": ["rate==1"],
    http_req_failed: ["rate==0"],
  },
  summaryTrendStats: TREND_STATS,
};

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
  if (exec.scenario.iterationInTest % 2 === 0) {
    const scope = exec.scenario.iterationInTest % 4 === 0 ? "all" : "mine";
    const response = http.get(`${BASE_URL}/api/v1/practice/dashboard?scope=${scope}`, {
      headers: JSON_HEADERS,
      tags: { endpoint: "practice-dashboard" },
    });
    check(
      response,
      { "practice dashboard: 200": (r) => r.status === 200 },
      { endpoint: "practice-dashboard" },
    );
  } else {
    const base = `${BASE_URL}/api/v1/o/${pick(orgs)}/dashboard`;
    const started = Date.now();
    const layout = http.get(base, { headers: JSON_HEADERS, tags: { endpoint: "org-dashboard" } });
    check(layout, { "org dashboard: 200": (r) => r.status === 200 }, { endpoint: "org-dashboard" });
    const keys = (layout.status === 200 ? layout.json("widgets") || [] : []).map((w) => w.key);
    const answers = http.batch(
      keys.map((key) => [
        "GET",
        `${base}/widgets/${key}`,
        null,
        { headers: JSON_HEADERS, tags: { endpoint: "widget" } },
      ]),
    );
    pageLoad.add(Date.now() - started);
    answers.forEach((r) =>
      check(
        r,
        { "widget answered": (x) => x.status === 200 || x.status === 402 },
        { endpoint: "widget" },
      ),
    );
  }
  sleep(think());
}
