/**
 * D-09-T11 — k6 benchmark of the invoices list and the sales overview: p95 < 1 s on 10,000
 * invoices.
 *
 *   python backend/manage.py seed_sales_list --invoices 10000 --password "$SEED_PASSWORD"
 *   k6 run -e BASE_URL=http://127.0.0.1:8000 -e PASSWORD="$SEED_PASSWORD" tools/perf/k6/invoices-list.js
 *
 * Load: 10 people (VUS) working the seeded organisation's list, each pausing 0.5–1.5 s (THINK)
 * between requests: every tab, sorted by amount due / customer / due date, searches by name,
 * number and amount, a deep page, "Show voided", and the overview's cards. Thresholds fail the run
 * when p95 reaches 1 s or any request fails. The suite's budget test is
 * backend/tests/test_sales_list_performance.py (same queries, same budget).
 */
import http from "k6/http";
import { check, fail, sleep } from "k6";
import exec from "k6/execution";

const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8000";
const EMAIL = __ENV.EMAIL || "seed-sales@numo9.test";
const PASSWORD = __ENV.PASSWORD || "";
const ORG_NAME = "Sales Seed Studio Inc.";
const [THINK_MIN, THINK_MAX] = (__ENV.THINK || "0.5-1.5").split("-").map(Number);

export const REQUESTS = [
  "invoices",
  "invoices?tab=draft",
  "invoices?tab=awaiting_approval",
  "invoices?tab=awaiting_payment",
  "invoices?tab=overdue",
  "invoices?tab=paid",
  "invoices?tab=void",
  "invoices?tab=credit_notes",
  "invoices?tab=awaiting_payment&sort=-amount_due",
  "invoices?sort=customer",
  "invoices?tab=overdue&sort=due_date",
  "invoices?q=maple",
  "invoices?q=SEED-004242",
  "invoices?q=1130",
  "invoices?page=150",
  "invoices?show_voided=1&sort=-total",
  "sales/overview?section=tiles",
  "sales/overview?section=aging",
  "sales/overview?section=customers",
  "sales/overview?section=quotes",
];

export const options = {
  noCookiesReset: true,
  scenarios: {
    invoices: {
      executor: "constant-vus",
      vus: Number(__ENV.VUS || 10),
      duration: __ENV.DURATION || "60s",
    },
  },
  thresholds: {
    "http_req_duration{endpoint:invoices}": ["p(95)<1000"],
    "checks{endpoint:invoices}": ["rate==1"],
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
  if (!found) fail(`${ORG_NAME} not found: run seed_sales_list first.`);
  organisation = found.id;
}

export function setup() {
  if (!PASSWORD) fail("Set PASSWORD (the seeded owner's password, seed_sales_list --password).");
  return {};
}

export default function () {
  if (!organisation) signIn();
  const path = REQUESTS[exec.scenario.iterationInTest % REQUESTS.length];
  const response = http.get(`${BASE_URL}/api/v1/o/${organisation}/${path}`, {
    headers: { Accept: "application/json" },
    tags: { endpoint: "invoices", request: path.split("?")[0] },
  });
  check(
    response,
    {
      "invoices: 200": (r) => r.status === 200,
      "invoices: one page at most": (r) => !r.json("results") || r.json("results").length <= 50,
    },
    { endpoint: "invoices" },
  );
  sleep(THINK_MIN + Math.random() * (THINK_MAX - THINK_MIN));
}
