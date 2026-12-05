/**
 * H-13-T13 — k6 benchmark of the management KPI grid: p95 < 1.5 s on the large fixture — the
 * analytics seed organisation (500 SKUs, 400 tracked, at 2 locations; 100,000 sales lines and
 * ~100,000 stock movements over 2 years; 320,000 daily stock snapshots) with its ledger (weekly
 * sales entries, rent, freight) and cost-account mapping.
 *
 *   python backend/manage.py seed_sales_facts --lines 100000 --password "$SEED_PASSWORD"
 *   python backend/manage.py seed_stock_movements
 *   python backend/manage.py seed_kpi_books
 *   k6 run -e BASE_URL=http://127.0.0.1:8000 -e PASSWORD="$SEED_PASSWORD" tools/perf/k6/kpi-dashboard.js
 *
 * Load: 5 people (VUS) on the seeded organisation, each pausing 0.5–1.5 s (THINK) — under the
 * organisation's default rate limit (600/min, S-06-T05). In turn: the screen's default grid (this
 * quarter vs the previous period, 6-period sparklines), year to date vs last year, the last 12
 * months, one KPI's detail (12-period trend) and the XLSX export. The KPI values are cached per
 * period (H-13-T06), so after the first round most grids are warm: the Python harness
 * (`manage.py time_kpis --check`) also measures every request **cold** (cache emptied). Thresholds
 * fail the run when p95 of the grid or the detail reaches 1.5 s, or any request fails.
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
    kpis: {
      executor: "constant-vus",
      vus: Number(__ENV.VUS || 5),
      duration: __ENV.DURATION || "60s",
    },
  },
  thresholds: {
    "http_req_duration{endpoint:grid}": ["p(95)<1500"],
    "http_req_duration{endpoint:detail}": ["p(95)<1500"],
    "checks{endpoint:grid}": ["rate==1"],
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
  if (!found) fail(`${ORG_NAME} not found: run the three seed commands first.`);
  organisation = found.id;
}

export function setup() {
  if (!PASSWORD) fail("Set PASSWORD (the seeded owner's password, seed_sales_facts --password).");
  return {};
}

const REQUESTS = [
  ["grid", "?group=inventory&preset=this_quarter&compare=previous&trend=6"],
  ["grid", "?group=inventory&preset=ytd&compare=prior_year&trend=6"],
  ["grid", "?group=inventory&preset=last_12_months&compare=previous&trend=6"],
  ["detail", "/kpi.inventory.gross_margin_pct/detail?preset=this_month&compare=previous"],
  ["export", "/export?group=inventory&preset=last_quarter&compare=previous&type=xlsx"],
];

export default function () {
  if (!organisation) signIn();
  const base = `${BASE_URL}/api/v1/o/${organisation}/analytics/kpis`;
  const [endpoint, path] = REQUESTS[exec.scenario.iterationInTest % REQUESTS.length];
  const response = http.get(base + path, { tags: { endpoint } });
  check(response, { [`${endpoint}: 200`]: (r) => r.status === 200 }, { endpoint });
  if (endpoint === "grid") {
    const kpis = response.json("kpis") || [];
    check(response, { "grid: nine KPIs": () => kpis.length === 9 }, { endpoint });
  }
  sleep(THINK_MIN + Math.random() * (THINK_MAX - THINK_MIN));
}
