/**
 * H-10-T11 — k6 benchmark of the movement & cover analysis: p95 < 1.5 s on the large fixture —
 * 500 SKUs (400 tracked) at 2 locations, 100,000 sales lines and ~100,000 stock movements over 2
 * years, 320,000 daily stock snapshots (800 item × location pairs × 400 days).
 *
 *   python backend/manage.py seed_sales_facts --lines 100000 --password "$SEED_PASSWORD"
 *   python backend/manage.py seed_stock_movements
 *   k6 run -e BASE_URL=http://127.0.0.1:8000 -e PASSWORD="$SEED_PASSWORD" tools/perf/k6/movement-analysis.js
 *
 * Load: 5 people (VUS) on the seeded organisation, each pausing 0.5–1.5 s (THINK) — under the
 * organisation's default rate limit (600/min, S-06-T05). In turn: every window (30 / 90 / 180 /
 * 365 days), stock-out days excluded, the Dead class, a velocity sort on a later page, a search
 * sorted by turnover and the CSV export of every row. Thresholds fail the run when p95 of the
 * table reaches 1.5 s (the acceptance), of the export 1.5 s, or any request fails. Without k6:
 * `manage.py time_movement --check` runs the same requests through Django and reports p50 / p95.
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
    movement: {
      executor: "constant-vus",
      vus: Number(__ENV.VUS || 5),
      duration: __ENV.DURATION || "60s",
    },
  },
  thresholds: {
    "http_req_duration{endpoint:movement}": ["p(95)<1500"],
    "http_req_duration{endpoint:export}": ["p(95)<1500"],
    "checks{endpoint:movement}": ["rate==1"],
    http_req_failed: ["rate==0"],
  },
  summaryTrendStats: ["avg", "med", "p(90)", "p(95)", "p(99)", "max"],
};

let organisation = "";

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
  if (!found) fail(`${ORG_NAME} not found: run seed_sales_facts and seed_stock_movements first.`);
  organisation = found.id;
}

export function setup() {
  if (!PASSWORD) fail("Set PASSWORD (the seeded owner's password, seed_sales_facts --password).");
  return {};
}

const REQUESTS = [
  ["movement", "analytics/movement?window=30"],
  ["movement", "analytics/movement?window=90"],
  ["movement", "analytics/movement?window=180"],
  ["movement", "analytics/movement?window=365"],
  ["movement", "analytics/movement?window=90&exclude_stockouts=true"],
  ["movement", "analytics/movement?window=90&class=dead"],
  ["movement", "analytics/movement?window=180&sort=velocity&direction=asc&offset=100"],
  ["movement", "analytics/movement?window=365&q=SKU-01&sort=turnover"],
  ["export", "analytics/movement/export?window=365&type=csv"],
];

export default function () {
  if (!organisation) signIn();
  const base = `${BASE_URL}/api/v1/o/${organisation}/inventory/`;
  const [endpoint, path] = REQUESTS[exec.scenario.iterationInTest % REQUESTS.length];
  const response = http.get(base + path, { tags: { endpoint } });
  check(response, { [`${endpoint}: 200`]: (r) => r.status === 200 }, { endpoint });
  if (endpoint === "movement") {
    const counts = response.json("counts") || {};
    check(response, { "movement: pairs analysed": () => (counts.all || 0) > 0 }, { endpoint });
  }
  sleep(THINK_MIN + Math.random() * (THINK_MAX - THINK_MIN));
}
