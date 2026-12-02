/**
 * H-09-T12 — k6 benchmark of the best-sellers rankings: p95 < 1.5 s over 500 SKUs × 2 years ×
 * 100,000 sales lines.
 *
 *   python backend/manage.py seed_sales_facts --lines 100000 --password "$SEED_PASSWORD"
 *   k6 run -e BASE_URL=http://127.0.0.1:8000 -e PASSWORD="$SEED_PASSWORD" tools/perf/k6/sku-rankings.js
 *
 * Load: 5 people (VUS) on the seeded organisation, each pausing 0.5–1.5 s (THINK) — under the
 * organisation's default rate limit (600/min, S-06-T05). In turn: every metric over the presets
 * (last 12 months, year to date, this quarter, last 90 days), the whole two years with 50 rows,
 * the bottom 25, a filtered margin ranking, the lines behind the top item and the item's Analytics
 * tab. Thresholds fail the run when p95 of a ranking reaches 1.5 s (the acceptance), of the lines
 * or the item tab 1.5 s, or any request fails. Without k6: `manage.py time_rankings --check` runs
 * the same requests through Django and reports p50 / p95.
 */
import http from "k6/http";
import { check, fail, sleep } from "k6";
import exec from "k6/execution";

const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8000";
const EMAIL = __ENV.EMAIL || "seed-analytics@numo9.test";
const PASSWORD = __ENV.PASSWORD || "";
const ORG_NAME = "Analytics Seed Supply Co.";
const [THINK_MIN, THINK_MAX] = (__ENV.THINK || "0.5-1.5").split("-").map(Number);

export const options = {
  noCookiesReset: true,
  scenarios: {
    rankings: {
      executor: "constant-vus",
      vus: Number(__ENV.VUS || 5),
      duration: __ENV.DURATION || "60s",
    },
  },
  thresholds: {
    "http_req_duration{endpoint:rankings}": ["p(95)<1500"],
    "http_req_duration{endpoint:lines}": ["p(95)<1500"],
    "http_req_duration{endpoint:item}": ["p(95)<1500"],
    "checks{endpoint:rankings}": ["rate==1"],
    http_req_failed: ["rate==0"],
  },
  summaryTrendStats: ["avg", "med", "p(90)", "p(95)", "p(99)", "max"],
};

let organisation = "";
let topItem = "";

function day(offset) {
  return new Date(Date.now() + offset * 86400000).toISOString().slice(0, 10);
}

function signIn() {
  const csrf = http.get(`${BASE_URL}/api/v1/auth/csrf`, { tags: { endpoint: "auth" } });
  const token = csrf.json("csrfToken");
  const login = http.post(
    `${BASE_URL}/_allauth/browser/v1/auth/login`,
    JSON.stringify({ email: EMAIL, password: PASSWORD }),
    {
      headers: { "Content-Type": "application/json", "X-CSRFToken": token, Referer: BASE_URL },
      tags: { endpoint: "auth" },
    },
  );
  if (login.status !== 200) fail(`sign-in failed (${login.status}): ${login.body}`);
  const mine = http.get(`${BASE_URL}/api/v1/me/organisations`, { tags: { endpoint: "auth" } });
  const found = (mine.json() || []).find((o) => o.name === ORG_NAME);
  if (!found) fail(`${ORG_NAME} not found: run seed_sales_facts first.`);
  organisation = found.id;
}

export function setup() {
  if (!PASSWORD) fail("Set PASSWORD (the seeded owner's password, seed_sales_facts --password).");
  return {};
}

const RANKINGS = [
  "metric=revenue&preset=last_12_months",
  "metric=qty&preset=ytd",
  "metric=margin&preset=this_quarter",
  "metric=margin_pct&preset=last_90_days",
  () => `metric=revenue&from=${day(-729)}&to=${day(0)}&limit=50`,
  "metric=revenue&preset=last_12_months&direction=bottom&limit=25",
  "metric=margin&preset=last_12_months&item_type=tracked",
];

export default function () {
  if (!organisation) signIn();
  const base = `${BASE_URL}/api/v1/o/${organisation}/inventory`;
  const step = exec.scenario.iterationInTest % (RANKINGS.length + 2);
  let url;
  let endpoint = "rankings";
  if (step < RANKINGS.length) {
    const query = RANKINGS[step];
    url = `${base}/analytics/rankings?${typeof query === "function" ? query() : query}`;
  } else if (step === RANKINGS.length && topItem) {
    url = `${base}/analytics/rankings/lines?metric=revenue&preset=last_90_days&item=${topItem}`;
    endpoint = "lines";
  } else if (topItem) {
    url = `${base}/items/${topItem}/analytics`;
    endpoint = "item";
  } else {
    url = `${base}/analytics/rankings?metric=revenue&preset=this_month`;
  }
  const response = http.get(url, { headers: { Accept: "application/json" }, tags: { endpoint } });
  check(response, { [`${endpoint}: 200`]: (r) => r.status === 200 }, { endpoint });
  if (endpoint === "rankings") {
    const rows = response.json("rows") || [];
    check(response, { "rankings: rows": () => rows.length > 0 }, { endpoint });
    if (!topItem && rows.length) topItem = rows[0].item.id;
  }
  sleep(THINK_MIN + Math.random() * (THINK_MAX - THINK_MIN));
}
