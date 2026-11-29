/**
 * K-05-T10 — k6 benchmark of the organisation home: the page loads in < 1.5 s on the fixture
 * organisation (the K-01 report seed: a 100,000-line general ledger over 12 months).
 *
 *   python backend/manage.py seed_report_books --lines 100000 --password "$SEED_PASSWORD"
 *   k6 run -e BASE_URL=http://127.0.0.1:8000 -e PASSWORD="$SEED_PASSWORD" tools/perf/k6/org-dashboard.js
 *
 * One page load is what the browser does: the layout (`GET dashboard`), then every widget of it
 * **in parallel** (`http.batch` of `dashboard/widgets/<key>`, each widget loads on its own). The
 * page time is the layout plus the slowest widget (`page_load`). Load: 5 owners (VUS) opening
 * their home, each pausing 1–3 s (THINK). Thresholds fail the run when p95 of a page load reaches
 * 1.5 s, or any request fails (a gated widget answers 402 by design and is not a failure).
 */
import http from "k6/http";
import { check, fail, sleep } from "k6";
import { Trend } from "k6/metrics";

const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8000";
const EMAIL = __ENV.EMAIL || "seed-reports@numo9.test";
const PASSWORD = __ENV.PASSWORD || "";
const ORG_NAME = __ENV.ORG_NAME || "Report Seed Interiors Inc.";
const [THINK_MIN, THINK_MAX] = (__ENV.THINK || "1-3").split("-").map(Number);
const pageLoad = new Trend("page_load", true);

http.setResponseCallback(http.expectedStatuses({ min: 200, max: 299 }, 402));

export const options = {
  noCookiesReset: true,
  scenarios: {
    home: { executor: "constant-vus", vus: Number(__ENV.VUS || 5), duration: __ENV.DURATION || "60s" },
  },
  thresholds: {
    page_load: ["p(95)<1500"],
    "checks{endpoint:widget}": ["rate==1"],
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
  if (!found) fail(`${ORG_NAME} not found: run seed_report_books first.`);
  organisation = found.id;
}

export function setup() {
  if (!PASSWORD) fail("Set PASSWORD (the seeded owner's password, seed_report_books --password).");
  return {};
}

export default function () {
  if (!organisation) signIn();
  const base = `${BASE_URL}/api/v1/o/${organisation}/dashboard`;
  const started = Date.now();
  const layout = http.get(base, { tags: { endpoint: "layout" } });
  check(layout, { "layout 200": (r) => r.status === 200 }, { endpoint: "layout" });
  const keys = (layout.json("widgets") || []).map((w) => w.key);
  const answers = http.batch(
    keys.map((key) => ["GET", `${base}/widgets/${key}`, null, { tags: { endpoint: "widget" } }]),
  );
  pageLoad.add(Date.now() - started);
  answers.forEach((r) =>
    check(r, { "widget answered": (x) => x.status === 200 || x.status === 402 }, { endpoint: "widget" }),
  );
  sleep(THINK_MIN + Math.random() * (THINK_MAX - THINK_MIN));
}
